"""DynamoDB helpers for iac-ci tables."""

from __future__ import annotations

import os
import time
import uuid
from typing import Any, Optional

import boto3
from src.core.models import RepoSettings


def _table(table_name: str):
    return boto3.resource("dynamodb").Table(table_name)


# ---------------------------------------------------------------------------
# iac-ci-settings table
# ---------------------------------------------------------------------------

def get_repo_settings(trigger_id: str, table_name: str = os.environ.get("SETTINGS_TABLE_NAME", "iac-ci-settings")) -> RepoSettings:
    """Fetch repo settings by trigger_id."""
    table = _table(table_name)
    resp = table.get_item(Key={"trigger_id": trigger_id})
    item = resp.get("Item")
    if not item:
        raise ValueError(f"No settings found for trigger_id={trigger_id!r}")
    return RepoSettings(
        trigger_id=item["trigger_id"],
        repo_name=item["repo_name"],
        git_url=item["git_url"],
        ssh_url=item.get("ssh_url", ""),
        ssm_ssh_key=item.get("ssm_ssh_key", ""),
        ssm_iac_ci_github_token=item.get("ssm_iac_ci_github_token", ""),
        s3_bucket_tmp=item.get("s3_bucket_tmp", ""),
        remote_stateful_bucket=item.get("remote_stateful_bucket", ""),
        secret=item.get("secret", ""),
        aws_default_region=item.get("aws_default_region", "us-east-1"),
        engine_api_url=item.get("engine_api_url", ""),
        engine_webhook_secret=item.get("engine_webhook_secret", ""),
        assume_role_arn=item.get("assume_role_arn", ""),
        jwt_secret_ssm_path=item.get("jwt_secret_ssm_path", ""),
        ssm_infracost_api_key=item.get("ssm_infracost_api_key", ""),
        upstream_urls=item.get("upstream_urls", {}),
    )


# ---------------------------------------------------------------------------
# iac-ci-confirmations table
# ---------------------------------------------------------------------------

def create_confirmation(
    action: str,
    folders: list[str],
    pr_number: int,
    repo_name: str,
    owner: str,
    trigger_id: str,
    webhook_info_b64: str,
    wait_seconds: int,
    table_name: str = os.environ.get("CONFIRMATIONS_TABLE_NAME", "iac-ci-confirmations"),
) -> dict[str, Any]:
    """Create a new confirmation record. Returns the full item including confirmation_id."""
    table = _table(table_name)
    confirmation_id = uuid.uuid4().hex[:8]
    now = int(time.time())
    item = {
        "confirmation_id": confirmation_id,
        "action": action,
        "folders": folders,
        "pr_number": pr_number,
        "repo_name": repo_name,
        "owner": owner,
        "trigger_id": trigger_id,
        "webhook_info_b64": webhook_info_b64,
        "created_at": now,
        "expires_at": now + wait_seconds,
        "confirmed": False,
        "ttl": now + wait_seconds + 60,
    }
    table.put_item(Item=item)
    return item


def get_confirmation(
    confirmation_id: str, table_name: str = os.environ.get("CONFIRMATIONS_TABLE_NAME", "iac-ci-confirmations"),
) -> Optional[dict[str, Any]]:
    """Fetch a confirmation record."""
    table = _table(table_name)
    resp = table.get_item(Key={"confirmation_id": confirmation_id})
    return resp.get("Item")


def mark_confirmed(
    confirmation_id: str, table_name: str = os.environ.get("CONFIRMATIONS_TABLE_NAME", "iac-ci-confirmations"),
) -> None:
    """Mark a confirmation as confirmed."""
    table = _table(table_name)
    table.update_item(
        Key={"confirmation_id": confirmation_id},
        UpdateExpression="SET confirmed = :val",
        ExpressionAttributeValues={":val": True},
    )


def update_confirmation_comment_id(
    confirmation_id: str,
    comment_id: int,
    table_name: str = os.environ.get("CONFIRMATIONS_TABLE_NAME", "iac-ci-confirmations"),
) -> None:
    """Store the PR comment ID for the confirmation prompt."""
    table = _table(table_name)
    table.update_item(
        Key={"confirmation_id": confirmation_id},
        UpdateExpression="SET comment_id = :val",
        ExpressionAttributeValues={":val": comment_id},
    )


def get_account_alias(alias: str, table_name: str = os.environ.get("SETTINGS_TABLE_NAME", "iac-ci-settings")) -> dict[str, Any]:
    """Fetch the account-alias settings row or fail loud when unknown."""
    item = _table(table_name).get_item(Key={"pk": "account", "sk": alias}).get("Item")
    if not item: raise ValueError(f"Unknown account alias: {alias!r}")
    return item
