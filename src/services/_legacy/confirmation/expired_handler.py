"""Lambda handler: iac-ci-confirmation-expired

Updates the confirmation PR comment to show expiry.
"""

from __future__ import annotations

from typing import Any

from src.core.logging import get_logger
from src.platform.github.client import GitHubClient
from src.platform.aws.ssm import get_github_token

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-confirmation-expired."""
    settings = event["settings"]
    webhook_info = event["webhook_info"]
    action = event["action"]
    folders = event.get("folders", [])
    confirmation_id = event["confirmation_id"]
    confirmation_comment_id = event.get("confirmation_comment_id")

    repo_name = webhook_info["repo_name"]
    pr_number = webhook_info["pr_number"]

    # Build expiry comment
    folder_list = "\n".join(f"- `{f}`" for f in folders)
    body = (
        f"## {action.capitalize()} Confirmation Expired\n\n"
        f"**Action:** {action}\n"
        f"**Folders:**\n{folder_list}\n\n"
        f"No confirmation received. No action taken.\n\n"
        f"iac-ci:::confirmation::{confirmation_id}"
    )

    token = get_github_token(settings["ssm_iac_ci_github_token"])
    gh = GitHubClient(token)

    if confirmation_comment_id:
        gh.update_comment(repo_name, confirmation_comment_id, body)
    else:
        gh.create_comment(repo_name, pr_number, body)

    logger.info("Confirmation expired", extra={
        "confirmation_id": confirmation_id,
        "action": action,
        "repo": repo_name,
    })

    return {**event, "expired": True}
