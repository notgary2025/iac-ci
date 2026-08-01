"""Base64 encoding/decoding helpers."""

from __future__ import annotations

import base64
import json


def b64_encode(data: str | bytes) -> str:
    """Encode string or bytes to base64 string."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    return base64.b64encode(data).decode("utf-8")


def b64_decode(data: str) -> str:
    """Decode base64 string to UTF-8 string."""
    return base64.b64decode(data).decode("utf-8")


def b64_decode_bytes(data: str) -> bytes:
    """Decode base64 string to raw bytes."""
    return base64.b64decode(data)


def json_b64_encode(obj: dict | list) -> str:
    """JSON-serialize then base64-encode."""
    return b64_encode(json.dumps(obj, separators=(",", ":")))


def json_b64_decode(data: str) -> dict | list:
    """Base64-decode then JSON-deserialize."""
    return json.loads(b64_decode(data))
