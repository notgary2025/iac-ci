"""Testable atomic package preparation and engine submission sequence."""
from __future__ import annotations
import json, tempfile
from pathlib import Path
from src.domain.engine.byte_budget import check_payload_size

def prepare_and_submit(*, payload: dict, secrets: dict, encrypt, package, upload, submit) -> dict:
    """Encrypt before archive/upload; acknowledge before returning.
    Callers supply adapters so this ordering is testable without AWS.
    """
    check_payload_size(json.dumps(payload, separators=(",", ":")).encode())
    fd, plain = tempfile.mkstemp(prefix="iac-ci-secrets-", suffix=".json")
    try:
        with open(fd, "w", closefd=True) as handle: json.dump(secrets, handle)
        encrypted = encrypt(plain)
        archive = package(encrypted)  # package must write secrets.enc.json
        upload(archive)
        submit(payload)
        return payload
    finally:
        Path(plain).unlink(missing_ok=True)
