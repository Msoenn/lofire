#!/usr/bin/env python3
"""Repoint a Traeger D2 ESP32 app image at your own MQTT broker.

The app image embeds three things we replace, each NUL-padded to its original
length so that segment sizes and offsets do not move:

* the AWS IoT broker URI (``mqtts://<id>-ats.iot.<region>.amazonaws.com:8883``)
* CA bundle A: Amazon Root CA 1 + Amazon Root CA 3
* CA bundle B: an old AddTrust root

Bundle A becomes Amazon Root CA 1 + your CA, bundle B becomes your CA, and the
URI becomes yours.  The ESP32 image checksum and appended SHA-256 are then
recomputed.  Only the running app partition is written back to flash.

This tool never talks to any network service and contains no firmware bytes.
You supply an app image read from a grill you own and a CA certificate you
generated (see ``tools/make-ca.sh``).

Example::

    python tools/patch_firmware.py --in app.bin --out app-patched.bin \\
        --ca certs/ca.crt --uri mqtts://grill.example.lan:8883

Add ``--dry-run`` to report what would be patched without writing anything.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

MAGIC = 0xE9
APP_HEADER_LEN = 24
SEGMENT_HEADER_LEN = 8
CHECKSUM_SEED = 0xEF
CHECKSUM_ALIGN = 16
SHA256_LEN = 32

AWS_IOT_URI_RE = re.compile(
    rb"mqtts://[a-z0-9-]+\.iot\.[a-z0-9-]+\.amazonaws\.com:8883\x00"
)
PEM_CERT_RE = re.compile(
    rb"-----BEGIN CERTIFICATE-----\r?\n"
    rb"[A-Za-z0-9+/=\r\n]{200,}?"
    rb"-----END CERTIFICATE-----\r?\n?"
)


class PatchError(Exception):
    """A clear, user-facing reason the patch was not performed."""


@dataclass(frozen=True, slots=True)
class AppImage:
    """Parsed layout of an ESP32 app image."""

    #: (data offset, data length) for each segment
    segments: tuple[tuple[int, int], ...]
    checksum_offset: int
    #: offset of the appended SHA-256, or None when the header says it is absent
    hash_offset: int | None
    checksum: int


@dataclass(frozen=True, slots=True)
class Bundle:
    start: int
    end: int
    certs: tuple[bytes, ...]

    @property
    def size(self) -> int:
        """Bytes available including the terminating NUL."""
        return self.end - self.start


@dataclass(frozen=True, slots=True)
class PatchReport:
    uri_offset: int
    old_uri: bytes
    new_uri: bytes
    bundles: tuple[Bundle, ...]
    new_contents: tuple[bytes, bytes]
    checksum_before: int
    checksum_after: int
    hash_updated: bool


def parse_image(data: bytes | bytearray) -> AppImage:
    """Parse the ESP32 app header and segments.

    Only structure is checked here; use :func:`verify_image` to also validate
    the checksum and appended SHA-256.
    """
    if len(data) < APP_HEADER_LEN:
        raise PatchError("file is shorter than the 24-byte ESP32 app header")
    if data[0] != MAGIC:
        raise PatchError(
            f"not an ESP32 app image: first byte is 0x{data[0]:02x}, expected 0x{MAGIC:02x}"
        )
    segment_count = data[1]
    if segment_count == 0:
        raise PatchError("ESP32 app image declares zero segments")

    offset = APP_HEADER_LEN
    segments: list[tuple[int, int]] = []
    checksum = CHECKSUM_SEED
    for index in range(segment_count):
        if offset + SEGMENT_HEADER_LEN > len(data):
            raise PatchError(f"segment {index} header runs past the end of the file")
        _load_address, length = struct.unpack_from("<II", data, offset)
        offset += SEGMENT_HEADER_LEN
        if length == 0:
            raise PatchError(f"segment {index} is empty")
        if offset + length > len(data):
            raise PatchError(f"segment {index} data runs past the end of the file")
        for byte in data[offset : offset + length]:
            checksum ^= byte
        segments.append((offset, length))
        offset += length

    checksum_offset = offset + (CHECKSUM_ALIGN - 1 - offset % CHECKSUM_ALIGN)
    if checksum_offset >= len(data):
        raise PatchError("app image is truncated: the checksum byte is missing")

    hash_offset: int | None = None
    if data[23] == 1:
        hash_offset = checksum_offset + 1
        if hash_offset + SHA256_LEN > len(data):
            raise PatchError("app image is truncated: the appended SHA-256 is missing")
    elif data[23] not in (0, 1):
        raise PatchError(
            f"app image header byte 23 is {data[23]}, expected 0 or 1 (hash_appended)"
        )

    return AppImage(tuple(segments), checksum_offset, hash_offset, checksum)


def verify_image(data: bytes | bytearray) -> AppImage:
    """Parse an app image and check its checksum and appended hash."""
    image = parse_image(data)
    stored_checksum = data[image.checksum_offset]
    if stored_checksum != image.checksum:
        raise PatchError(
            "image checksum mismatch: stored "
            f"0x{stored_checksum:02x}, computed 0x{image.checksum:02x}"
        )
    if image.hash_offset is not None:
        stored_hash = bytes(data[image.hash_offset : image.hash_offset + SHA256_LEN])
        computed_hash = hashlib.sha256(data[: image.checksum_offset + 1]).digest()
        if stored_hash != computed_hash:
            raise PatchError("appended SHA-256 does not match the image contents")
    return image


def find_broker_uri(data: bytes | bytearray) -> tuple[int, bytes]:
    """Return the offset and NUL-terminated bytes of the single AWS IoT URI."""
    matches = list(AWS_IOT_URI_RE.finditer(data))
    if not matches:
        raise PatchError(
            "no AWS IoT broker URI found; is this a Traeger D2 app image?"
        )
    if len(matches) > 1:
        raise PatchError(
            f"expected exactly one AWS IoT broker URI, found {len(matches)}"
        )
    match = matches[0]
    return match.start(), match.group(0)


def find_ca_bundles(data: bytes | bytearray) -> tuple[Bundle, ...]:
    """Return every NUL-terminated string that contains PEM certificates."""
    bundles: list[Bundle] = []
    search_from = 0
    while True:
        match = PEM_CERT_RE.search(data, search_from)
        if match is None:
            break
        start = match.start()
        end = data.find(b"\x00", start)
        if end < 0:
            raise PatchError(f"PEM bundle at 0x{start:x} is not NUL-terminated")
        certs = tuple(PEM_CERT_RE.findall(bytes(data[start:end])))
        bundles.append(Bundle(start, end, certs))
        search_from = end
    return tuple(bundles)


def load_ca(path: Path) -> bytes:
    """Read exactly one PEM certificate and normalise it to one trailing newline."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise PatchError(f"cannot read CA file {path}: {exc}") from exc
    certs = PEM_CERT_RE.findall(raw)
    if len(certs) != 1:
        raise PatchError(
            f"{path}: expected exactly one PEM certificate, found {len(certs)}"
        )
    return certs[0].rstrip(b"\r\n") + b"\n"


