"""
Integration tests for the BuildExecutor.

These tests exercise the full stack — buildspec parsing, input resolution
(with mocked AWS), shell execution (real subprocess), and phase
orchestration — to verify end-to-end behavior.
"""

import base64
import json
import os
import pytest
import zipfile
from io import BytesIO
from unittest.mock import MagicMock, patch

from iac_ci.executor.buildspec import BuildSpec
from iac_ci.executor.executor import BuildExecutor
from iac_ci.executor.result import ExecutionResult


class TestFullBuildLifecycle:
    """End-to-end tests that run real shell commands."""

    def test_simple_echo_build(self, tmp_workdir):
        spec = BuildSpec.from_dict(
            {
                "env": {"variables": {"GREETING": "world"}},
                "phases": {
                    "build": {
                        "commands": ["echo hello $GREETING"],
                    },
                },
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
            execution_id="integ-1",
        )
        result = executor.run()

        assert result.status is True
        assert result.exitcode == 0
        assert len(result.phase_results) == 1
        assert result.phase_results[0].phase == "build"

    def test_four_phase_build(self, tmp_workdir):
        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "pre_build": {"commands": ["echo step1"]},
                    "build": {"commands": ["echo step2"]},
                    "post_build": {"commands": ["echo step3"]},
                    "finalize": {"commands": ["echo step4"]},
                },
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()

        assert result.status is True
        assert len(result.phase_results) == 4
        phases = [pr.phase for pr in result.phase_results]
        assert phases == ["pre_build", "build", "post_build", "finalize"]

    def test_build_failure_with_finalize(self, tmp_workdir):
        """When build fails, finalize still runs."""
        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "pre_build": {"commands": ["echo ok"]},
                    "build": {
                        "on-failure": "ABORT",
                        "commands": ["exit 42"],
                    },
                    "post_build": {"commands": ["echo should_skip"]},
                    "finalize": {"commands": ["echo cleanup_ran"]},
                },
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()

        assert result.status is False
        assert result.exitcode == 42

        phases = [pr.phase for pr in result.phase_results]
        assert "pre_build" in phases
        assert "build" in phases
        assert "finalize" in phases
        # post_build should be skipped due to ABORT
        assert "post_build" not in phases

    def test_env_vars_propagate_to_commands(self, tmp_workdir):
        spec = BuildSpec.from_dict(
            {
                "env": {
                    "variables": {
                        "MY_TEST_VAR": "integration_test_value",
                    },
                },
                "phases": {
                    "build": {
                        "commands": [
                            "test \"$MY_TEST_VAR\" = \"integration_test_value\"",
                        ],
                    },
                },
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()
        assert result.status is True

    def test_env_overrides_available(self, tmp_workdir):
        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "build": {
                        "commands": [
                            "test \"$OVERRIDE_VAR\" = \"override_value\"",
                        ],
                    },
                },
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            env_overrides={"OVERRIDE_VAR": "override_value"},
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()
        assert result.status is True

    def test_file_operations_in_tmp(self, tmp_workdir):
        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "pre_build": {
                        "commands": [
                            f"echo content > {tmp_workdir}/test_file.txt",
                        ],
                    },
                    "build": {
                        "commands": [
                            f"test -f {tmp_workdir}/test_file.txt",
                            f"cat {tmp_workdir}/test_file.txt",
                        ],
                    },
                    "finalize": {
                        "commands": [
                            f"rm -f {tmp_workdir}/test_file.txt",
                        ],
                    },
                },
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()
        assert result.status is True

    def test_named_commands(self, tmp_workdir):
        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "build": {
                        "commands": [
                            {"Install deps": "echo installing"},
                            {"Run tests": "echo testing"},
                            {"Package": "echo packaging"},
                        ],
                    },
                },
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()
        assert result.status is True

    def test_named_command_failure_message(self, tmp_workdir):
        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "build": {
                        "commands": [
                            {"Deploy": "exit 1"},
                        ],
                    },
                },
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()
        assert result.status is False
        assert "Deploy" in result.failed_message

    def test_post_build_continue_after_failure(self, tmp_workdir):
        """post_build with CONTINUE should not prevent finalize."""
        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "build": {"commands": ["echo ok"]},
                    "post_build": {
                        "on-failure": "CONTINUE",
                        "commands": ["exit 1"],
                    },
                    "finalize": {"commands": ["echo done"]},
                },
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()

        assert result.status is False
        phases = [pr.phase for pr in result.phase_results]
        assert "finalize" in phases


class TestLegacyFormatIntegration:
    """Test that legacy Lambda command format works end-to-end."""

    def test_legacy_prebuild_build(self, tmp_workdir):
        legacy = {
            "prebuild": {"cmds": ["echo installing"]},
            "build": {"cmds": ["echo running"]},
        }
        spec = BuildSpec.from_dict(legacy)
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()

        assert result.status is True
        phases = [pr.phase for pr in result.phase_results]
        assert "pre_build" in phases
        assert "build" in phases

    def test_legacy_with_env_vars(self, tmp_workdir):
        legacy = {
            "env_vars": {"LEGACY_VAR": "legacy_value"},
            "build": {
                "cmds": [
                    "test \"$LEGACY_VAR\" = \"legacy_value\"",
                ],
            },
        }
        spec = BuildSpec.from_dict(legacy)
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()
        assert result.status is True


