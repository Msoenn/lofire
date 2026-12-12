"""Tests for tools/patch_firmware.py using synthetic ESP32 images only.

No real firmware, keys or certificates are used or needed: the fake PEM bodies
are base64 filler and the image is assembled in memory.
"""

from __future__ import annotations

import base64
import hashlib
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import patch_firmware  # noqa: E402

OLD_URI = b"mqtts://abcd1234-ats.iot.us-east-1.amazonaws.com:8883"
NEW_URI = "mqtts://grill.example.lan:8883"


def fake_cert(label: str, body_bytes: int = 256) -> bytes:
    """Build a syntactically PEM-looking certificate from base64 filler."""
    raw = base64.b64encode((label.encode("ascii") + b"|") * 400)[:body_bytes]
    lines = [raw[index : index + 64] for index in range(0, len(raw), 64)]
    return (
        b"-----BEGIN CERTIFICATE-----\n"
        + b"\n".join(lines)
        + b"\n-----END CERTIFICATE-----\n"
    )


def build_image(
    segments: list[bytes],
    *,
    magic: int = 0xE9,
    hash_appended: bool = True,
) -> bytes:
    header = bytearray(patch_firmware.APP_HEADER_LEN)
    header[0] = magic
    header[1] = len(segments)
    header[4:8] = struct.pack("<I", 0x40080000)
    header[23] = 1 if hash_appended else 0

    body = bytes(header)
    for load_address, chunk in zip((0x3F400020, 0x3FFB0000, 0x3FFB8000), segments):
        body += struct.pack("<II", load_address, len(chunk)) + chunk

    offset = len(body)
    checksum_offset = offset + (patch_firmware.CHECKSUM_ALIGN - 1 - offset % 16)
    image = bytearray(body) + bytearray(checksum_offset - offset + 1)

    checksum = patch_firmware.CHECKSUM_SEED
    for chunk in segments:
        for byte in chunk:
            checksum ^= byte
    image[checksum_offset] = checksum
    if hash_appended:
        image += hashlib.sha256(image[: checksum_offset + 1]).digest()
    return bytes(image)


def make_image(
    *,
    uri: bytes = OLD_URI,
    a_certs: list[bytes] | None = None,
    b_certs: list[bytes] | None = None,
    **kwargs,
) -> bytes:
    a_certs = a_certs if a_certs is not None else [fake_cert("amazon-1"), fake_cert("amazon-3")]
    b_certs = b_certs if b_certs is not None else [fake_cert("addtrust")]
    first = b"prefix-filler-" * 4 + uri + b"\x00"
    second = (
        b"between-" * 5
        + b"".join(a_certs)
        + b"\x00"
        + b"middle-" * 3
        + b"".join(b_certs)
        + b"\x00"
        + b"suffix-" * 3
    )
    return build_image([first, second], **kwargs)


def write_inputs(tmp_path: Path, image: bytes, ca: bytes | None = None):
    src = tmp_path / "app.bin"
    src.write_bytes(image)
    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(fake_cert("user-ca", 240) if ca is None else ca)
    return src, ca_path


def run_cli(tmp_path: Path, src: Path, ca_path: Path, *extra: str, dst: Path | None = None):
    args = [
        "--in",
        str(src),
        "--ca",
        str(ca_path),
        "--uri",
        NEW_URI,
        *extra,
    ]
    if dst is not None:
        args[4:4] = ["--out", str(dst)]
    return patch_firmware.main(args)


def test_success_path_rewrites_uri_and_bundles(tmp_path):
    image = make_image()
    ca = fake_cert("user-ca", 240)
    src, ca_path = write_inputs(tmp_path, image, ca)
    dst = tmp_path / "app-patched.bin"

    assert run_cli(tmp_path, src, ca_path, dst=dst) == 0

    assert src.read_bytes() == image  # input untouched
    out = dst.read_bytes()
    assert len(out) == len(image)
    assert OLD_URI not in out
    assert NEW_URI.encode() + b"\x00" in out
    assert out.count(ca) == 2  # bundle A: Amazon root 1 + ours; bundle B: ours

    new_offset = out.index(NEW_URI.encode())
    space = len(OLD_URI) + 1
    assert out[new_offset : new_offset + space] == NEW_URI.encode() + b"\x00" * (
        space - len(NEW_URI)
    )

    parsed = patch_firmware.verify_image(out)
    assert parsed.checksum == out[parsed.checksum_offset]
    assert parsed.hash_offset is not None
    assert out[parsed.hash_offset : parsed.hash_offset + 32] == hashlib.sha256(
        out[: parsed.checksum_offset + 1]
    ).digest()


