"""Core data models for iac-ci."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Command parsing
# ---------------------------------------------------------------------------

@dataclass
class Command:
    """Parsed PR comment command."""

    action: str  # plan, apply, destroy, drift, report, costs, pipeline, confirm
    folders: list[str] = field(default_factory=list)
    pipeline_name: Optional[str] = None
    report_name: Optional[str] = None
    confirmation_id: Optional[str] = None
    all_flag: bool = False

    # confirm-specific
    confirm_action: Optional[str] = None  # the action being confirmed (apply/destroy)

    def __post_init__(self):
        valid_actions = {
            "plan", "apply", "destroy", "drift", "report",
            "costs", "pipeline", "confirm",
        }
        if self.action not in valid_actions:
            raise ValueError(f"Invalid action: {self.action!r}")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass
class FolderConfig:
    """Per-folder .iac_ci/config.yaml."""

    version: int = 1
    apply: bool = True
    destroy: bool = False
    timeout: int = 300
    tf_runtime: str = "tofu:1.8"

    @property
    def binary(self) -> str:
        return self.tf_runtime.split(":")[0]

    @property
    def runtime_version(self) -> str:
        return self.tf_runtime.split(":")[1]


@dataclass
class GlobalSettings:
    """The settings block within global config."""

    destroy_wait_seconds: int = 120
    apply_wait_seconds: int = 60
    default_timeout: int = 300
    job_timeout: int = 1800
    poll_interval: int = 30
    tf_runtime: str = "tofu:1.8"


@dataclass
class CostReportFilter:
    tags: dict[str, str] = field(default_factory=dict)


@dataclass
class CostReportConfig:
    filter: CostReportFilter = field(default_factory=CostReportFilter)
    group_by: list[dict[str, str]] = field(default_factory=list)


@dataclass
class GlobalConfig:
    """Repo-root .iac_ci/config.yaml."""

    version: int = 1
    settings: GlobalSettings = field(default_factory=GlobalSettings)
    pipelines: dict[str, list[str]] = field(default_factory=dict)
    reports: dict[str, dict[str, CostReportConfig]] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Engine payload
# ---------------------------------------------------------------------------

@dataclass
class Order:
    """Single order within a job payload."""

    order_name: str
    cmds: list[str]
    timeout: int
    git_folder: Optional[str] = None
    env_vars: Optional[dict[str, str]] = None
    ssm_paths: Optional[list[str]] = None
    secret_manager_paths: Optional[list[str]] = None
    execution_target: str = "lambda"
    queue_id: Optional[str] = None
    dependencies: Optional[list[str]] = None
    must_succeed: bool = True


@dataclass
class JobPayload:
    """Full payload sent to the engine (before base64 encoding)."""

    git_repo: str
    pr_number: Optional[int] = None
    issue_number: Optional[int] = None
    git_token_location: str = ""
    username: str = ""
    flow_label: str = "exec"
    job_timeout: int = 1800
    commit_hash: Optional[str] = None
    orders: list[Order] = field(default_factory=list)

    def __post_init__(self):
        if not self.pr_number and not self.issue_number:
            raise ValueError("One of pr_number or issue_number is required")

    def to_dict(self) -> dict:
        """Serialize to dict suitable for JSON encoding."""
        d: dict = {
            "git_repo": self.git_repo,
            "git_token_location": self.git_token_location,
            "username": self.username,
            "flow_label": self.flow_label,
            "job_timeout": self.job_timeout,
            "orders": [],
        }
        if self.pr_number:
            d["pr_number"] = self.pr_number
        if self.issue_number:
            d["issue_number"] = self.issue_number
        if self.commit_hash:
            d["commit_hash"] = self.commit_hash

        for order in self.orders:
            od: dict = {
                "order_name": order.order_name,
                "cmds": order.cmds,
                "timeout": order.timeout,
                "execution_target": order.execution_target,
                "must_succeed": order.must_succeed,
            }
            if order.git_folder:
                od["git_folder"] = order.git_folder
            if order.env_vars:
                od["env_vars"] = order.env_vars
            if order.ssm_paths:
                od["ssm_paths"] = order.ssm_paths
            if order.secret_manager_paths:
                od["secret_manager_paths"] = order.secret_manager_paths
            if order.queue_id:
                od["queue_id"] = order.queue_id
            if order.dependencies:
                od["dependencies"] = order.dependencies
            d["orders"].append(od)
        return d


# ---------------------------------------------------------------------------
# Webhook info
# ---------------------------------------------------------------------------

@dataclass
class WebhookInfo:
    """Normalized webhook event data passed through the Step Function."""

    event_type: str  # issue_comment, pull_request, issues
    action: str  # created, opened, synchronize, etc.
    repo_name: str  # org/repo
    pr_number: Optional[int] = None
    issue_number: Optional[int] = None
    comment_body: Optional[str] = None
    username: str = ""
    commit_hash: Optional[str] = None
    trigger_id: str = ""
    pr_api_url: Optional[str] = None

    @property
    def target_number(self) -> int:
        """PR or issue number."""
        if self.pr_number:
            return self.pr_number
        if self.issue_number:
            return self.issue_number
        raise ValueError("No pr_number or issue_number")


# ---------------------------------------------------------------------------
# Repo settings (from DynamoDB)
# ---------------------------------------------------------------------------

@dataclass
class RepoSettings:
    """Row from iac-ci-settings DynamoDB table."""

    trigger_id: str
    repo_name: str
    git_url: str
    ssh_url: str = ""
    ssm_ssh_key: str = ""
    ssm_iac_ci_github_token: str = ""
    s3_bucket_tmp: str = ""
    remote_stateful_bucket: str = ""
    secret: str = ""
    aws_default_region: str = "us-east-1"
    engine_api_url: str = ""
    engine_webhook_secret: str = ""
    assume_role_arn: str = ""
    jwt_secret_ssm_path: str = ""
    ssm_infracost_api_key: str = ""