def encode_uri(uri: str) -> bytes:
    """Validate the replacement URI and return its bytes (without a NUL)."""
    if "\x00" in uri:
        raise PatchError("broker URI must not contain a NUL byte")
    try:
        raw = uri.encode("ascii")
    except UnicodeEncodeError as exc:
        raise PatchError("broker URI must be ASCII") from exc
    try:
        parsed = urlsplit(uri)
        port = parsed.port
    except ValueError as exc:
        raise PatchError(f"invalid broker URI {uri!r}: {exc}") from exc
    if parsed.scheme != "mqtts":
        raise PatchError(f"broker URI must start with mqtts://, got {uri!r}")
    if not parsed.hostname:
        raise PatchError(f"broker URI has no hostname: {uri!r}")
    if port != 8883:
        raise PatchError(f"broker URI must use port 8883, got {uri!r}")
    if parsed.path or parsed.query or parsed.fragment or parsed.username:
        raise PatchError(
            f"broker URI must be exactly mqtts://<host>:8883, got {uri!r}"
        )
    return raw


def patch_image(data: bytes, ca: bytes, uri: str) -> tuple[bytes, PatchReport]:
    """Return a patched copy of *data* plus a report.  *data* is not modified."""
    image = verify_image(data)
    uri_offset, old_uri = find_broker_uri(data)
    bundles = find_ca_bundles(data)
    layout = [len(bundle.certs) for bundle in bundles]
    if layout != [2, 1]:
        found = "none" if not layout else str(layout)
        raise PatchError(
            "unexpected embedded CA layout: expected two NUL-terminated bundles "
            f"holding [2, 1] certificates, found {found}"
        )

    new_uri = encode_uri(uri)
    uri_space = len(old_uri)
    if len(new_uri) >= uri_space:
        raise PatchError(
            f"new broker URI is {len(new_uri)} bytes but only {uri_space - 1} "
            "bytes fit (the original string must stay the same length); "
            "choose a shorter hostname"
        )

    new_contents = (bundles[0].certs[0] + ca, ca)
    for index, (bundle, content) in enumerate(zip(bundles, new_contents)):
        if len(content) >= bundle.size:
            raise PatchError(
                f"replacement for CA bundle {index} is {len(content)} bytes but "
                f"only {bundle.size - 1} bytes fit; use a smaller certificate "
                "(EC P-256 is small enough, RSA-4096 usually is not)"
            )

    output = bytearray(data)
    output[uri_offset : uri_offset + uri_space] = new_uri + b"\x00" * (
        uri_space - len(new_uri)
    )
    for bundle, content in zip(bundles, new_contents):
        output[bundle.start : bundle.end] = content + b"\x00" * (
            bundle.size - len(content)
        )

    checksum_before = output[image.checksum_offset]
    checksum = CHECKSUM_SEED
    for segment_offset, length in image.segments:
        for byte in output[segment_offset : segment_offset + length]:
            checksum ^= byte
    output[image.checksum_offset] = checksum

    hash_updated = image.hash_offset is not None
    if image.hash_offset is not None:
        output[image.hash_offset : image.hash_offset + SHA256_LEN] = hashlib.sha256(
            output[: image.checksum_offset + 1]
        ).digest()

    patched = verify_image(output)
    if patched.segments != image.segments:
        raise PatchError("internal error: segment layout changed while patching")
    if patched.checksum_offset != image.checksum_offset:
        raise PatchError("internal error: checksum offset changed while patching")

    report = PatchReport(
        uri_offset=uri_offset,
        old_uri=old_uri,
        new_uri=new_uri,
        bundles=bundles,
        new_contents=new_contents,
        checksum_before=checksum_before,
        checksum_after=checksum,
        hash_updated=hash_updated,
    )
    return bytes(output), report


