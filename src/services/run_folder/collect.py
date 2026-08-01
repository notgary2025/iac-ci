"""Collect Lambda returns only bounded state-machine-safe data."""
from src.domain.engine.result import ExecutionResult
from src.domain.engine.summary import bounded_summary


def handler(event: dict, _context: object) -> dict:
    result = ExecutionResult(event["exec_id"], bool(event["succeeded"]), event.get("steps", []), event.get("error"))
    return bounded_summary(result, event.get("pointers", {}), credential_expired=bool(event.get("credential_expired")))
