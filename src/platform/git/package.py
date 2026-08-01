"""Build engine package archives from a checked-out folder."""
from __future__ import annotations
import json, os, zipfile
from pathlib import Path

def build_package(folder: str, destination: str, script: str, encrypted_secrets_path: str) -> str:
    root = Path(folder)
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in root.rglob("*"):
            if path.is_file(): archive.write(path, path.relative_to(root))
        archive.writestr("iac_ci_run.sh", script)
        archive.write(encrypted_secrets_path, "secrets.enc.json")
    return destination