class TestResultStructure:
    """Verify the result dict shape matches the plan."""

    def test_result_dict_shape(self, tmp_workdir):
        spec = BuildSpec.from_dict(
            {
                "phases": {
                    "build": {"commands": ["echo ok"]},
                    "finalize": {"commands": ["echo done"]},
                },
            }
        )
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
        )
        result = executor.run()
        d = result.to_dict()

        # Top-level keys
        assert "status" in d
        assert "exitcode" in d
        assert "duration" in d
        assert "phase_results" in d

        # Phase result shape
        for pr in d["phase_results"]:
            assert "phase" in pr
            assert "status" in pr
            assert "exitcode" in pr
            assert "duration" in pr


class TestWithMockedAWSInputs:
    """Integration tests that mock AWS services but run real shell commands."""

    def test_ssm_parameter_resolved_and_used(self, tmp_workdir):
        """Verify SSM params are fetched and available in build commands."""
        raw = {
            "env": {
                "variables": {"TMPDIR": "/tmp"},
                "parameter-store": {
                    "DB_HOST": "/myapp/db-host",
                },
            },
            "phases": {
                "build": {
                    "commands": [
                        "test \"$DB_HOST\" = \"prod-db.example.com\"",
                    ],
                },
            },
        }

        mock_session = MagicMock()
        mock_ssm = MagicMock()
        mock_ssm.get_parameter.return_value = {
            "Parameter": {"Value": "prod-db.example.com"}
        }
        mock_session.client.return_value = mock_ssm

        spec = BuildSpec.from_dict(raw)
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
            boto_session=mock_session,
        )

        result = executor.run()
        assert result.status is True
        mock_ssm.get_parameter.assert_called_once_with(
            Name="/myapp/db-host", WithDecryption=True
        )

    def test_s3_source_downloaded_and_used(self, tmp_workdir):
        """Verify S3 zip is downloaded, extracted, and files are usable."""
        extract_dir = os.path.join(tmp_workdir, "src")

        zip_buf = BytesIO()
        with zipfile.ZipFile(zip_buf, "w") as zf:
            zf.writestr("hello.txt", "world")
        zip_buf.seek(0)

        mock_session = MagicMock()
        mock_s3 = MagicMock()
        mock_s3.download_fileobj.side_effect = (
            lambda bucket, key, buf: buf.write(zip_buf.read())
        )
        mock_session.client.return_value = mock_s3

        raw = {
            "env": {
                "s3": {
                    "bucket": "test-bucket",
                    "key": "src.zip",
                    "extract_to": extract_dir,
                },
            },
            "phases": {
                "build": {
                    "commands": [
                        f"cat {extract_dir}/hello.txt",
                        f"test \"$(cat {extract_dir}/hello.txt)\" = \"world\"",
                    ],
                },
            },
        }

        spec = BuildSpec.from_dict(raw)
        executor = BuildExecutor(
            buildspec=spec,
            working_dir=tmp_workdir,
            build_timeout=30,
            boto_session=mock_session,
        )

        result = executor.run()
        assert result.status is True


class TestCLIEntryPoint:
    """Test the __main__.py CLI interface."""

    def test_cli_with_spec_b64(self, tmp_workdir):
        import subprocess
        import sys

        raw = {
            "phases": {
                "build": {"commands": ["echo cli_test_ok"]},
            },
        }
        b64 = base64.b64encode(json.dumps(raw).encode()).decode()

        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "iac_ci.executor",
                "--spec-b64",
                b64,
                "--working-dir",
                tmp_workdir,
                "--timeout",
                "10",
            ],
            capture_output=True,
            text=True,
            cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            env={
                **os.environ,
                "PYTHONPATH": os.path.join(
                    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                    "src",
                ),
            },
        )

        assert result.returncode == 0
        # The JSON block starts after the last log line (lines starting with date)
        stdout = result.stdout.strip()
        # Find the JSON block: everything from first '{' at start of line
        json_start = None
        for i, line in enumerate(stdout.split("\n")):
            if line.strip().startswith("{"):
                json_start = i
                break
        assert json_start is not None, f"No JSON found in: {stdout}"
        json_text = "\n".join(stdout.split("\n")[json_start:])
        output = json.loads(json_text)
        assert output["status"] is True

    def test_cli_with_spec_file(self, tmp_workdir, tmp_path):
        import subprocess
        import sys
        import yaml

        raw = {
            "version": "1.0",
            "phases": {
                "build": {"commands": ["echo file_test_ok"]},
            },
        }
        spec_file = tmp_path / "buildspec.yaml"
        spec_file.write_text(yaml.dump(raw))

        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "iac_ci.executor",
                "--spec-file",
                str(spec_file),
                "--working-dir",
                tmp_workdir,
                "--timeout",
                "10",
            ],
            capture_output=True,
            text=True,
            cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            env={
                **os.environ,
                "PYTHONPATH": os.path.join(
                    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                    "src",
                ),
            },
        )

        assert result.returncode == 0

    def test_cli_failure_returns_nonzero(self, tmp_workdir):
        import subprocess
        import sys

        raw = {
            "phases": {
                "build": {"commands": ["exit 1"]},
            },
        }
        b64 = base64.b64encode(json.dumps(raw).encode()).decode()

        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "iac_ci.executor",
                "--spec-b64",
                b64,
                "--working-dir",
                tmp_workdir,
                "--timeout",
                "10",
            ],
            capture_output=True,
            text=True,
            cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            env={
                **os.environ,
                "PYTHONPATH": os.path.join(
                    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                    "src",
                ),
            },
        )

        assert result.returncode == 1
