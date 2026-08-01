"""Per-folder DynamoDB lock primitives; wiring is intentionally deferred."""

from typing import Any

from botocore.exceptions import ClientError

from src.core.errors import LockHeldError


def acquire(
    table: Any, repo: str, folder: str, execution_id: str, now: int, ttl: int
) -> None:
    """Acquire an unheld or expired lock, otherwise report its current holder."""
    key = {"pk": "lock", "sk": f"{repo}/{folder}"}
    try:
        table.put_item(
            Item={**key, "holder_execution_id": execution_id, "expires_at": now + ttl},
            ConditionExpression="attribute_not_exists(pk) OR expires_at < :now",
            ExpressionAttributeValues={":now": now},
        )
    except ClientError as error:
        if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        holder = table.get_item(Key=key).get("Item", {}).get("holder_execution_id", "unknown")
        raise LockHeldError(f"run already in progress (exec {holder})") from error


def release(table: Any, repo: str, folder: str, execution_id: str) -> None:
    """Release only the lock held by ``execution_id``."""
    table.delete_item(
        Key={"pk": "lock", "sk": f"{repo}/{folder}"},
        ConditionExpression="holder_execution_id = :holder",
        ExpressionAttributeValues={":holder": execution_id},
    )


def in_progress_reply(holder_execution_id: str) -> str:
    """Build the user-facing duplicate-run reply."""
    return f"Run already in progress (exec {holder_execution_id})."
