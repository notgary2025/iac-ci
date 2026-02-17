"""Normalize GitHub webhook payloads into WebhookInfo."""

from __future__ import annotations

from typing import Any, Optional

from src.common.models import WebhookInfo

# Actions that indicate an actionable PR comment
ACTIONABLE_COMMENT_ACTIONS = {"created"}

# Actions that indicate an actionable PR event
ACTIONABLE_PR_ACTIONS = {"opened", "synchronize"}

# Actions that indicate an actionable issue event
ACTIONABLE_ISSUE_ACTIONS = {"opened"}

# Valid first words in a comment that indicate an iac-ci command
COMMAND_PREFIXES = {"plan", "apply", "destroy", "report", "eval", "exec", "confirm"}


def parse_github_event(
    event_type: str, payload: dict[str, Any], trigger_id: str
) -> Optional[WebhookInfo]:
    """Parse a GitHub webhook payload into WebhookInfo.

    Returns None if the event is not actionable (e.g. wrong event type,
    non-command comment, etc.).

    Args:
        event_type: The X-GitHub-Event header value.
        payload: The parsed JSON payload body.
        trigger_id: The trigger_id from the API Gateway path.
    """
    if event_type == "ping":
        return None

    if event_type == "issue_comment":
        return _parse_issue_comment(payload, trigger_id)

    if event_type == "pull_request":
        return _parse_pull_request(payload, trigger_id)

    if event_type == "issues":
        return _parse_issue(payload, trigger_id)

    return None


def _parse_issue_comment(
    payload: dict[str, Any], trigger_id: str
) -> Optional[WebhookInfo]:
    """Parse issue_comment event — this is the primary command trigger."""
    action = payload.get("action", "")
    if action not in ACTIONABLE_COMMENT_ACTIONS:
        return None

    comment_body = payload.get("comment", {}).get("body", "").strip()
    if not comment_body:
        return None

    # Check if first word looks like an iac-ci command
    first_word = comment_body.split()[0].lower()
    if first_word not in COMMAND_PREFIXES:
        return None

    issue = payload.get("issue", {})
    # issue_comment fires for both issues and PRs — check for pull_request key
    pr_number = None
    issue_number = None
    if "pull_request" in issue:
        pr_number = issue["number"]
    else:
        issue_number = issue["number"]

    repo = payload.get("repository", {})
    return WebhookInfo(
        event_type="issue_comment",
        action=action,
        repo_name=repo.get("full_name", ""),
        pr_number=pr_number,
        issue_number=issue_number,
        comment_body=comment_body,
        username=payload.get("comment", {}).get("user", {}).get("login", ""),
        trigger_id=trigger_id,
    )


def _parse_pull_request(
    payload: dict[str, Any], trigger_id: str
) -> Optional[WebhookInfo]:
    """Parse pull_request event — for auto-plan on PR open/sync."""
    action = payload.get("action", "")
    if action not in ACTIONABLE_PR_ACTIONS:
        return None

    pr = payload.get("pull_request", {})
    repo = payload.get("repository", {})
    return WebhookInfo(
        event_type="pull_request",
        action=action,
        repo_name=repo.get("full_name", ""),
        pr_number=pr.get("number"),
        username=pr.get("user", {}).get("login", ""),
        commit_hash=pr.get("head", {}).get("sha"),
        trigger_id=trigger_id,
    )


def _parse_issue(
    payload: dict[str, Any], trigger_id: str
) -> Optional[WebhookInfo]:
    """Parse issues event — for issue-driven reports."""
    action = payload.get("action", "")
    if action not in ACTIONABLE_ISSUE_ACTIONS:
        return None

    issue = payload.get("issue", {})
    body = issue.get("body", "").strip()
    if not body:
        return None

    # Check if issue body starts with an iac-ci command
    first_word = body.split()[0].lower()
    if first_word not in COMMAND_PREFIXES:
        return None

    repo = payload.get("repository", {})
    return WebhookInfo(
        event_type="issues",
        action=action,
        repo_name=repo.get("full_name", ""),
        issue_number=issue.get("number"),
        comment_body=body,
        username=issue.get("user", {}).get("login", ""),
        trigger_id=trigger_id,
    )
