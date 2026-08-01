"""Stable execution identifiers with attempt uniqueness."""
import hashlib
def compose_execution_id(outer_run_id: str, folder: str, attempt: int) -> str:
    if not outer_run_id or not folder or attempt < 0: raise ValueError("invalid execution id inputs")
    digest = hashlib.sha256(folder.encode()).hexdigest()[:12]
    return f"{outer_run_id}.{digest}.{attempt}"
