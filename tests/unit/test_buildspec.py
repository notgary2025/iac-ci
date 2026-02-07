"""Unit tests for buildspec parser and validator."""

import pytest
from iac_ci.executor.buildspec import (
    BuildSpec,
    PhaseSpec,
    EnvSpec,
    VALID_PHASES,
    _is_legacy_lambda,
    _convert_legacy_lambda,
)


class TestPhaseSpec:
    """Tests for PhaseSpec dataclass."""

    def test_default_on_failure_is_abort(self):
        ps = PhaseSpec(name="build")
        assert ps.on_failure == "ABORT"

    def test_on_failure_continue(self):
        ps = PhaseSpec(name="post_build", on_failure="continue")
        assert ps.on_failure == "CONTINUE"

    def test_invalid_on_failure_raises(self):
        with pytest.raises(ValueError, match="on-failure"):
            PhaseSpec(name="build", on_failure="INVALID")

    def test_commands_default_empty(self):
        ps = PhaseSpec(name="build")
        assert ps.commands == []


class TestEnvSpec:
    """Tests for EnvSpec dataclass."""

    def test_defaults_are_empty(self):
        es = EnvSpec()
        assert es.variables == {}
        assert es.parameter_store == {}
        assert es.secrets_manager == {}
        assert es.s3 is None


class TestBuildSpecFromDict:
    """Tests for BuildSpec.from_dict with standard format."""

    def test_parse_minimal(self):
        raw = {"phases": {"build": {"commands": ["echo hi"]}}}
        spec = BuildSpec.from_dict(raw)
        assert spec.version == "1.0"
        assert "build" in spec.phases
        assert spec.phases["build"].commands == ["echo hi"]

    def test_parse_full(self, sample_buildspec_dict):
        spec = BuildSpec.from_dict(sample_buildspec_dict)
        assert spec.version == "1.0"
        assert spec.env.variables["MY_VAR"] == "hello"
        assert len(spec.phases) == 4
        assert spec.get_phase("pre_build").on_failure == "ABORT"
        assert spec.get_phase("post_build").on_failure == "CONTINUE"
        assert spec.get_phase("finalize").on_failure == "CONTINUE"

    def test_parse_env_variables(self):
        raw = {
            "env": {"variables": {"FOO": "bar", "NUM": 42}},
            "phases": {"build": {"commands": ["echo $FOO"]}},
        }
        spec = BuildSpec.from_dict(raw)
        assert spec.env.variables["FOO"] == "bar"
        assert spec.env.variables["NUM"] == "42"  # coerced to str

    def test_parse_parameter_store(self):
        raw = {
            "env": {"parameter-store": {"SSM_VAL": "/my/param"}},
            "phases": {"build": {"commands": ["echo ok"]}},
        }
        spec = BuildSpec.from_dict(raw)
        assert spec.env.parameter_store["SSM_VAL"] == "/my/param"

    def test_parse_secrets_manager(self):
        raw = {
            "env": {
                "secrets-manager": {
                    "DB_PASS": "arn:aws:secretsmanager:us-east-1:123:secret:db"
                }
            },
            "phases": {"build": {"commands": ["echo ok"]}},
        }
        spec = BuildSpec.from_dict(raw)
        assert "DB_PASS" in spec.env.secrets_manager

    def test_parse_s3(self):
        raw = {
            "env": {
                "s3": {
                    "bucket": "my-bucket",
                    "key": "src.zip",
                    "extract_to": "/tmp/ws",
                }
            },
            "phases": {"build": {"commands": ["echo ok"]}},
        }
        spec = BuildSpec.from_dict(raw)
        assert spec.env.s3["bucket"] == "my-bucket"

    def test_finalize_always_continue(self):
        raw = {
            "phases": {
                "finalize": {
                    "on-failure": "ABORT",
                    "commands": ["echo done"],
                }
            }
        }
        spec = BuildSpec.from_dict(raw)
        # finalize is forced to CONTINUE regardless of input
        assert spec.get_phase("finalize").on_failure == "CONTINUE"

    def test_phase_names_ordered(self, sample_buildspec_dict):
        spec = BuildSpec.from_dict(sample_buildspec_dict)
        names = spec.phase_names()
        assert names == ["pre_build", "build", "post_build", "finalize"]

    def test_get_phase_missing_returns_none(self, sample_buildspec_dict):
        spec = BuildSpec.from_dict(sample_buildspec_dict)
        assert spec.get_phase("nonexistent") is None

    def test_empty_phases(self):
        raw = {"phases": {}}
        spec = BuildSpec.from_dict(raw)
        assert spec.phases == {}
        assert spec.phase_names() == []

    def test_unknown_phases_ignored(self):
        raw = {
            "phases": {
                "build": {"commands": ["echo ok"]},
                "custom_phase": {"commands": ["echo nope"]},
            }
        }
        spec = BuildSpec.from_dict(raw)
        assert "build" in spec.phases
        assert "custom_phase" not in spec.phases

    def test_parse_yaml_string(self):
        yaml_str = """
version: "1.0"
phases:
  build:
    commands:
      - echo hello
"""
        spec = BuildSpec.from_dict(yaml_str)
        assert spec.get_phase("build").commands == ["echo hello"]

    def test_deep_copy_no_mutation(self, sample_buildspec_dict):
        import copy
        original = copy.deepcopy(sample_buildspec_dict)
        BuildSpec.from_dict(sample_buildspec_dict)
        assert sample_buildspec_dict == original


class TestLegacyLambdaConversion:
    """Tests for legacy Lambda format detection and conversion."""

    def test_detect_legacy_prebuild(self):
        raw = {"prebuild": {"cmds": ["echo a"]}, "build": {"cmds": ["echo b"]}}
        assert _is_legacy_lambda(raw) is True

    def test_detect_legacy_postbuild(self):
        raw = {"postbuild": {"cmds": ["echo a"]}}
        assert _is_legacy_lambda(raw) is True

    def test_detect_legacy_build_with_cmds(self):
        raw = {"build": {"cmds": ["echo b"]}}
        assert _is_legacy_lambda(raw) is True

    def test_standard_format_not_detected(self, sample_buildspec_dict):
        assert _is_legacy_lambda(sample_buildspec_dict) is False

    def test_convert_legacy(self, legacy_lambda_spec):
        converted = _convert_legacy_lambda(legacy_lambda_spec)
        assert "phases" in converted
        assert "pre_build" in converted["phases"]
        assert "build" in converted["phases"]
        assert "post_build" in converted["phases"]
        assert converted["phases"]["pre_build"]["commands"] == ["echo installing"]

    def test_parse_legacy_end_to_end(self, legacy_lambda_spec):
        spec = BuildSpec.from_dict(legacy_lambda_spec)
        assert spec.get_phase("pre_build").commands == ["echo installing"]
        assert spec.get_phase("build").commands == ["echo running"]
        assert spec.get_phase("post_build").commands == ["echo cleaning"]

    def test_legacy_with_env_vars(self):
        raw = {
            "env_vars": {"FOO": "bar"},
            "build": {"cmds": ["echo $FOO"]},
        }
        spec = BuildSpec.from_dict(raw)
        assert spec.env.variables.get("FOO") == "bar"
        assert spec.get_phase("build").commands == ["echo $FOO"]

    def test_legacy_empty_cmds_skipped(self):
        raw = {
            "prebuild": {"cmds": []},
            "build": {"cmds": ["echo ok"]},
        }
        spec = BuildSpec.from_dict(raw)
        assert spec.get_phase("pre_build") is None
        assert spec.get_phase("build") is not None
