"""Tests for command resolution."""

import pytest

from src.common.models import FolderConfig
from src.package.cmd_resolver import (
    resolve_apply,
    resolve_commands,
    resolve_destroy,
    resolve_drift,
    resolve_plan,
)


class TestResolvePlan:
    def test_tofu(self):
        fc = FolderConfig(tf_runtime="tofu:1.8", timeout=300)
        result = resolve_plan(fc)
        assert "_emit.py" in result.cmds[0]  # emit setup command
        assert any("tofu" in c and "tar" in c for c in result.cmds)  # tofu install
        assert any("tfsec-linux-amd64" in c for c in result.cmds)  # tfsec install
        assert any("infracost-linux-amd64" in c for c in result.cmds)  # infracost install
        assert any(c == "tofu init -no-color" for c in result.cmds)
        assert any("tofu plan -out=plan.out -no-color" in c for c in result.cmds)
        assert "tfsec" in result.cmds[-3]
        assert "infracost" in result.cmds[-2]
        assert "_emit.py post_process" in result.cmds[-1]
        assert result.execution_target == "codebuild"
        assert result.timeout == 300

    def test_terraform(self):
        fc = FolderConfig(tf_runtime="terraform:1.5", timeout=600)
        result = resolve_plan(fc)
        assert "_emit.py" in result.cmds[0]
        assert any("hashicorp.com/terraform" in c for c in result.cmds)  # terraform install
        assert any(c == "terraform init -no-color" for c in result.cmds)
        assert result.timeout == 600


class TestResolveApply:
    def test_basic(self):
        fc = FolderConfig(tf_runtime="tofu:1.8")
        result = resolve_apply(fc)
        assert any("tofu" in c and "tar" in c for c in result.cmds)  # tofu install
        assert "tofu init -no-color" in result.cmds
        assert "tofu apply -auto-approve -no-color" in result.cmds
        assert result.execution_target == "codebuild"


class TestResolveDestroy:
    def test_basic(self):
        fc = FolderConfig(tf_runtime="tofu:1.8")
        result = resolve_destroy(fc)
        assert "tofu destroy -auto-approve -no-color" in result.cmds
        assert result.execution_target == "codebuild"


class TestResolveDrift:
    def test_basic(self):
        fc = FolderConfig(tf_runtime="tofu:1.8")
        result = resolve_drift(fc)
        assert "_emit.py" in result.cmds[0]
        assert any("tofu plan -detailed-exitcode -no-color" in c for c in result.cmds)
        assert result.execution_target == "codebuild"


class TestResolveCommands:
    def test_all_actions(self):
        fc = FolderConfig()
        for action in ("plan", "apply", "destroy", "drift", "report"):
            result = resolve_commands(action, fc)
            assert len(result.cmds) > 0

    def test_unknown_action(self):
        with pytest.raises(KeyError):
            resolve_commands("unknown", FolderConfig())
