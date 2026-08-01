"""Lambda handler: iac-ci-check-confirmation

Checks if user posted 'confirm <action> <confirmation_id>' on the PR.
"""

from __future__ import annotations

from typing import Any

from src.core.logging import get_logger
from src.platform.aws.dynamo import get_confirmation, mark_confirmed
from src.platform.github.client import GitHubClient
from src.platform.aws.ssm import get_github_token

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-check-confirmation."""
    settings = event["settings"]
    webhook_info = event["webhook_info"]
    confirmation_id = event["confirmation_id"]
    action = event["action"]

    repo_name = webhook_info["repo_name"]
    pr_number = webhook_info["pr_number"]

    # Search PR comments for confirmation
    token = get_github_token(settings["ssm_iac_ci_github_token"])
    gh = GitHubClient(token)

    confirm_tag = f"confirm {action} {confirmation_id}"
    comment_id = gh.find_comment_by_tag(repo_name, pr_number, confirm_tag)

    if comment_id:
        mark_confirmed(confirmation_id)
        logger.info("Confirmation received", extra={
            "confirmation_id": confirmation_id,
            "action": action,
            "repo": repo_name,
        })
        return {**event, "confirmed": True}

    logger.info("No confirmation found", extra={
        "confirmation_id": confirmation_id,
        "action": action,
        "repo": repo_name,
    })
    return {**event, "confirmed": False}
