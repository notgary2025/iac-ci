"""Unit tests for result dataclasses."""

from iac_ci.executor.result import ExecutionResult, PhaseResult


class TestPhaseResult:
    def test_defaults(self):
        pr = PhaseResult(phase="build", status=True)
        assert pr.exitcode == 0
        assert pr.failed_command is None
        assert pr.failed_message is None
        assert pr.duration == 0.0

    def test_to_dict_success(self):
        pr = PhaseResult(phase="build", status=True, exitcode=0, duration=1.5)
        d = pr.to_dict()
        assert d == {
            "phase": "build",
            "status": True,
            "exitcode": 0,
            "duration": 1.5,
        }
        assert "failed_command" not in d
        assert "failed_message" not in d

    def test_to_dict_failure(self):
        pr = PhaseResult(
            phase="pre_build",
            status=False,
            exitcode=1,
            failed_command="terraform init",
            failed_message="init failed",
            duration=2.0,
        )
        d = pr.to_dict()
        assert d["status"] is False
        assert d["failed_command"] == "terraform init"
        assert d["failed_message"] == "init failed"


class TestExecutionResult:
    def test_defaults(self):
        er = ExecutionResult()
        assert er.status is True
        assert er.exitcode == 0
        assert er.phase_results == []
        assert er.failed_message is None

    def test_to_dict_with_phases(self):
        pr1 = PhaseResult(phase="pre_build", status=True, duration=1.0)
        pr2 = PhaseResult(
            phase="build",
            status=False,
            exitcode=2,
            failed_command="make",
            duration=3.0,
        )
        er = ExecutionResult(
            status=False,
            exitcode=2,
            phase_results=[pr1, pr2],
            failed_message="build failed",
            duration=4.5,
        )
        d = er.to_dict()
        assert d["status"] is False
        assert d["exitcode"] == 2
        assert d["failed_message"] == "build failed"
        assert len(d["phase_results"]) == 2
        assert d["phase_results"][0]["phase"] == "pre_build"
        assert d["phase_results"][1]["phase"] == "build"

    def test_to_dict_success(self):
        er = ExecutionResult(status=True, exitcode=0, duration=2.0)
        d = er.to_dict()
        assert "failed_message" not in d
