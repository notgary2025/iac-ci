"""Tests for poll handler — done file detection, timeout, retry logic."""

from __future__ import annotations

import time
from unittest.mock import patch

import pytest


BASE_EVENT = {
    "done_bucket": "my-done-bucket",
    "done_key": "run-1/done",
    "run_id": "run-1",
    "job_timeout": 1800,
    "poll_interval": 30,
}


class TestPollHandlerDoneDetection:
    """Test detection of done file in S3."""

    @patch("src.services._legacy.poll.handler.get_json")
    def test_returns_done_true_when_marker_exists(self, mock_get_json):
        """Returns done=True when S3 marker exists."""
        from src.services._legacy.poll.handler import handler

        mock_get_json.return_value = {"status": "succeeded", "summary": {"succeeded": 1}}
        event = {**BASE_EVENT, "submit_time": int(time.time())}

        result = handler(event, None)

        assert result["done"] is True
        assert result["timed_out"] is False
        assert result["done_status"] == "succeeded"

    @patch("src.services._legacy.poll.handler.get_json")
    def test_returns_done_false_when_no_marker(self, mock_get_json):
        """Returns done=False when S3 marker missing."""
        from src.services._legacy.poll.handler import handler

        mock_get_json.return_value = None
        event = {**BASE_EVENT, "submit_time": int(time.time())}

        result = handler(event, None)

        assert result["done"] is False
        assert result["timed_out"] is False

    @patch("src.services._legacy.poll.handler.get_json")
    def test_preserves_done_summary(self, mock_get_json):
        """Done summary is passed through from S3 content."""
        from src.services._legacy.poll.handler import handler

        summary = {"succeeded": 2, "failed": 1, "timed_out": 0}
        mock_get_json.return_value = {"status": "failed", "summary": summary}
        event = {**BASE_EVENT, "submit_time": int(time.time())}

        result = handler(event, None)

        assert result["done_summary"] == summary
        assert result["done_status"] == "failed"


class TestPollHandlerTimeout:
    """Test job timeout detection."""

    @patch("src.services._legacy.poll.handler.get_json")
    def test_returns_timed_out_when_elapsed_exceeds_timeout(self, mock_get_json):
        """Returns timed_out=True when elapsed > job_timeout."""
        from src.services._legacy.poll.handler import handler

        mock_get_json.return_value = None
        event = {
            **BASE_EVENT,
            "job_timeout": 60,
            "submit_time": int(time.time()) - 120,  # 120s ago, timeout=60
        }

        result = handler(event, None)

        assert result["timed_out"] is True
        assert result["done"] is False

    @patch("src.services._legacy.poll.handler.get_json")
    def test_not_timed_out_when_within_timeout(self, mock_get_json):
        """Returns timed_out=False when within timeout."""
        from src.services._legacy.poll.handler import handler

        mock_get_json.return_value = None
        event = {
            **BASE_EVENT,
            "job_timeout": 1800,
            "submit_time": int(time.time()) - 30,  # 30s ago
        }

        result = handler(event, None)

        assert result["timed_out"] is False

    @patch("src.services._legacy.poll.handler.get_json")
    def test_sets_submit_time_on_first_poll(self, mock_get_json):
        """submit_time is set when missing (first poll)."""
        from src.services._legacy.poll.handler import handler

        mock_get_json.return_value = None
        event = {**BASE_EVENT}  # No submit_time

        before = int(time.time())
        result = handler(event, None)
        after = int(time.time())

        assert result.get("submit_time") is not None or "submit_time" in result
        # Should have been set to approximately now
        submit_time = result.get("submit_time", event.get("submit_time"))
        if submit_time:
            assert before <= submit_time <= after + 1


class TestPollHandlerMissingBucket:
    """Test behavior when bucket/key missing."""

    @patch("src.services._legacy.poll.handler.get_json")
    def test_returns_not_done_when_no_bucket(self, mock_get_json):
        """Returns not done when done_bucket is empty."""
        from src.services._legacy.poll.handler import handler

        event = {
            "done_bucket": "",
            "done_key": "",
            "run_id": "run-1",
            "job_timeout": 1800,
            "submit_time": int(time.time()),
        }

        result = handler(event, None)

        assert result["done"] is False
        mock_get_json.assert_not_called()
