"""Tests for core data models."""

import json
import pytest

from src.common.models import (
    Command,
    FolderConfig,
    GlobalConfig,
    GlobalSettings,
    JobPayload,
    Order,
    RepoSettings,
    WebhookInfo,
)
from src.common.serialization import (
    b64_decode,
    b64_encode,
    json_b64_decode,
    json_b64_encode,
)


class TestCommand:
    def test_valid_actions(self):
        for action in ("plan", "apply", "destroy", "drift", "report", "costs", "pipeline", "confirm"):
            cmd = Command(action=action)
            assert cmd.action == action

    def test_invalid_action(self):
        with pytest.raises(ValueError, match="Invalid action"):
            Command(action="invalid")

    def test_plan_with_folders(self):
        cmd = Command(action="plan", folders=["terraform/vpc", "terraform/rds"])
        assert cmd.folders == ["terraform/vpc", "terraform/rds"]
        assert not cmd.all_flag

    def test_confirm_fields(self):
        cmd = Command(
            action="confirm",
            confirm_action="destroy",
            confirmation_id="abc123",
        )
        assert cmd.confirm_action == "destroy"
        assert cmd.confirmation_id == "abc123"


class TestFolderConfig:
    def test_defaults(self):
        fc = FolderConfig()
        assert fc.apply is True
        assert fc.destroy is False
        assert fc.timeout == 300
        assert fc.tf_runtime == "tofu:1.8"

    def test_binary_property(self):
        fc = FolderConfig(tf_runtime="terraform:1.5")
        assert fc.binary == "terraform"
        assert fc.runtime_version == "1.5"


class TestJobPayload:
    def test_requires_pr_or_issue(self):
        with pytest.raises(ValueError, match="pr_number or issue_number"):
            JobPayload(git_repo="org/repo")

    def test_to_dict_with_pr(self):
        payload = JobPayload(
            git_repo="org/repo",
            pr_number=42,
            git_token_location="aws:::ssm:/tok",
            username="gear",
            flow_label="plan",
            orders=[
                Order(
                    order_name="plan-vpc",
                    cmds=["tofu init", "tofu plan"],
                    timeout=300,
                    git_folder="terraform/vpc",
                    execution_target="lambda",
                    queue_id="vpc",
                ),
            ],
        )
        d = payload.to_dict()
        assert d["git_repo"] == "org/repo"
        assert d["pr_number"] == 42
        assert "issue_number" not in d
        assert len(d["orders"]) == 1
        assert d["orders"][0]["cmds"] == ["tofu init", "tofu plan"]
        assert d["orders"][0]["git_folder"] == "terraform/vpc"

    def test_to_dict_with_issue(self):
        payload = JobPayload(
            git_repo="org/repo",
            issue_number=10,
            username="gear",
        )
        d = payload.to_dict()
        assert "pr_number" not in d
        assert d["issue_number"] == 10

    def test_order_optional_fields_omitted(self):
        payload = JobPayload(
            git_repo="org/repo",
            pr_number=1,
            orders=[
                Order(order_name="test", cmds=["echo hi"], timeout=60),
            ],
        )
        d = payload.to_dict()
        order = d["orders"][0]
        assert "git_folder" not in order
        assert "env_vars" not in order
        assert "ssm_paths" not in order
        assert "dependencies" not in order


class TestWebhookInfo:
    def test_target_number_pr(self):
        info = WebhookInfo(
            event_type="issue_comment",
            action="created",
            repo_name="org/repo",
            pr_number=42,
        )
        assert info.target_number == 42

    def test_target_number_issue(self):
        info = WebhookInfo(
            event_type="issues",
            action="opened",
            repo_name="org/repo",
            issue_number=10,
        )
        assert info.target_number == 10

    def test_target_number_missing(self):
        info = WebhookInfo(
            event_type="issues",
            action="opened",
            repo_name="org/repo",
        )
        with pytest.raises(ValueError):
            _ = info.target_number


class TestSerialization:
    def test_roundtrip_string(self):
        original = "hello world"
        encoded = b64_encode(original)
        decoded = b64_decode(encoded)
        assert decoded == original

    def test_roundtrip_bytes(self):
        original = b"binary data"
        encoded = b64_encode(original)
        decoded = b64_decode(encoded)
        assert decoded == "binary data"

    def test_json_roundtrip(self):
        original = {"key": "value", "num": 42, "list": [1, 2, 3]}
        encoded = json_b64_encode(original)
        decoded = json_b64_decode(encoded)
        assert decoded == original
