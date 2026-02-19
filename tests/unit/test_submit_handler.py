"""Tests for submit handler — SigV4 signing, done_endpt parsing, error handling."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from src.common.serialization import b64_encode


BASE_EVENT = {
    "webhook_info": {"repo_name": "org/repo", "pr_number": 1},
    "settings": {
        "engine_api_url": "https://abc123.execute-api.us-east-1.amazonaws.com",
        "aws_default_region": "us-east-1",
    },
    "job_payload": {
        "git_repo": "org/repo",
        "pr_number": 1,
        "orders": [],
    },
}


def _make_mock_response(status_code: int, body: dict) -> MagicMock:
    mock = MagicMock()
    mock.status_code = status_code
    mock.json.return_value = body
    mock.text = json.dumps(body)
    return mock


class TestSubmitHandlerSigV4:
    """Test that HMAC is gone and SigV4 is used."""

    def test_no_hmac_imports(self):
        """Verify the handler does not use hashlib/hmac."""
        import src.submit.handler as mod
        import inspect
        src_text = inspect.getsource(mod)
        assert "hmac" not in src_text
        assert "hashlib" not in src_text

    def test_sigv4_auth_import(self):
        """Verify botocore SigV4Auth is imported."""
        import src.submit.handler as mod
        import inspect
        src_text = inspect.getsource(mod)
        assert "SigV4Auth" in src_text

    def test_uses_execute_api_service(self):
        """Verify the service name for SigV4 is execute-api."""
        import src.submit.handler as mod
        import inspect
        src_text = inspect.getsource(mod)
        assert "execute-api" in src_text

    @patch("src.submit.handler._sigv4_signed_request")
    def test_appends_init_path(self, mock_request):
        """Verify /init is appended to engine URL."""
        from src.submit.handler import handler

        mock_request.return_value = _make_mock_response(200, {
            "run_id": "run-1",
            "trace_id": "abc",
            "done_endpt": "s3://done-bucket/run-1/done",
        })

        handler(BASE_EVENT, None)

        call_args = mock_request.call_args
        url = call_args[0][0]
        assert url.endswith("/init")

    @patch("src.submit.handler._sigv4_signed_request")
    def test_url_strips_trailing_slash(self, mock_request):
        """Verify trailing slash is stripped before appending /init."""
        from src.submit.handler import handler

        event = {**BASE_EVENT, "settings": {
            "engine_api_url": "https://abc123.execute-api.us-east-1.amazonaws.com/",
            "aws_default_region": "us-east-1",
        }}

        mock_request.return_value = _make_mock_response(200, {
            "run_id": "run-1",
            "trace_id": "abc",
            "done_endpt": "s3://done-bucket/run-1/done",
        })

        handler(event, None)

        call_args = mock_request.call_args
        url = call_args[0][0]
        assert url.endswith("/init")
        assert "//" not in url.replace("https://", "")


class TestSubmitHandlerDoneEndpt:
    """Test done_endpt S3 URI parsing."""

    @patch("src.submit.handler._sigv4_signed_request")
    def test_parses_s3_uri(self, mock_request):
        """S3 URI is split into bucket and key."""
        from src.submit.handler import handler

        mock_request.return_value = _make_mock_response(200, {
            "run_id": "run-1",
            "trace_id": "abc123",
            "done_endpt": "s3://my-done-bucket/run-1/done",
        })

        result = handler(BASE_EVENT, None)

        assert result["done_bucket"] == "my-done-bucket"
        assert result["done_key"] == "run-1/done"
        assert result["run_id"] == "run-1"
        assert result["trace_id"] == "abc123"

    @patch("src.submit.handler._sigv4_signed_request")
    def test_empty_done_endpt(self, mock_request):
        """Missing done_endpt results in empty bucket and key."""
        from src.submit.handler import handler

        mock_request.return_value = _make_mock_response(200, {
            "run_id": "run-1",
            "trace_id": "abc",
        })

        result = handler(BASE_EVENT, None)

        assert result["done_bucket"] == ""
        assert result["done_key"] == ""

    @patch("src.submit.handler._sigv4_signed_request")
    def test_non_s3_done_endpt(self, mock_request):
        """Non-S3 done_endpt results in empty bucket and key."""
        from src.submit.handler import handler

        mock_request.return_value = _make_mock_response(200, {
            "run_id": "run-1",
            "trace_id": "abc",
            "done_endpt": "https://example.com/done",
        })

        result = handler(BASE_EVENT, None)

        assert result["done_bucket"] == ""
        assert result["done_key"] == ""


class TestSubmitHandlerErrorHandling:
    """Test error handling when engine returns non-200."""

    @patch("src.submit.handler._sigv4_signed_request")
    def test_error_returns_submit_error_key(self, mock_request):
        """Non-200 response adds submit_error to result."""
        from src.submit.handler import handler

        mock_request.return_value = _make_mock_response(500, {"error": "server error"})

        result = handler(BASE_EVENT, None)

        assert "submit_error" in result
        assert "500" in result["submit_error"]

    @patch("src.submit.handler._sigv4_signed_request")
    def test_error_passes_through_event_data(self, mock_request):
        """Error result still contains original event data."""
        from src.submit.handler import handler

        mock_request.return_value = _make_mock_response(400, {"error": "bad request"})

        result = handler(BASE_EVENT, None)

        assert "submit_error" in result
        # Original event data should be preserved via **event
        assert "webhook_info" in result

    @patch("src.submit.handler._sigv4_signed_request")
    def test_success_no_submit_error(self, mock_request):
        """Successful response has no submit_error key."""
        from src.submit.handler import handler

        mock_request.return_value = _make_mock_response(200, {
            "run_id": "run-1",
            "trace_id": "abc",
            "done_endpt": "s3://bucket/run-1/done",
        })

        result = handler(BASE_EVENT, None)

        assert "submit_error" not in result


class TestSubmitHandlerPayloadEncoding:
    """Test payload encoding in submit handler."""

    @patch("src.submit.handler._sigv4_signed_request")
    def test_sends_job_parameters_b64(self, mock_request):
        """Request body contains job_parameters_b64."""
        from src.submit.handler import handler

        mock_request.return_value = _make_mock_response(200, {
            "run_id": "run-1",
            "trace_id": "abc",
            "done_endpt": "s3://bucket/run-1/done",
        })

        handler(BASE_EVENT, None)

        call_args = mock_request.call_args
        body_str = call_args[0][1]
        body = json.loads(body_str)
        assert "job_parameters_b64" in body
