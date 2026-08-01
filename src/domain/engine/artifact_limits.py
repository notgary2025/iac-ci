"""Domain policy for untrusted execution artifacts before PR rendering."""

MAX_ARTIFACT_BYTES = 262_144
"""256 KiB per artifact: bounded inbound rendering, distinct from SFN summaries."""

ALLOWED_ARTIFACT_CONTENT_TYPES = frozenset({"text/plain", "application/json"})
"""The tmp-bucket contract is text logs and JSON reports; opaque uploads are rejected."""
