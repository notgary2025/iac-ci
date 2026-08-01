"""PollDone Lambda with a hard budget deadline."""
import os
import time

from botocore.exceptions import ClientError
from src.core.errors import CredentialExpiredError, PollDeadlineExceededError, TriggerMismatchError
from src.domain.engine.result import has_credential_expiry_signature, parse_result
from src.platform.aws.s3 import get_json


def handler(event: dict, _context: object) -> dict:
    deadline = time.monotonic() + int(event["budget"])
    exec_id, attempt = event["exec_id"], int(event["attempt"])
    while time.monotonic() < deadline:
        try:
            marker = get_json(os.environ["DONE_BUCKET_NAME"], f"{exec_id}/done")
        except ClientError as error:
            if has_credential_expiry_signature(str(error)):
                raise CredentialExpiredError("done-marker credentials expired") from error
            raise
        if marker is not None:
            try:
                result = parse_result(marker, exec_id)
            except TriggerMismatchError:
                # A stale marker from an abandoned attempt is noise; retain polling.
                time.sleep(min(1, max(0, deadline - time.monotonic())))
                continue
            pointers = {
                "artifacts": f"s3://{os.environ['PACKAGE_BUCKET_NAME']}/{exec_id}/artifacts",
                "done": f"s3://{os.environ['DONE_BUCKET_NAME']}/{exec_id}/done",
            }
            return {"exec_id": exec_id, "attempt": attempt, "succeeded": result.succeeded, "error": result.error, "credential_expired": result.credential_expired, "steps": result.steps, "pointers": pointers}
        time.sleep(min(1, max(0, deadline - time.monotonic())))
    raise PollDeadlineExceededError(f"done marker deadline exceeded for {exec_id}")
