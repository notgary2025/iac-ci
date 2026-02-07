"""Unit tests for the shell runner."""

import os
import pytest
from unittest.mock import patch

from iac_ci.executor.shell_runner import ShellRunner
from iac_ci.executor.logger import ExecutorLogger


@pytest.fixture
def runner(tmp_path):
    """A ShellRunner using a temp working dir.

    Uses ``tmp_path`` directly so /tmp cleanup by other tests
    does not break the working directory.
    """
    workdir = str(tmp_path / "work")
    os.makedirs(workdir, exist_ok=True)
    return ShellRunner(
        env=os.environ.copy(),
        working_dir=workdir,
        logger=ExecutorLogger(execution_id="test"),
    )


class TestRunCommand:
    def test_echo_success(self, runner):
        exitcode, output = runner.run_command("echo hello")
        assert exitcode == 0
        assert "hello" in output

    def test_exit_code_nonzero(self, runner):
        exitcode, output = runner.run_command("exit 42")
        assert exitcode == 42

    def test_env_override(self, runner):
        exitcode, output = runner.run_command(
            "echo $TEST_RUNNER_VAR",
            env={"TEST_RUNNER_VAR": "custom_value"},
        )
        assert exitcode == 0
        assert "custom_value" in output

    def test_working_dir(self, runner):
        exitcode, output = runner.run_command("pwd")
        assert exitcode == 0
        assert "work" in output  # our fixture creates a "work" subdir

    def test_cwd_override(self, runner, tmp_path):
        subdir = tmp_path / "sub"
        subdir.mkdir()
        exitcode, output = runner.run_command("pwd", cwd=str(subdir))
        assert exitcode == 0
        assert str(subdir) in output

    def test_timeout_kills_process(self, runner):
        exitcode, output = runner.run_command("sleep 30", timeout=1)
        assert exitcode == 1
        assert "TIMEOUT" in output

    def test_command_with_pipe(self, runner):
        exitcode, output = runner.run_command("echo abc | tr a-z A-Z")
        assert exitcode == 0
        assert "ABC" in output

    def test_multiline_output(self, runner):
        exitcode, output = runner.run_command("echo line1 && echo line2")
        assert exitcode == 0
        assert "line1" in output
        assert "line2" in output

    def test_stderr_captured(self, runner):
        exitcode, output = runner.run_command("echo err >&2")
        assert exitcode == 0
        # stderr is redirected to stdout in our implementation
        assert "err" in output


class TestRunCommands:
    def test_all_succeed(self, runner):
        result = runner.run_commands(["echo a", "echo b", "echo c"])
        assert result["status"] is True
        assert result["exitcode"] == 0
        assert result["failed_message"] is None

    def test_stop_on_failure(self, runner):
        result = runner.run_commands(["echo ok", "exit 1", "echo never"])
        assert result["status"] is False
        assert result["exitcode"] == 1
        assert "exit 1" in result["failed_command"]

    def test_named_command_dict(self, runner):
        cmds = [
            {"Install deps": "echo installing"},
            {"Run build": "echo building"},
        ]
        result = runner.run_commands(cmds)
        assert result["status"] is True

    def test_named_command_failure_message(self, runner):
        cmds = [{"Deploy": "exit 1"}]
        result = runner.run_commands(cmds)
        assert result["status"] is False
        assert "Deploy" in result["failed_message"]

    def test_empty_command_list(self, runner):
        result = runner.run_commands([])
        assert result["status"] is True
        assert result["exitcode"] == 0

    def test_build_expire_at_expired(self, runner):
        result = runner.run_commands(
            ["echo should_not_run"],
            build_expire_at=1,  # already expired (epoch=1)
        )
        assert result["status"] is False
        assert "expired" in result["failed_message"].lower()
