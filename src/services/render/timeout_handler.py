"""Lambda handler: iac-ci-render-timeout

Post a timeout failure comment to the PR.
"""

from __future__ import annotations

from typing import Any

from src.platform.github.client import GitHubClient, generate_search_tag
from src.core.logging import get_logger
from src.platform.aws.ssm import get_github_token

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-render-timeout."""
    settings = event["settings"]
    webhook_info = event["webhook_info"]
    action = event.get("action", "unknown")
    run_id = event.get("run_id", "unknown")
    job_timeout = event.get("job_timeout", 1800)

    repo_name = webhook_info["repo_name"]
    pr_number = webhook_info.get("pr_number")
    issue_number = webhook_info.get("issue_number")
    target_number = pr_number or issue_number

    if not target_number:
        return {**event, "render_error": "No PR or issue number"}

    body = (
        f"## &#x23F0; {action.capitalize()} Timed Out\n\n"
        f"The job did not complete within {job_timeout} seconds.\n\n"
        f"**Run ID:** `{run_id}`\n\n"
        f"Check the engine logs for details."
    )

    tag = generate_search_tag(repo_name, target_number)
    body += f"\n\n{tag}"

    token = get_github_token(settings["ssm_iac_ci_github_token"])
    gh = GitHubClient(token)

    # Clean up transient comments
    status_tag = generate_search_tag(repo_name, target_number, suffix="-status")
    gh.cleanup_comments(repo_name, target_number, [status_tag])

    comment_id = gh.delete_and_repost(repo_name, target_number, body, tag)

    logger.info("Timeout comment posted", extra={
        "repo": repo_name,
        "pr_number": target_number,
        "comment_id": comment_id,
    })

    return {**event, "comment_id": comment_id}
