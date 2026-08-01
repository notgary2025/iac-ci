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

    action: str
    folders: list[str] = field(default_factory=list)
    check_token: Optional[str] = None
    all_flag: bool = False

    def __post_init__(self):
        valid_actions = {"plan", "drift", "validate", "report", "apply", "destroy"}
        if self.action not in valid_actions:
            raise ValueError(f"Invalid action: {self.action!r}")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass
class FolderConfig:
    """Per-folder .iac_ci/config.yaml."""

    version: int = 1
    timeout: int = 300
    tf_runtime: str = "tofu:1.8.0"
    account_alias: str = ""
    execution_target: str = "lambda"
    extra_flags: tuple[str, ...] = ()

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
    tf_runtime: str = "tofu:1.8.0"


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
    head_repo_name: Optional[str] = None
    base_repo_name: Optional[str] = None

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
    upstream_urls: dict[str, str] = field(default_factory=dict)
