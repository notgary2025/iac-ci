"""Unit tests for the CodeBuild adapter."""

import base64
import json
import pytest
import yaml

from iac_ci.executor.buildspec import BuildSpec
from iac_ci.executor.adapters.codebuild_adapter import CodeBuildAdapter, _spec_to_dict


@pytest.fixture
def adapter(sample_buildspec_dict):
    spec = BuildSpec.from_dict(sample_buildspec_dict)
    return CodeBuildAdapter(buildspec=spec)


class TestToCodebuildYaml:
    def test_produces_valid_yaml(self, adapter):
        result = adapter.to_codebuild_yaml()
        parsed = yaml.safe_load(result)
        assert parsed["version"] == 0.2

    def test_includes_env_variables(self, adapter):
        result = adapter.to_codebuild_yaml()
        parsed = yaml.safe_load(result)
        assert parsed["env"]["variables"]["TMPDIR"] == "/tmp"
        assert parsed["env"]["variables"]["MY_VAR"] == "hello"

    def test_includes_phases(self, adapter):
        result = adapter.to_codebuild_yaml()
        parsed = yaml.safe_load(result)
        assert "pre_build" in parsed["phases"]
        assert "build" in parsed["phases"]
        assert "post_build" in parsed["phases"]
        assert "finalize" in parsed["phases"]

    def test_phase_commands(self, adapter):
        result = adapter.to_codebuild_yaml()
        parsed = yaml.safe_load(result)
        assert parsed["phases"]["build"]["commands"] == ["echo building"]

    def test_on_failure_preserved(self, adapter):
        result = adapter.to_codebuild_yaml()
        parsed = yaml.safe_load(result)
        assert parsed["phases"]["pre_build"]["on-failure"] == "ABORT"
        assert parsed["phases"]["post_build"]["on-failure"] == "CONTINUE"

    def test_parameter_store_rendered(self):
        raw = {
            "env": {"parameter-store": {"SSM_VAL": "/my/param"}},
            "phases": {"build": {"commands": ["echo ok"]}},
        }
        spec = BuildSpec.from_dict(raw)
        adapter = CodeBuildAdapter(buildspec=spec)
        result = adapter.to_codebuild_yaml()
        parsed = yaml.safe_load(result)
        assert parsed["env"]["parameter-store"]["SSM_VAL"] == "/my/param"

    def test_empty_buildspec(self):
        spec = BuildSpec.from_dict({"phases": {}})
        adapter = CodeBuildAdapter(buildspec=spec)
        result = adapter.to_codebuild_yaml()
        parsed = yaml.safe_load(result)
        assert parsed["version"] == 0.2


class TestToExecutorYaml:
    def test_produces_valid_yaml(self, adapter):
        result = adapter.to_executor_yaml()
        parsed = yaml.safe_load(result)
        assert parsed["version"] == 0.2

    def test_contains_buildspec_b64(self, adapter):
        result = adapter.to_executor_yaml()
        parsed = yaml.safe_load(result)
        b64_val = parsed["env"]["variables"]["BUILDSPEC_B64"]
        decoded = json.loads(base64.b64decode(b64_val))
        assert "phases" in decoded
        assert "env" in decoded

    def test_install_phase(self, adapter):
        result = adapter.to_executor_yaml()
        parsed = yaml.safe_load(result)
        assert "install" in parsed["phases"]
        assert "pip install" in parsed["phases"]["install"]["commands"][0]

    def test_build_phase_runs_executor(self, adapter):
        result = adapter.to_executor_yaml()
        parsed = yaml.safe_load(result)
        build_cmd = parsed["phases"]["build"]["commands"][0]
        assert "python -m iac_ci.executor" in build_cmd

    def test_custom_package_s3(self, adapter):
        result = adapter.to_executor_yaml(
            executor_package_s3="s3://my-bucket/executor.zip"
        )
        parsed = yaml.safe_load(result)
        install_cmd = parsed["phases"]["install"]["commands"][0]
        assert "s3://my-bucket/executor.zip" in install_cmd


class TestGetEnvVarsForOverride:
    def test_returns_codebuild_format(self, adapter):
        overrides = adapter.get_env_vars_for_override()
        assert isinstance(overrides, list)
        for item in overrides:
            assert "name" in item
            assert "value" in item
            assert item["type"] == "PLAINTEXT"

    def test_skips_aws_creds(self):
        raw = {
            "env": {
                "variables": {
                    "FOO": "bar",
                    "AWS_ACCESS_KEY_ID": "AKIA...",
                    "AWS_SECRET_ACCESS_KEY": "secret",
                    "AWS_SESSION_TOKEN": "token",
                }
            },
            "phases": {"build": {"commands": ["echo ok"]}},
        }
        spec = BuildSpec.from_dict(raw)
        adapter = CodeBuildAdapter(buildspec=spec)
        overrides = adapter.get_env_vars_for_override()
        names = [o["name"] for o in overrides]
        assert "FOO" in names
        assert "AWS_ACCESS_KEY_ID" not in names
        assert "AWS_SECRET_ACCESS_KEY" not in names

    def test_skips_codebuild_prefixed(self):
        raw = {
            "env": {
                "variables": {
                    "GOOD": "yes",
                    "CODEBUILD_BUILD_ID": "should-skip",
                }
            },
            "phases": {"build": {"commands": ["echo ok"]}},
        }
        spec = BuildSpec.from_dict(raw)
        adapter = CodeBuildAdapter(buildspec=spec)
        overrides = adapter.get_env_vars_for_override()
        names = [o["name"] for o in overrides]
        assert "GOOD" in names
        assert "CODEBUILD_BUILD_ID" not in names


class TestSpecToDict:
    def test_roundtrip(self, sample_buildspec_dict):
        spec = BuildSpec.from_dict(sample_buildspec_dict)
        d = _spec_to_dict(spec)
        # Re-parse and verify
        spec2 = BuildSpec.from_dict(d)
        assert spec2.phase_names() == spec.phase_names()
        assert spec2.env.variables == spec.env.variables
