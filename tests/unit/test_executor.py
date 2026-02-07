"""Unit tests for the BuildExecutor."""

import os
import pytest
from unittest.mock import MagicMock, patch

from iac_ci.executor.buildspec import BuildSpec
from iac_ci.executor.executor import BuildExecutor
from iac_ci.executor.result import ExecutionResult


class TestBuildExecutorInit:
    def test_default_working_dir(self):
        spec = BuildSpec.from_dict(
            {"phases": {"build": {"commands": ["echo ok"]}}}
        )
        executor = BuildExecutor(buildspec=spec)
        assert executor.working_dir == "/tmp"

    def test_custom_working_dir(self, tmp_workdir):
        spec = BuildSpec.from_dict(
            {"phases": {"build": {"commands": ["echo ok"]}}}
        )
        executor = BuildExecutor(buildspec=spec, working_dir=tmp_workdir)
        assert executor.working_dir == tmp_workdir

    def test_env_overrides_applied(self):
        spec = BuildSpec.from_dict(
            {"phases": {"build": {"commands": ["echo ok"]}}}
        )
        executor = BuildExecutor(
            buildspec=spec,
            env_overrides={"CUSTOM_VAR": "custom_value"},
        )
        assert executor.env["CUSTOM_VAR"] == "custom_value"

    def test_path_extended_with_bin_dir(self):
        spec = BuildSpec.from_dict(
            {"phases": {"build": {"commands": ["echo ok"]}}}
        )
        executor = BuildExecutor(
            buildspec=spec,
            env_overrides={"IAC_PLATFORM": "test-platform"},
        )
        assert "/tmp/test-platform/bin" in executor.env["PATH"]

    def test_tmpdir_defaults(self):
        spec = BuildSpec.from_dict(
            {"phases": {"build": {"commands": ["echo ok"]}}}
        )
        executor = BuildExecutor(buildspec=spec)
        assert executor.env.get("TMPDIR") == "/tmp"


class TestBuildExecutorRun:
    @patch("iac_ci.executor.executor.InputResolver")
    def test_successful_run(self, MockResolver):
        mock_resolver = MagicMock()
        MockResolver.return_value = mock_resolver

        spec = BuildSpec.from_dict(
            {"phases": {"build": {"commands": ["echo hello"]}}}
        )
        executor = BuildExecutor(
            buildspec=spec,
            build_timeout=30,
            execution_id="test-run",
        )
        executor.input_resolver = mock_resolver

        result = executor.run()

        assert isinstance(result, ExecutionResult)
        assert result.status is True
        assert result.exitcode == 0
        mock_resolver.resolve_all.assert_called_once()

    @patch("iac_ci.executor.executor.InputResolver")
    def test_failed_build(self, MockResolver):
        mock_resolver = MagicMock()
        MockResolver.return_value = mock_resolver

        spec = BuildSpec.from_dict(
            {"phases": {"build": {"commands": ["exit 1"]}}}
        )
        executor = BuildExecutor(
            buildspec=spec,
            build_timeout=30,
            execution_id="test-fail",
        )
        executor.input_resolver = mock_resolver

        result = executor.run()

        assert result.status is False
        assert result.exitcode == 1

    @patch("iac_ci.executor.executor.InputResolver")
    def test_input_resolution_failure(self, MockResolver):
        mock_resolver = MagicMock()
        mock_resolver.resolve_all.side_effect = Exception("SSM unavailable")
        MockResolver.return_value = mock_resolver

        spec = BuildSpec.from_dict(
            {"phases": {"build": {"commands": ["echo ok"]}}}
        )
        executor = BuildExecutor(
            buildspec=spec,
            build_timeout=30,
        )
        executor.input_resolver = mock_resolver

        result = executor.run()

        assert result.status is False
        assert "SSM unavailable" in result.failed_message

    @patch("iac_ci.executor.executor.InputResolver")
    def test_duration_tracked(self, MockResolver):
        mock_resolver = MagicMock()
        MockResolver.return_value = mock_resolver

        spec = BuildSpec.from_dict(
            {"phases": {"build": {"commands": ["echo ok"]}}}
        )
        executor = BuildExecutor(
            buildspec=spec,
            build_timeout=30,
        )
        executor.input_resolver = mock_resolver

        result = executor.run()
        assert result.duration >= 0

    @patch("iac_ci.executor.executor.InputResolver")
    def test_multiple_phases(self, MockResolver):
        mock_resolver = MagicMock()
        MockResolver.return_value = mock_resolver

        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "pre_build": {"commands": ["echo pre"]},
                    "build": {"commands": ["echo build"]},
                    "post_build": {"commands": ["echo post"]},
                    "finalize": {"commands": ["echo fin"]},
                }
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            build_timeout=30,
        )
        executor.input_resolver = mock_resolver

        result = executor.run()
        assert result.status is True
        assert len(result.phase_results) == 4
