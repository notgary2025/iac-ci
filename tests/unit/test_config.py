"""Tests for config loading."""

import os
import pytest

from src.config.global_config import parse_global_config, load_global_config
from src.config.folder_config import parse_folder_config, load_folder_config
from src.common.models import GlobalSettings

FIXTURES = os.path.join(os.path.dirname(__file__), "..", "fixtures")


class TestGlobalConfig:
    def test_parse_full(self):
        path = os.path.join(FIXTURES, "global_config_v1.yaml")
        cfg = load_global_config(path)
        assert cfg.version == 1
        assert cfg.settings.destroy_wait_seconds == 120
        assert cfg.settings.apply_wait_seconds == 60
        assert cfg.settings.default_timeout == 300
        assert cfg.settings.job_timeout == 1800
        assert cfg.settings.poll_interval == 30
        assert cfg.settings.tf_runtime == "tofu:1.8"

    def test_pipelines(self):
        path = os.path.join(FIXTURES, "global_config_v1.yaml")
        cfg = load_global_config(path)
        assert "update_irsa_argocd" in cfg.pipelines
        assert cfg.pipelines["update_irsa_argocd"] == [
            "terraform/irsa",
            "terraform/argocd",
        ]
        assert "full_network_stack" in cfg.pipelines
        assert len(cfg.pipelines["full_network_stack"]) == 3

    def test_reports(self):
        path = os.path.join(FIXTURES, "global_config_v1.yaml")
        cfg = load_global_config(path)
        assert "costs" in cfg.reports
        assert "all_prod_rds" in cfg.reports["costs"]
        report = cfg.reports["costs"]["all_prod_rds"]
        assert report.filter.tags == {"Environment": "production", "Project": "config0"}
        assert len(report.group_by) == 1
        assert report.group_by[0]["dimension"] == "SERVICE"

    def test_parse_empty(self):
        cfg = parse_global_config("")
        assert cfg.version == 1
        assert cfg.settings.destroy_wait_seconds == 120

    def test_parse_minimal(self):
        cfg = parse_global_config("version: 1\n")
        assert cfg.version == 1
        assert cfg.pipelines == {}


class TestFolderConfig:
    def test_parse_full(self):
        path = os.path.join(FIXTURES, "folder_config_v1.yaml")
        cfg = load_folder_config(path)
        assert cfg.version == 1
        assert cfg.apply is True
        assert cfg.destroy is False
        assert cfg.timeout == 600
        assert cfg.tf_runtime == "tofu:1.8"

    def test_defaults_from_global(self):
        gs = GlobalSettings(default_timeout=900, tf_runtime="terraform:1.5")
        cfg = parse_folder_config("version: 1\napply: false\n", gs)
        assert cfg.apply is False
        assert cfg.timeout == 900
        assert cfg.tf_runtime == "terraform:1.5"

    def test_folder_overrides_global(self):
        gs = GlobalSettings(default_timeout=900, tf_runtime="terraform:1.5")
        cfg = parse_folder_config(
            "version: 1\ntimeout: 120\ntf_runtime: 'tofu:1.9'\n", gs
        )
        assert cfg.timeout == 120
        assert cfg.tf_runtime == "tofu:1.9"

    def test_parse_empty(self):
        cfg = parse_folder_config("")
        assert cfg.apply is True
        assert cfg.destroy is False

    def test_binary_property(self):
        cfg = parse_folder_config("tf_runtime: 'terraform:1.5'\n")
        assert cfg.binary == "terraform"
        assert cfg.runtime_version == "1.5"
