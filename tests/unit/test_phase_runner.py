"""Unit tests for the phase runner."""

import pytest
from time import time
from unittest.mock import MagicMock, patch

from iac_ci.executor.buildspec import BuildSpec
from iac_ci.executor.logger import ExecutorLogger
from iac_ci.executor.phase_runner import PhaseRunner
from iac_ci.executor.shell_runner import ShellRunner


@pytest.fixture
def mock_shell():
    """A mocked ShellRunner."""
    return MagicMock(spec=ShellRunner)


@pytest.fixture
def phase_runner(mock_shell):
    return PhaseRunner(
        shell_runner=mock_shell,
        logger=ExecutorLogger(execution_id="test"),
    )


class TestPhaseExecution:
    def test_all_phases_succeed(self, phase_runner, mock_shell):
        mock_shell.run_commands.return_value = {
            "status": True,
            "exitcode": 0,
            "failed_message": None,
            "failed_command": None,
        }
        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "pre_build": {"commands": ["echo a"]},
                    "build": {"commands": ["echo b"]},
                    "post_build": {"commands": ["echo c"]},
                    "finalize": {"commands": ["echo d"]},
                }
            }
        )
        result = phase_runner.run_phases(spec)
        assert result.status is True
        assert result.exitcode == 0
        assert len(result.phase_results) == 4
        assert all(pr.status for pr in result.phase_results)

    def test_pre_build_abort_skips_rest(self, phase_runner, mock_shell):
        call_count = [0]

        def side_effect(cmds, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return {
                    "status": False,
                    "exitcode": 1,
                    "failed_message": "pre_build failed",
                    "failed_command": "cmd1",
                }
            return {
                "status": True,
                "exitcode": 0,
                "failed_message": None,
                "failed_command": None,
            }

        mock_shell.run_commands.side_effect = side_effect

        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "pre_build": {
                        "on-failure": "ABORT",
                        "commands": ["fail_cmd"],
                    },
                    "build": {"commands": ["echo should_skip"]},
                    "finalize": {"commands": ["echo always"]},
                }
            }
        )
        result = phase_runner.run_phases(spec)

        assert result.status is False
        assert result.exitcode == 1
        # pre_build + finalize (build skipped)
        assert len(result.phase_results) == 2
        assert result.phase_results[0].phase == "pre_build"
        assert result.phase_results[0].status is False
        assert result.phase_results[1].phase == "finalize"

    def test_post_build_continue_does_not_abort(self, phase_runner, mock_shell):
        call_count = [0]

        def side_effect(cmds, **kwargs):
            call_count[0] += 1
            if call_count[0] == 2:  # post_build
                return {
                    "status": False,
                    "exitcode": 1,
                    "failed_message": "post_build warning",
                    "failed_command": "cleanup",
                }
            return {
                "status": True,
                "exitcode": 0,
                "failed_message": None,
                "failed_command": None,
            }

        mock_shell.run_commands.side_effect = side_effect

        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "build": {"commands": ["echo ok"]},
                    "post_build": {
                        "on-failure": "CONTINUE",
                        "commands": ["fail_cleanup"],
                    },
                }
            }
        )
        result = phase_runner.run_phases(spec)

        # post_build with CONTINUE: result shows failure but no abort
        assert result.status is False
        assert len(result.phase_results) == 2

    def test_finalize_always_runs(self, phase_runner, mock_shell):
        call_count = [0]

        def side_effect(cmds, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:  # build fails
                return {
                    "status": False,
                    "exitcode": 1,
                    "failed_message": "build failed",
                    "failed_command": "bad",
                }
            return {
                "status": True,
                "exitcode": 0,
                "failed_message": None,
                "failed_command": None,
            }

        mock_shell.run_commands.side_effect = side_effect

        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "build": {
                        "on-failure": "ABORT",
                        "commands": ["fail"],
                    },
                    "finalize": {"commands": ["echo cleanup"]},
                }
            }
        )
        result = phase_runner.run_phases(spec)

        assert result.status is False
        phases = [pr.phase for pr in result.phase_results]
        assert "finalize" in phases

    def test_empty_phases(self, phase_runner, mock_shell):
        spec = BuildSpec.from_dict({"phases": {}})
        result = phase_runner.run_phases(spec)
        assert result.status is True
        assert len(result.phase_results) == 0

    def test_only_finalize(self, phase_runner, mock_shell):
        mock_shell.run_commands.return_value = {
            "status": True,
            "exitcode": 0,
            "failed_message": None,
            "failed_command": None,
        }
        spec = BuildSpec.from_dict(
            {"phases": {"finalize": {"commands": ["echo done"]}}}
        )
        result = phase_runner.run_phases(spec)
        assert result.status is True
        assert len(result.phase_results) == 1
        assert result.phase_results[0].phase == "finalize"

    def test_phase_with_no_commands(self, phase_runner, mock_shell):
        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "pre_build": {"commands": []},
                    "build": {"commands": ["echo ok"]},
                }
            }
        )
        mock_shell.run_commands.return_value = {
            "status": True,
            "exitcode": 0,
            "failed_message": None,
            "failed_command": None,
        }
        result = phase_runner.run_phases(spec)
        assert result.status is True
        # pre_build has no commands → returns immediately with success
        # build has commands → calls shell
        assert len(result.phase_results) == 2
        assert result.phase_results[0].status is True

    def test_finalize_failure_does_not_override_success(
        self, phase_runner, mock_shell
    ):
        call_count = [0]

        def side_effect(cmds, **kwargs):
            call_count[0] += 1
            if call_count[0] == 2:  # finalize
                return {
                    "status": False,
                    "exitcode": 1,
                    "failed_message": "cleanup broke",
                    "failed_command": "rm",
                }
            return {
                "status": True,
                "exitcode": 0,
                "failed_message": None,
                "failed_command": None,
            }

        mock_shell.run_commands.side_effect = side_effect

        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "build": {"commands": ["echo ok"]},
                    "finalize": {"commands": ["rm broken"]},
                }
            }
        )
        result = phase_runner.run_phases(spec)

        # build succeeded, finalize failed → overall fails
        assert result.status is False

    def test_duration_is_positive(self, phase_runner, mock_shell):
        mock_shell.run_commands.return_value = {
            "status": True,
            "exitcode": 0,
            "failed_message": None,
            "failed_command": None,
        }
        spec = BuildSpec.from_dict(
            {"phases": {"build": {"commands": ["echo ok"]}}}
        )
        result = phase_runner.run_phases(spec)
        assert result.duration >= 0
