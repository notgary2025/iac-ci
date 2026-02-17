"""Tests for command validation."""

import pytest

from src.command.validator import ValidationError, validate_command
from src.common.models import (
    Command,
    CostReportConfig,
    FolderConfig,
    GlobalConfig,
    GlobalSettings,
)


def _global_config(**overrides):
    return GlobalConfig(
        pipelines=overrides.get("pipelines", {"my_pipe": ["terraform/vpc"]}),
        reports=overrides.get("reports", {
            "costs": {"all_prod_rds": CostReportConfig()}
        }),
    )


def _folder_configs(**overrides):
    defaults = {
        "terraform/vpc": FolderConfig(apply=True, destroy=False),
        "terraform/rds": FolderConfig(apply=True, destroy=True),
    }
    defaults.update(overrides)
    return defaults


class TestPlanValidation:
    def test_valid_folder(self):
        cmd = Command(action="plan", folders=["terraform/vpc"])
        validate_command(cmd, _global_config(), _folder_configs())

    def test_unknown_folder(self):
        cmd = Command(action="plan", folders=["terraform/unknown"])
        with pytest.raises(ValidationError, match="no .iac_ci/config.yaml"):
            validate_command(cmd, _global_config(), _folder_configs())


class TestApplyValidation:
    def test_allowed(self):
        cmd = Command(action="apply", folders=["terraform/vpc"])
        validate_command(cmd, _global_config(), _folder_configs())

    def test_disabled(self):
        fcs = {"terraform/vpc": FolderConfig(apply=False)}
        cmd = Command(action="apply", folders=["terraform/vpc"])
        with pytest.raises(ValidationError, match="apply is disabled"):
            validate_command(cmd, _global_config(), fcs)


class TestDestroyValidation:
    def test_allowed(self):
        cmd = Command(action="destroy", folders=["terraform/rds"])
        validate_command(cmd, _global_config(), _folder_configs())

    def test_disabled(self):
        cmd = Command(action="destroy", folders=["terraform/vpc"])
        with pytest.raises(ValidationError, match="destroy is disabled"):
            validate_command(cmd, _global_config(), _folder_configs())


class TestReportValidation:
    def test_all_flag(self):
        cmd = Command(action="report", all_flag=True)
        validate_command(cmd, _global_config())

    def test_folders(self):
        cmd = Command(action="report", folders=["terraform/vpc"])
        validate_command(cmd, _global_config(), _folder_configs())


class TestDriftValidation:
    def test_all_flag(self):
        cmd = Command(action="drift", all_flag=True)
        validate_command(cmd, _global_config())


class TestPipelineValidation:
    def test_valid(self):
        cmd = Command(action="pipeline", pipeline_name="my_pipe")
        validate_command(cmd, _global_config())

    def test_missing(self):
        cmd = Command(action="pipeline", pipeline_name="nonexistent")
        with pytest.raises(ValidationError, match="not found"):
            validate_command(cmd, _global_config())

    def test_no_name(self):
        cmd = Command(action="pipeline")
        with pytest.raises(ValidationError, match="required"):
            validate_command(cmd, _global_config())


class TestCostsValidation:
    def test_valid(self):
        cmd = Command(action="costs", report_name="all_prod_rds")
        validate_command(cmd, _global_config())

    def test_missing(self):
        cmd = Command(action="costs", report_name="nonexistent")
        with pytest.raises(ValidationError, match="not found"):
            validate_command(cmd, _global_config())

    def test_no_name(self):
        cmd = Command(action="costs")
        with pytest.raises(ValidationError, match="required"):
            validate_command(cmd, _global_config())


class TestConfirmValidation:
    def test_confirm_skips_folder_validation(self):
        cmd = Command(action="confirm", confirm_action="apply", confirmation_id="abc")
        validate_command(cmd, _global_config())
