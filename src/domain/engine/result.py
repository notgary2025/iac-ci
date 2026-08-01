"""Strict parsing for engine done markers."""
from dataclasses import dataclass
from src.core.errors import MalformedResultError, TriggerMismatchError

_EXPIRY_SIGNATURES = ("expiredtoken", "expired token", "security token included in the request is expired")


def has_credential_expiry_signature(message: str) -> bool:
    return any(signature in message.lower() for signature in _EXPIRY_SIGNATURES)


@dataclass(frozen=True)
class ExecutionResult:
    trigger_id: str
    succeeded: bool
    steps: list[dict]
    error: str | None = None
    @property
    def credential_expired(self) -> bool:
        if self.succeeded:
            return False
        messages = [self.error or ""]
        messages.extend(
            step.get("output", "")
            for step in self.steps
            if isinstance(step, dict) and step.get("status") == "failed" and isinstance(step.get("output"), str)
        )
        return any(has_credential_expiry_signature(message) for message in messages)


def parse_result(value: object, expected_execution_id: str) -> ExecutionResult:
    if not isinstance(value, dict): raise MalformedResultError("done marker must be an object")
    trigger_id = value.get("trigger_id")
    if trigger_id != expected_execution_id: raise TriggerMismatchError("done marker trigger_id mismatch")
    status, steps, error = value.get("status"), value.get("steps"), value.get("error")
    if status not in {"succeeded", "failed"} or not isinstance(steps, list) or (error is not None and not isinstance(error, str)):
        raise MalformedResultError("malformed done marker")
    return ExecutionResult(trigger_id, status == "succeeded", steps, error)
