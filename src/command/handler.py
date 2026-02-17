"""Lambda handler: iac-ci-parse-command

First Step Function state. Parses the command from the webhook event and
returns routing data for the Choice state.
"""

from __future__ import annotations

from typing import Any

from src.common.logging import get_logger
from src.command.grammar import ParseError, parse_command

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-parse-command.

    Input: Step Function state with webhook_info and settings.
    Output: Adds 'action', 'folders', 'pipeline_name', etc. to the state.
    """
    webhook_info = event["webhook_info"]
    comment_body = webhook_info.get("comment_body", "")

    if not comment_body:
        # pull_request events (auto-plan) don't have comment_body
        if webhook_info["event_type"] == "pull_request":
            return {
                **event,
                "action": "plan",
                "folders": [],
                "all_flag": True,
                "auto_plan": True,
            }
        return {**event, "action": "noop"}

    try:
        cmd = parse_command(comment_body)
    except ParseError as e:
        logger.warning("Failed to parse command", extra={
            "repo": webhook_info.get("repo_name"),
            "error": str(e),
        })
        return {**event, "action": "noop", "parse_error": str(e)}

    # Issue-driven commands: restrict to read-only
    if webhook_info.get("issue_number") and not webhook_info.get("pr_number"):
        if cmd.action in ("apply", "destroy", "confirm"):
            logger.warning("Mutating action from issue context blocked", extra={
                "action": cmd.action,
                "repo": webhook_info.get("repo_name"),
            })
            return {
                **event,
                "action": "noop",
                "parse_error": f"{cmd.action} is not allowed from issues",
            }

    result = {
        **event,
        "action": cmd.action,
        "folders": cmd.folders,
        "all_flag": cmd.all_flag,
    }

    if cmd.pipeline_name:
        result["pipeline_name"] = cmd.pipeline_name
    if cmd.report_name:
        result["report_name"] = cmd.report_name
    if cmd.confirmation_id:
        result["confirmation_id"] = cmd.confirmation_id
    if cmd.confirm_action:
        result["confirm_action"] = cmd.confirm_action

    return result
