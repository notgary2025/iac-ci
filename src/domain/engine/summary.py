"""Step Functions-safe result summaries."""
import json
MAX_SUMMARY_BYTES = 200_000
def bounded_summary(result: object, pointers: dict[str, str], credential_expired: bool = False) -> dict:
    summary = {"succeeded": result.succeeded, "error": result.error, "pointers": pointers}
    if credential_expired:
        summary["credential_expired"] = True
    if len(json.dumps(summary, separators=(",", ":")).encode()) > MAX_SUMMARY_BYTES: raise ValueError("summary exceeds state size budget")
    return summary
