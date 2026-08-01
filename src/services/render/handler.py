"""Render bounded execution outcomes into deterministic PR comments."""
from __future__ import annotations
import os
from typing import Any
import boto3
from src.domain.locks import run_lock
from src.domain.formatters.artifacts import folder_comment, summary
from src.platform.aws.s3 import list_text_prefix
from src.platform.github.client import GitHubClient, generate_search_tag

def _upsert(client: GitHubClient, repo: str, pr: int, body: str, suffix: str) -> int:
    tag = generate_search_tag(repo, pr, suffix)
    matches = client.find_comments_by_tag(repo, pr, tag)
    for comment_id in matches[1:]: client.delete_comment(repo, comment_id)
    return client.upsert_comment(repo, pr, f"{body}\n\n<!-- {tag} -->", tag)

def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    webhook = event["webhook_info"]
    repo, pr = webhook["repo_name"], webhook["pr_number"]
    token_path = event["settings"]["ssm_iac_ci_github_token"]
    token = boto3.client("ssm").get_parameter(Name=token_path, WithDecryption=True)["Parameter"]["Value"]
    client = GitHubClient(token)
    if event.get("disabled_action") in {"apply", "destroy"}:
        action = event["disabled_action"]
        _upsert(client, repo, pr, f"## {action.title()} disabled\n\nThis action is permanently disabled.", f"disabled-{action}")
        return {**event, "rendered": True}
    outcomes = [*event.get("outcomes", []), *event.get("skipped", [])]
    table = boto3.resource("dynamodb").Table(os.environ["LOCKS_TABLE_NAME"])
    for outcome in event.get("outcomes", []):
        folder = outcome["folder"]
        artifacts = list_text_prefix(os.environ["TMP_BUCKET_NAME"], f"{outcome.get('execution_id', outcome.get('exec_id', ''))}/")
        _upsert(client, repo, pr, folder_comment(folder, outcome, artifacts), f"folder-{folder}")
        execution_id = outcome.get("execution_id", outcome.get("exec_id"))
        if isinstance(execution_id, str) and execution_id:
            run_lock.release(table, repo, folder, execution_id)
    _upsert(client, repo, pr, summary(outcomes), "summary")
    return {**event, "rendered": True}
