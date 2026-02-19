"""Assemble a complete engine JobPayload from resolved commands."""

from __future__ import annotations

from typing import Any, Optional

from src.common.models import (
    FolderConfig,
    GlobalConfig,
    JobPayload,
    Order,
)
from src.package.cmd_resolver import ResolvedOrder, resolve_commands
from src.package.cost_query import build_cost_commands


def build_job_payload(
    action: str,
    folders: list[str],
    folder_configs: dict[str, FolderConfig],
    global_config: GlobalConfig,
    repo_name: str,
    pr_number: Optional[int] = None,
    issue_number: Optional[int] = None,
    git_token_location: str = "",
    username: str = "",
    ssm_paths: Optional[list[str]] = None,
    commit_hash: Optional[str] = None,
) -> JobPayload:
    """Build a complete job payload for folder-based commands.

    Each folder becomes one order. Orders are chained sequentially
    (each depends on the previous) for pipeline-style execution.
    """
    orders = []
    prev_queue_id: Optional[str] = None

    for folder in folders:
        fc = folder_configs[folder]
        resolved = resolve_commands(action, fc)

        queue_id = f"{action}-{folder.replace('/', '-')}"
        order = Order(
            order_name=f"{action}-{folder}",
            cmds=resolved.cmds,
            timeout=resolved.timeout,
            git_folder=folder,
            execution_target=resolved.execution_target,
            queue_id=queue_id,
            dependencies=[prev_queue_id] if prev_queue_id else None,
            must_succeed=True,
            ssm_paths=ssm_paths,
        )
        orders.append(order)
        prev_queue_id = queue_id

    return JobPayload(
        git_repo=repo_name,
        pr_number=pr_number,
        issue_number=issue_number,
        git_token_location=git_token_location,
        username=username,
        flow_label=action,
        job_timeout=global_config.settings.job_timeout,
        commit_hash=commit_hash,
        orders=orders,
    )


def build_pipeline_payload(
    pipeline_name: str,
    global_config: GlobalConfig,
    folder_configs: dict[str, FolderConfig],
    repo_name: str,
    pr_number: Optional[int] = None,
    issue_number: Optional[int] = None,
    git_token_location: str = "",
    username: str = "",
    ssm_paths: Optional[list[str]] = None,
    commit_hash: Optional[str] = None,
) -> JobPayload:
    """Build a job payload for a pipeline command.

    Pipeline folders execute sequentially (chained dependencies).
    The action for pipeline orders is always 'plan' (the pipeline
    definition determines the actual action in the IaC layer).
    """
    folders = global_config.pipelines[pipeline_name]
    return build_job_payload(
        action="plan",
        folders=folders,
        folder_configs=folder_configs,
        global_config=global_config,
        repo_name=repo_name,
        pr_number=pr_number,
        issue_number=issue_number,
        git_token_location=git_token_location,
        username=username,
        ssm_paths=ssm_paths,
        commit_hash=commit_hash,
    )


def build_cost_payload(
    report_name: str,
    global_config: GlobalConfig,
    repo_name: str,
    pr_number: Optional[int] = None,
    issue_number: Optional[int] = None,
    git_token_location: str = "",
    username: str = "",
    commit_hash: Optional[str] = None,
) -> JobPayload:
    """Build a job payload for a cost report command."""
    report_config = global_config.reports["costs"][report_name]
    cmds = build_cost_commands(report_config)

    order = Order(
        order_name=f"costs-{report_name}",
        cmds=cmds,
        timeout=60,
        execution_target="lambda",
        queue_id=f"costs-{report_name}",
        must_succeed=True,
    )

    return JobPayload(
        git_repo=repo_name,
        pr_number=pr_number,
        issue_number=issue_number,
        git_token_location=git_token_location,
        username=username,
        flow_label="costs",
        job_timeout=global_config.settings.job_timeout,
        commit_hash=commit_hash,
        orders=[order],
    )
