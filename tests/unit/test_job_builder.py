"""Tests for job payload builder."""

import pytest

from src.common.models import FolderConfig, GlobalConfig, GlobalSettings, CostReportConfig
from src.package.job_builder import (
    build_cost_payload,
    build_job_payload,
    build_pipeline_payload,
)


def _global_config(**overrides):
    return GlobalConfig(
        settings=GlobalSettings(job_timeout=1800),
        pipelines=overrides.get("pipelines", {"my_pipe": ["terraform/vpc", "terraform/rds"]}),
        reports=overrides.get("reports", {"costs": {"all_prod": CostReportConfig()}}),
    )


def _folder_configs():
    return {
        "terraform/vpc": FolderConfig(tf_runtime="tofu:1.8", timeout=300),
        "terraform/rds": FolderConfig(tf_runtime="tofu:1.8", timeout=600),
    }


class TestBuildJobPayload:
    def test_single_folder_plan(self):
        payload = build_job_payload(
            action="plan",
            folders=["terraform/vpc"],
            folder_configs=_folder_configs(),
            global_config=_global_config(),
            repo_name="org/repo",
            pr_number=42,
            git_token_location="aws:::ssm:/tok",
            username="gear",
        )
        assert payload.git_repo == "org/repo"
        assert payload.pr_number == 42
        assert payload.flow_label == "plan"
        assert len(payload.orders) == 1
        assert payload.orders[0].order_name == "plan-terraform/vpc"
        assert payload.orders[0].git_folder == "terraform/vpc"
        assert payload.orders[0].dependencies is None

    def test_multiple_folders_chained(self):
        payload = build_job_payload(
            action="plan",
            folders=["terraform/vpc", "terraform/rds"],
            folder_configs=_folder_configs(),
            global_config=_global_config(),
            repo_name="org/repo",
            pr_number=42,
            username="gear",
        )
        assert len(payload.orders) == 2
        assert payload.orders[0].dependencies is None
        assert payload.orders[1].dependencies == ["plan-terraform-vpc"]

    def test_apply_uses_codebuild(self):
        payload = build_job_payload(
            action="apply",
            folders=["terraform/vpc"],
            folder_configs=_folder_configs(),
            global_config=_global_config(),
            repo_name="org/repo",
            pr_number=42,
            username="gear",
        )
        assert payload.orders[0].execution_target == "codebuild"

    def test_to_dict_roundtrip(self):
        payload = build_job_payload(
            action="plan",
            folders=["terraform/vpc"],
            folder_configs=_folder_configs(),
            global_config=_global_config(),
            repo_name="org/repo",
            pr_number=42,
            username="gear",
        )
        d = payload.to_dict()
        assert "orders" in d
        assert any(c == "tofu init -no-color" for c in d["orders"][0]["cmds"])


class TestBuildPipelinePayload:
    def test_pipeline(self):
        payload = build_pipeline_payload(
            pipeline_name="my_pipe",
            global_config=_global_config(),
            folder_configs=_folder_configs(),
            repo_name="org/repo",
            pr_number=42,
            username="gear",
        )
        assert len(payload.orders) == 2
        assert payload.orders[0].git_folder == "terraform/vpc"
        assert payload.orders[1].git_folder == "terraform/rds"


class TestBuildCostPayload:
    def test_cost_report(self):
        payload = build_cost_payload(
            report_name="all_prod",
            global_config=_global_config(),
            repo_name="org/repo",
            pr_number=42,
            username="gear",
        )
        assert len(payload.orders) == 1
        assert payload.orders[0].order_name == "costs-all_prod"
        assert "aws ce" in payload.orders[0].cmds[1]
        assert payload.orders[0].execution_target == "lambda"