def test_dry_run_reports_without_writing(tmp_path, capsys):
    src, ca_path = write_inputs(tmp_path, make_image())
    dst = tmp_path / "app-patched.bin"

    assert run_cli(tmp_path, src, ca_path, "--dry-run") == 0

    assert not dst.exists()
    output = capsys.readouterr().out
    assert "broker URI" in output
    assert "dry run: nothing written" in output


def test_uri_too_long_is_rejected(tmp_path):
    src, ca_path = write_inputs(tmp_path, make_image())
    dst = tmp_path / "app-patched.bin"
    too_long = (
        "mqtts://"
        + "a" * (len(OLD_URI) - len("mqtts://") - len(":8883") + 1)
        + ":8883"
    )

    with pytest.raises(patch_firmware.PatchError, match="fit"):
        patch_firmware.patch_image(src.read_bytes(), fake_cert("user-ca", 240), too_long)

    assert (
        patch_firmware.main(
            [
                "--in",
                str(src),
                "--out",
                str(dst),
                "--ca",
                str(ca_path),
                "--uri",
                too_long,
            ]
        )
        == 2
    )
    assert not dst.exists()


def test_ca_too_big_is_rejected(tmp_path):
    src, ca_path = write_inputs(tmp_path, make_image(), fake_cert("user-ca", 2000))
    dst = tmp_path / "app-patched.bin"

    with pytest.raises(patch_firmware.PatchError, match="only .* bytes fit"):
        patch_firmware.patch_image(
            src.read_bytes(), fake_cert("user-ca", 2000), NEW_URI
        )
    assert run_cli(tmp_path, src, ca_path, dst=dst) == 2
    assert not dst.exists()


def test_wrong_ca_layout_is_rejected(tmp_path):
    image = make_image(a_certs=[fake_cert("one")], b_certs=[fake_cert("two")])
    src, ca_path = write_inputs(tmp_path, image)
    dst = tmp_path / "app-patched.bin"

    with pytest.raises(patch_firmware.PatchError, match=r"\[2, 1\]"):
        patch_firmware.patch_image(src.read_bytes(), fake_cert("user-ca", 240), NEW_URI)
    assert run_cli(tmp_path, src, ca_path, dst=dst) == 2
    assert not dst.exists()


def test_bad_magic_is_rejected(tmp_path):
    src, ca_path = write_inputs(tmp_path, make_image(magic=0xEA))
    dst = tmp_path / "app-patched.bin"

    with pytest.raises(patch_firmware.PatchError, match="not an ESP32 app image"):
        patch_firmware.patch_image(src.read_bytes(), fake_cert("user-ca", 240), NEW_URI)
    assert run_cli(tmp_path, src, ca_path, dst=dst) == 2
    assert not dst.exists()


def test_input_checksum_and_hash_are_validated(tmp_path):
    image = make_image()
    bad_checksum = bytearray(image)
    bad_checksum[40] ^= 0xFF
    with pytest.raises(patch_firmware.PatchError, match="checksum mismatch"):
        patch_firmware.verify_image(bytes(bad_checksum))

    bad_hash = bytearray(image)
    bad_hash[-1] ^= 0x01
    with pytest.raises(patch_firmware.PatchError, match="SHA-256"):
        patch_firmware.verify_image(bytes(bad_hash))


def test_patch_without_appended_hash(tmp_path):
    image = make_image(hash_appended=False)
    src, ca_path = write_inputs(tmp_path, image)
    dst = tmp_path / "app-patched.bin"

    assert run_cli(tmp_path, src, ca_path, dst=dst) == 0
    parsed = patch_firmware.parse_image(dst.read_bytes())
    assert parsed.hash_offset is None
    assert parsed.checksum == dst.read_bytes()[parsed.checksum_offset]
    assert len(dst.read_bytes()) == len(image)


def test_missing_uri_is_rejected(tmp_path):
    image = make_image(uri=b"")
    src, ca_path = write_inputs(tmp_path, image)
    dst = tmp_path / "app-patched.bin"

    with pytest.raises(patch_firmware.PatchError, match="no AWS IoT broker URI"):
        patch_firmware.patch_image(src.read_bytes(), fake_cert("user-ca", 240), NEW_URI)
    assert run_cli(tmp_path, src, ca_path, dst=dst) == 2
    assert not dst.exists()
