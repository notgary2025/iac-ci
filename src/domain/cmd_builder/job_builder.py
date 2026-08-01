"""Superseded engine-v2 job payload builder retained in place pending migration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.core.models import FolderConfig, GlobalConfig
from src.domain.cmd_builder.cmd_resolver import resolve_commands


@dataclass
class Order:
    """Legacy order representation private to the parked v2 builder."""

    order_name: str
    cmds: list[str]
    timeout: int
    git_folder: Optional[str] = None
    ssm_paths: Optional[list[str]] = None
    execution_target: str = "lambda"
    queue_id: Optional[str] = None
    dependencies: Optional[list[str]] = None
    must_succeed: bool = True


@dataclass
class JobPayload:
    """Legacy engine-v2 payload representation private to this parked module."""

    git_repo: str
    pr_number: Optional[int] = None
    issue_number: Optional[int] = None
    git_token_location: str = ""
    username: str = ""
    flow_label: str = "exec"
    job_timeout: int = 1800
    commit_hash: Optional[str] = None
    orders: list[Order] = field(default_factory=list)

    def to_dict(self) -> dict:
        result = {
            "git_repo": self.git_repo,
            "git_token_location": self.git_token_location,
            "username": self.username,
            "flow_label": self.flow_label,
            "job_timeout": self.job_timeout,
            "orders": [],
        }
        if self.pr_number:
            result["pr_number"] = self.pr_number
        if self.issue_number:
            result["issue_number"] = self.issue_number
        if self.commit_hash:
            result["commit_hash"] = self.commit_hash
        for order in self.orders:
            item = {
                "order_name": order.order_name,
                "cmds": order.cmds,
                "timeout": order.timeout,
                "execution_target": order.execution_target,
                "must_succeed": order.must_succeed,
            }
            if order.git_folder:
                item["git_folder"] = order.git_folder
            if order.ssm_paths:
                item["ssm_paths"] = order.ssm_paths
            if order.queue_id:
                item["queue_id"] = order.queue_id
            if order.dependencies:
                item["dependencies"] = order.dependencies
            result["orders"].append(item)
        return result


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
    """Build the parked v2 payload for read-only folder commands."""
    orders: list[Order] = []
    previous_queue_id: Optional[str] = None
    for folder in folders:
        resolved = resolve_commands(action, folder_configs[folder])
        queue_id = f"{action}-{folder.replace('/', '-')}"
        orders.append(Order(
            order_name=f"{action}-{folder}", cmds=resolved.cmds,
            timeout=resolved.timeout, git_folder=folder,
            execution_target=resolved.execution_target, queue_id=queue_id,
            dependencies=[previous_queue_id] if previous_queue_id else None,
            ssm_paths=ssm_paths,
        ))
        previous_queue_id = queue_id
    return JobPayload(
        git_repo=repo_name, pr_number=pr_number, issue_number=issue_number,
        git_token_location=git_token_location, username=username, flow_label=action,
        job_timeout=global_config.settings.job_timeout, commit_hash=commit_hash,
        orders=orders,
    )


def build_pipeline_payload(*args: object, **kwargs: object) -> JobPayload:
    """Fail loud: pipeline commands are removed from the v3 command grammar."""
    raise NotImplementedError("pipeline commands are disabled pending v3 migration")


def build_cost_payload(*args: object, **kwargs: object) -> JobPayload:
    """Fail loud: cost commands are removed from the v3 command grammar."""
    raise NotImplementedError("cost commands are disabled pending v3 migration")
