"""Resolve safe folder runs and acquire their per-folder locks."""
from __future__ import annotations

import os
import time
from typing import Any

import boto3

from src.core.errors import LockHeldError
from src.core.models import FolderConfig
from src.domain.accounts.budget import default_budget_for_action
from src.domain.config.outer_state import resolve_outer_state
from src.domain.engine.execution_id import compose_execution_id
from src.domain.locks import run_lock
from src.platform.git.clone import cleanup_clone, shallow_clone

_SAFE_ACTIONS = frozenset({"plan", "drift", "validate", "report"})


def _resolved_config(event: dict[str, Any]) -> dict[str, Any]:
    settings, webhook = event["settings"], event["webhook_info"]
    token = boto3.client("ssm").get_parameter(Name=settings["ssm_iac_ci_github_token"], WithDecryption=True)["Parameter"]["Value"]
    clone_dir = shallow_clone(settings["git_url"], commit_hash=webhook.get("commit_hash"), token=token)
    try:
        return resolve_outer_state(clone_dir, webhook.get("comment_body") or "tf plan all", settings["upstream_urls"])
    finally:
        cleanup_clone(clone_dir)


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """Return bounded Map input and skipped lock outcomes for a safe action."""
    action = event["action"]
    if action not in _SAFE_ACTIONS:
        raise ValueError(f"unsafe action: {action}")
    repo = event["webhook_info"]["repo_name"]
    requested = event.get("folders", [])
    if not isinstance(requested, list) or not all(isinstance(folder, str) for folder in requested):
        raise ValueError("folders must be a list of strings")
    resolved = _resolved_config(event)
    configs = resolved["folder_configs"]
    folders = sorted(configs) if event.get("all_flag") else requested
    if not folders:
        raise ValueError("no folders resolved")
    run_id = event.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        run_id = f"{event['webhook_info']['trigger_id']}-{event['webhook_info']['pr_number']}"
    upstream_urls = resolved["upstream_urls"]
    if not isinstance(upstream_urls, dict) or not all(isinstance(value, str) for value in upstream_urls.values()):
        raise ValueError("upstream_urls must be an object prepared by configuration resolution")
    table = boto3.resource("dynamodb").Table(os.environ["LOCKS_TABLE_NAME"])
    now = int(time.time())
    items: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for folder in folders:
        raw = configs.get(folder)
        if not isinstance(raw, dict):
            raise ValueError(f"missing folder config for {folder}")
        config = FolderConfig(**raw)
        budget = default_budget_for_action(action, config.timeout)
        attempt = 0
        execution_id = compose_execution_id(run_id, folder, attempt)
        try:
            run_lock.acquire(table, repo, folder, execution_id, now, budget)
        except LockHeldError as error:
            skipped.append({"folder": folder, "status": "in_progress", "reply": run_lock.in_progress_reply(str(error).removeprefix("run already in progress (exec ").removesuffix(")"))})
            continue
        items.append({"run_id": run_id, "folder": folder, "action": action, "attempt": attempt, "budget": budget, "folder_config": raw, "upstream_urls": upstream_urls, "execution_id": execution_id})
    return {**event, "run_id": run_id, "map_items": items, "skipped": skipped}
