"""Tests for submit handler — direct Lambda invocation, done_endpt parsing, error handling."""

from __future__ import annotations

import io
import json
from unittest.mock import MagicMock, patch

import pytest

from src.common.serialization import b64_encode


BASE_EVENT = {
    "webhook_info": {"repo_name": "org/repo", "pr_number": 1},
    "settings": {
        "engine_init_lambda_name": "aws-exe-sys-init-job",
    },
    "job_payload": {
        "git_repo": "org/repo",
        "pr_number": 1,
        "orders": [],
    },
}


def _make_lambda_response(body: dict, function_error: str | None = None) -> dict:
    """Build a mock boto3 Lambda invoke response."""
    resp = {
        "StatusCode": 200,
        "Payload": io.BytesIO(json.dumps(body).encode()),
    }
    if function_error:
        resp["FunctionError"] = function_error
    return resp


def _patch_lambda_invoke(return_value):
    """Patch boto3.client('lambda').invoke to return a fixed response."""
    mock_client = MagicMock()
    mock_client.invoke.return_value = return_value
    return patch("src.submit.handler.boto3.client", return_value=mock_client)


class TestSubmitHandlerLambdaInvoke:
    """Test that handler uses direct Lambda invocation."""

    def test_no_sigv4_imports(self):
        """Verify the handler does not use SigV4 or requests."""
        import src.submit.handler as mod
        import inspect
        src_text = inspect.getsource(mod)
        assert "SigV4Auth" not in src_text
        assert "import requests" not in src_text
        assert "execute-api" not in src_text

    def test_uses_lambda_invoke(self):
        """Verify the handler uses boto3 lambda invoke."""
        import src.submit.handler as mod
        import inspect
        src_text = inspect.getsource(mod)
        assert "client.invoke" in src_text
        assert "lambda" in src_text.lower()

    def test_invokes_correct_function_name(self):
        """Verify the Lambda function name comes from env var."""
        import importlib
        import src.submit.handler as mod

        with patch.dict("os.environ", {"ENGINE_INIT_LAMBDA_NAME": "aws-exe-sys-init-job"}):
            importlib.reload(mod)

        resp = _make_lambda_response({
            "status": "ok",
            "run_id": "run-1",
            "trace_id": "abc",
            "done_endpt": "s3://done-bucket/run-1/done",
        })

        with _patch_lambda_invoke(resp) as mock_boto:
            mod.handler(BASE_EVENT, None)

            mock_client = mock_boto.return_value
            call_kwargs = mock_client.invoke.call_args[1]
            assert call_kwargs["FunctionName"] == "aws-exe-sys-init-job"
            assert call_kwargs["InvocationType"] == "RequestResponse"


class TestSubmitHandlerDoneEndpt:
    """Test done_endpt S3 URI parsing."""

    def test_parses_s3_uri(self):
        """S3 URI is split into bucket and key."""
        from src.submit.handler import handler

        resp = _make_lambda_response({
            "status": "ok",
            "run_id": "run-1",
            "trace_id": "abc123",
            "done_endpt": "s3://my-done-bucket/run-1/done",
        })

        with _patch_lambda_invoke(resp):
            result = handler(BASE_EVENT, None)

        assert result["done_bucket"] == "my-done-bucket"
        assert result["done_key"] == "run-1/done"
        assert result["run_id"] == "run-1"
        assert result["trace_id"] == "abc123"

    def test_empty_done_endpt(self):
        """Missing done_endpt results in empty bucket and key."""
        from src.submit.handler import handler

        resp = _make_lambda_response({
            "status": "ok",
            "run_id": "run-1",
            "trace_id": "abc",
        })

        with _patch_lambda_invoke(resp):
            result = handler(BASE_EVENT, None)

        assert result["done_bucket"] == ""
        assert result["done_key"] == ""

    def test_non_s3_done_endpt(self):
        """Non-S3 done_endpt results in empty bucket and key."""
        from src.submit.handler import handler

        resp = _make_lambda_response({
            "status": "ok",
            "run_id": "run-1",
            "trace_id": "abc",
            "done_endpt": "https://example.com/done",
        })

        with _patch_lambda_invoke(resp):
            result = handler(BASE_EVENT, None)

        assert result["done_bucket"] == ""
        assert result["done_key"] == ""


class TestSubmitHandlerErrorHandling:
    """Test error handling for Lambda invocation failures."""

    def test_function_error_returns_submit_error(self):
        """FunctionError in response adds submit_error to result."""
        from src.submit.handler import handler

        resp = _make_lambda_response(
            {"errorMessage": "Runtime.HandlerNotFound", "errorType": "Runtime.HandlerNotFound"},
            function_error="Unhandled",
        )

        with _patch_lambda_invoke(resp):
            result = handler(BASE_EVENT, None)

        assert "submit_error" in result
        assert "HandlerNotFound" in result["submit_error"]

    def test_non_ok_status_returns_submit_error(self):
        """Non-ok status in engine response adds submit_error."""
        from src.submit.handler import handler

        resp = _make_lambda_response({
            "status": "error",
            "error": "validation failed",
        })

        with _patch_lambda_invoke(resp):
            result = handler(BASE_EVENT, None)

        assert "submit_error" in result
        assert "validation failed" in result["submit_error"]

    def test_error_passes_through_event_data(self):
        """Error result still contains original event data."""
        from src.submit.handler import handler

        resp = _make_lambda_response({
            "status": "error",
            "error": "bad request",
        })

        with _patch_lambda_invoke(resp):
            result = handler(BASE_EVENT, None)

        assert "submit_error" in result
        assert "webhook_info" in result

    def test_success_no_submit_error(self):
        """Successful response has no submit_error key."""
        from src.submit.handler import handler

        resp = _make_lambda_response({
            "status": "ok",
            "run_id": "run-1",
            "trace_id": "abc",
            "done_endpt": "s3://bucket/run-1/done",
        })

        with _patch_lambda_invoke(resp):
            result = handler(BASE_EVENT, None)

        assert "submit_error" not in result


class TestSubmitHandlerPayloadEncoding:
    """Test payload encoding in submit handler."""

    def test_sends_job_parameters_b64(self):
        """Invoke payload contains job_parameters_b64."""
        from src.submit.handler import handler

        resp = _make_lambda_response({
            "status": "ok",
            "run_id": "run-1",
            "trace_id": "abc",
            "done_endpt": "s3://bucket/run-1/done",
        })

        with _patch_lambda_invoke(resp) as mock_boto:
            handler(BASE_EVENT, None)

            mock_client = mock_boto.return_value
            call_kwargs = mock_client.invoke.call_args[1]
            payload = json.loads(call_kwargs["Payload"])
            assert "job_parameters_b64" in payload
