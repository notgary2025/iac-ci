"""Resolve safe folder runs and acquire their per-folder locks."""
from __future__ import annotations

import os
import time
from typing import Any

import boto3

from src.core.errors import LockHeldError
from src.core.models import FolderConfig
from src.domain.accounts.budget import compute_budget
from src.domain.engine.execution_id import compose_execution_id
from src.domain.locks import run_lock

_SAFE_ACTIONS = frozenset({"plan", "drift", "validate", "report"})


def _folder_configs(event: dict[str, Any]) -> dict[str, dict[str, Any]]:
    configs = event.get("folder_configs")
    if not isinstance(configs, dict):
        raise ValueError("folder_configs must be an object prepared by configuration resolution")
    return configs


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """Return bounded Map input and skipped lock outcomes for a safe action."""
    action = event["action"]
    if action not in _SAFE_ACTIONS:
        raise ValueError(f"unsafe action: {action}")
    repo = event["webhook_info"]["repo_name"]
    requested = event["folders"]
    if not isinstance(requested, list) or not all(isinstance(folder, str) for folder in requested):
        raise ValueError("folders must be a list of strings")
    configs = _folder_configs(event)
    folders = sorted(configs) if event.get("all_flag") else requested
    if not folders:
        raise ValueError("no folders resolved")
    run_id = event.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        run_id = f"{event['webhook_info']['trigger_id']}-{event['webhook_info']['pr_number']}"
    budget = compute_budget(30, 30, 180, 900, 60, 30)
    table = boto3.resource("dynamodb").Table(os.environ["LOCKS_TABLE_NAME"])
    now = int(time.time())
    items: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for folder in folders:
        raw = configs.get(folder)
        if not isinstance(raw, dict):
            raise ValueError(f"missing folder config for {folder}")
        config = FolderConfig(**raw)
        execution_id = compose_execution_id(run_id, folder, 1)
        try:
            run_lock.acquire(table, repo, folder, execution_id, now, budget)
        except LockHeldError as error:
            skipped.append({"folder": folder, "status": "in_progress", "reply": run_lock.in_progress_reply(str(error).removeprefix("run already in progress (exec ").removesuffix(")"))})
            continue
        items.append({"run_id": run_id, "folder": folder, "action": action, "attempt": 1, "budget": budget, "folder_config": raw, "upstream_urls": event["upstream_urls"]})
    return {**event, "run_id": run_id, "map_items": items, "skipped": skipped}