def _describe(report: PatchReport, image: AppImage, size: int) -> list[str]:
    lines = [
        f"ESP32 app image: {size} bytes, {len(image.segments)} segment(s), "
        f"checksum at 0x{image.checksum_offset:x}"
        + (", appended SHA-256" if image.hash_offset is not None else ", no appended SHA-256"),
        f"broker URI at 0x{report.uri_offset:x}: {report.old_uri[:-1].decode()} -> "
        f"{report.new_uri.decode()} "
        f"({len(report.new_uri)}/{len(report.old_uri) - 1} bytes)",
    ]
    labels = ("CA bundle A", "CA bundle B")
    for index, (bundle, content) in enumerate(
        zip(report.bundles, report.new_contents)
    ):
        lines.append(
            f"{labels[index]} at 0x{bundle.start:x}: {len(bundle.certs)} cert(s) "
            f"({bundle.size - 1} bytes) -> {len(content)} bytes used, "
            f"{bundle.size - 1 - len(content)} bytes of NUL padding"
        )
    lines.append(
        f"checksum 0x{report.checksum_before:02x} -> 0x{report.checksum_after:02x}"
    )
    lines.append(
        "appended SHA-256: updated"
        if report.hash_updated
        else "appended SHA-256: absent (header byte 23 = 0)"
    )
    return lines


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Repoint a Traeger D2 ESP32 app image at your own mqtts:// broker. "
            "The image is read from a grill you own; no firmware is included."
        )
    )
    parser.add_argument("--in", dest="src", required=True, help="input app image")
    parser.add_argument("--out", dest="dst", help="output app image (required unless --dry-run)")
    parser.add_argument("--ca", required=True, help="your PEM CA certificate (single cert)")
    parser.add_argument(
        "--uri",
        required=True,
        help="replacement broker URI, e.g. mqtts://grill.example.lan:8883",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would change without writing --out",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.dry_run and not args.dst:
        parser.error("--out is required unless --dry-run is given")

    src = Path(args.src)
    try:
        data = src.read_bytes()
    except OSError as exc:
        print(f"error: cannot read {src}: {exc}", file=sys.stderr)
        return 2

    try:
        ca = load_ca(Path(args.ca))
        patched, report = patch_image(data, ca, args.uri)
    except PatchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    image = parse_image(data)
    for line in _describe(report, image, len(data)):
        print(line)

    if args.dry_run:
        print("dry run: nothing written")
        return 0

    dst = Path(args.dst)
    if dst.resolve() == src.resolve():
        print("error: --out must differ from --in", file=sys.stderr)
        return 2
    try:
        dst.write_bytes(patched)
    except OSError as exc:
        print(f"error: cannot write {dst}: {exc}", file=sys.stderr)
        return 2

    verify_image(patched)
    print(f"wrote {dst} ({len(patched)} bytes); segments, checksum and SHA-256 verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
