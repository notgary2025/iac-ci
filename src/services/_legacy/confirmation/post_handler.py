"""Lambda handler: iac-ci-post-confirmation

Posts a confirmation prompt to the PR and writes to DynamoDB.
"""

from __future__ import annotations

from typing import Any

from src.core.logging import get_logger
from src.platform.aws.dynamo import create_confirmation, update_confirmation_comment_id
from src.platform.github.client import GitHubClient
from src.platform.aws.ssm import get_github_token
from src.core.serialization import json_b64_encode

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-post-confirmation."""
    webhook_info = event["webhook_info"]
    settings = event["settings"]
    action = event["action"]
    folders = event.get("folders", [])

    repo_name = webhook_info["repo_name"]
    pr_number = webhook_info["pr_number"]
    username = webhook_info["username"]
    trigger_id = settings["trigger_id"]

    # Determine wait time based on action
    if action == "destroy":
        wait_seconds = event.get("destroy_wait_seconds", 120)
    else:
        wait_seconds = event.get("apply_wait_seconds", 60)

    # Create confirmation record
    webhook_info_b64 = json_b64_encode(webhook_info)
    confirmation = create_confirmation(
        action=action,
        folders=folders,
        pr_number=pr_number,
        repo_name=repo_name,
        owner=username,
        trigger_id=trigger_id,
        webhook_info_b64=webhook_info_b64,
        wait_seconds=wait_seconds,
    )
    confirmation_id = confirmation["confirmation_id"]

    # Build confirmation comment
    folder_list = "\n".join(f"- `{f}`" for f in folders)
    body = (
        f"## {action.capitalize()} Confirmation Required\n\n"
        f"**Action:** {action}\n"
        f"**Folders:**\n{folder_list}\n\n"
        f"**Confirmation ID:** `{confirmation_id}`\n\n"
        f"To proceed, comment within {wait_seconds} seconds:\n"
        f"```\nconfirm {action} {confirmation_id}\n```\n\n"
        f"iac-ci:::confirmation::{confirmation_id}"
    )

    # Post to PR
    token = get_github_token(settings["ssm_iac_ci_github_token"])
    gh = GitHubClient(token)
    comment_id = gh.create_comment(repo_name, pr_number, body)

    # Store comment_id for later update
    update_confirmation_comment_id(confirmation_id, comment_id)

    logger.info("Posted confirmation prompt", extra={
        "confirmation_id": confirmation_id,
        "action": action,
        "repo": repo_name,
    })

    # Return wait_seconds for the Step Function Wait state
    wait_key = f"{action}_wait_seconds"
    return {
        **event,
        "confirmation_id": confirmation_id,
        "confirmation_comment_id": comment_id,
        wait_key: wait_seconds,
    }
