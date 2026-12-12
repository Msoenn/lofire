"""Tests for tools/make-ca.sh; skipped when openssl is unavailable."""

from __future__ import annotations

import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "make-ca.sh"
HOST = "grill.example.lan"

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl not installed")


def run(out: Path, host: str = HOST) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), str(out), host],
        capture_output=True,
        text=True,
    )


def test_creates_ca_and_server_cert(tmp_path):
    out = tmp_path / "certs"
    result = run(out)
    assert result.returncode == 0, result.stderr

    for name in ("ca.crt", "ca.key", "server.crt", "server.key"):
        assert (out / name).is_file(), name

    assert stat.S_IMODE((out / "ca.key").stat().st_mode) == 0o600
    assert stat.S_IMODE((out / "server.key").stat().st_mode) == 0o600

    subject = subprocess.run(
        ["openssl", "x509", "-in", str(out / "ca.crt"), "-noout", "-subject"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "Grill Local CA" in subject.replace(" = ", "=")

    san = subprocess.run(
        ["openssl", "x509", "-in", str(out / "server.crt"), "-noout", "-ext", "subjectAltName"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert f"DNS:{HOST}" in san

    verified = subprocess.run(
        ["openssl", "verify", "-CAfile", str(out / "ca.crt"), str(out / "server.crt")],
        capture_output=True,
        text=True,
    )
    assert verified.returncode == 0, verified.stderr

    # 19 years in seconds; proves the certificates are long-lived, not exact days.
    for name in ("ca.crt", "server.crt"):
        still_valid = subprocess.run(
            ["openssl", "x509", "-in", str(out / name), "-noout", "-checkend", "599184000"],
            capture_output=True,
            text=True,
        )
        assert still_valid.returncode == 0, name


def test_refuses_to_overwrite(tmp_path):
    out = tmp_path / "certs"
    assert run(out).returncode == 0
    before = {name: (out / name).read_bytes() for name in ("ca.crt", "ca.key", "server.crt", "server.key")}

    result = run(out)
    assert result.returncode != 0
    assert "refusing to overwrite" in result.stderr
    assert {name: (out / name).read_bytes() for name in before} == before


def test_rejects_invalid_hostname(tmp_path):
    result = run(tmp_path / "certs", "bad host.example.lan")
    assert result.returncode != 0
    assert "invalid hostname" in result.stderr
