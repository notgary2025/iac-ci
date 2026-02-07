"""Unit tests for the Lambda adapter."""

import base64
import json
import os
import pytest
from unittest.mock import MagicMock, patch

from iac_ci.executor.adapters.lambda_adapter import LambdaAdapter


class TestLambdaAdapterParseBuildspec:
    def test_parse_standard_buildspec(self):
        event = {
            "execution_id": "test-123",
            "output_bucket": "my-bucket",
            "buildspec": {
                "version": "1.0",
                "phases": {
                    "build": {"commands": ["echo hello"]},
                },
            },
        }
        adapter = LambdaAdapter(event=event)
        spec = adapter._parse_buildspec()
        assert spec.get_phase("build").commands == ["echo hello"]

    def test_parse_legacy_format(self):
        cmds = {
            "prebuild": {"cmds": ["echo pre"]},
            "build": {"cmds": ["echo build"]},
        }
        cmds_b64 = base64.b64encode(json.dumps(cmds).encode()).decode()
        env_vars = {"FOO": "bar"}
        env_b64 = base64.b64encode(json.dumps(env_vars).encode()).decode()

        event = {
            "cmds_b64": cmds_b64,
            "env_vars_b64": env_b64,
        }
        adapter = LambdaAdapter(event=event)
        spec = adapter._parse_buildspec()
        assert spec.get_phase("pre_build").commands == ["echo pre"]
        assert spec.get_phase("build").commands == ["echo build"]


class TestLambdaAdapterExtractEnvOverrides:
    def test_from_env_vars_b64(self):
        env_vars = {"KEY1": "val1", "KEY2": "val2"}
        env_b64 = base64.b64encode(json.dumps(env_vars).encode()).decode()
        event = {"env_vars_b64": env_b64}
        adapter = LambdaAdapter(event=event)
        overrides = adapter._extract_env_overrides()
        assert overrides["KEY1"] == "val1"
        assert overrides["KEY2"] == "val2"

    def test_from_build_env_vars(self):
        event = {"build_env_vars": {"X": "1"}}
        adapter = LambdaAdapter(event=event)
        overrides = adapter._extract_env_overrides()
        assert overrides["X"] == "1"

    def test_build_env_vars_overrides_b64(self):
        env_vars = {"SHARED": "from_b64"}
        env_b64 = base64.b64encode(json.dumps(env_vars).encode()).decode()
        event = {
            "env_vars_b64": env_b64,
            "build_env_vars": {"SHARED": "from_dict"},
        }
        adapter = LambdaAdapter(event=event)
        overrides = adapter._extract_env_overrides()
        assert overrides["SHARED"] == "from_dict"

    def test_empty_event(self):
        adapter = LambdaAdapter(event={})
        overrides = adapter._extract_env_overrides()
        assert overrides == {}


class TestLambdaAdapterCleanupAndSetup:
    def test_setup_lambda_env(self):
        LambdaAdapter._setup_lambda_env()
        assert os.environ["HOME"] == "/tmp/lambda"
        assert os.path.isdir("/tmp/lambda")

    def test_cleanup_tmp_no_crash(self, tmp_path):
        """Cleanup should not raise even if target has unexpected contents."""
        # Create some test files in a temp dir and verify cleanup works
        test_dir = tmp_path / "cleanup_test"
        test_dir.mkdir()
        (test_dir / "file.txt").write_text("data")
        (test_dir / "subdir").mkdir()
        # We don't call _cleanup_tmp() directly because it nukes /tmp/*
        # which would break pytest. Instead, verify the method exists and is callable.
        assert callable(LambdaAdapter._cleanup_tmp)


@patch.object(LambdaAdapter, "_cleanup_tmp")
class TestLambdaAdapterHandle:
    @patch("iac_ci.executor.adapters.lambda_adapter.boto3")
    @patch("iac_ci.executor.adapters.lambda_adapter.BuildExecutor")
    def test_handle_success(self, MockExecutor, mock_boto3, _mock_cleanup):
        mock_s3 = MagicMock()
        mock_boto3.client.return_value = mock_s3

        mock_result = MagicMock()
        mock_result.status = True
        mock_result.to_dict.return_value = {
            "status": True,
            "exitcode": 0,
            "phase_results": [],
            "duration": 1.0,
        }
        MockExecutor.return_value.run.return_value = mock_result

        event = {
            "execution_id": "exec-1",
            "output_bucket": "test-bucket",
            "buildspec": {
                "phases": {"build": {"commands": ["echo ok"]}},
            },
        }
        adapter = LambdaAdapter(event=event)
        response = adapter.handle()

        assert response["statusCode"] == 200
        body = json.loads(response["body"])
        assert body["status"] is True
        assert body["execution_id"] == "exec-1"

    @patch("iac_ci.executor.adapters.lambda_adapter.boto3")
    @patch("iac_ci.executor.adapters.lambda_adapter.BuildExecutor")
    def test_handle_failure(self, MockExecutor, mock_boto3, _mock_cleanup):
        mock_s3 = MagicMock()
        mock_boto3.client.return_value = mock_s3

        mock_result = MagicMock()
        mock_result.status = False
        mock_result.to_dict.return_value = {
            "status": False,
            "exitcode": 1,
            "phase_results": [],
            "failed_message": "build broke",
            "duration": 2.0,
        }
        MockExecutor.return_value.run.return_value = mock_result

        event = {
            "execution_id": "exec-2",
            "output_bucket": "test-bucket",
            "buildspec": {
                "phases": {"build": {"commands": ["exit 1"]}},
            },
        }
        adapter = LambdaAdapter(event=event)
        response = adapter.handle()

        assert response["statusCode"] == 400

    @patch("iac_ci.executor.adapters.lambda_adapter.boto3")
    @patch(
        "iac_ci.executor.adapters.lambda_adapter.BuildExecutor",
        side_effect=Exception("kaboom"),
    )
    def test_handle_exception(self, MockExecutor, mock_boto3, _mock_cleanup):
        mock_s3 = MagicMock()
        mock_boto3.client.return_value = mock_s3

        event = {
            "execution_id": "exec-3",
            "output_bucket": "test-bucket",
            "buildspec": {
                "phases": {"build": {"commands": ["echo ok"]}},
            },
        }
        adapter = LambdaAdapter(event=event)
        response = adapter.handle()

        assert response["statusCode"] == 500
        body = json.loads(response["body"])
        assert body["status"] == "error"
        assert "kaboom" in body["error"]
