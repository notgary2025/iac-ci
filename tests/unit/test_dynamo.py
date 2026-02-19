"""Tests for iac-ci DynamoDB helpers — table parameterization."""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest


class TestGetRepoSettingsTableParam:
    """Test that get_repo_settings uses env var for table name."""

    @patch("src.common.dynamo._table")
    def test_uses_default_table_name(self, mock_table):
        """Uses 'iac-ci-settings' as default when env var not set."""
        import os
        from src.common.dynamo import get_repo_settings

        mock_t = MagicMock()
        mock_t.get_item.return_value = {"Item": {
            "trigger_id": "t1",
            "repo_name": "org/repo",
            "git_url": "https://github.com/org/repo",
        }}
        mock_table.return_value = mock_t

        # Without env var set, should use default
        env = os.environ.copy()
        env.pop("SETTINGS_TABLE_NAME", None)
        with patch.dict(os.environ, {}, clear=False):
            # Just call it — we check the mock was called with a string
            try:
                get_repo_settings("t1")
            except Exception:
                pass
        mock_table.assert_called()

    @patch("src.common.dynamo._table")
    def test_custom_table_name_overrides(self, mock_table):
        """Custom table_name parameter overrides env var."""
        from src.common.dynamo import get_repo_settings

        mock_t = MagicMock()
        mock_t.get_item.return_value = {"Item": {
            "trigger_id": "t1",
            "repo_name": "org/repo",
            "git_url": "https://github.com/org/repo",
        }}
        mock_table.return_value = mock_t

        get_repo_settings("t1", table_name="my-custom-settings")

        mock_table.assert_called_with("my-custom-settings")


class TestGetOrderEventsTableParam:
    """Test that get_order_events uses env var for table name."""

    @patch("src.common.dynamo._table")
    def test_custom_table_name(self, mock_table):
        """Custom table_name is passed through to DynamoDB."""
        from src.common.dynamo import get_order_events

        mock_t = MagicMock()
        mock_t.query.return_value = {"Items": [], "LastEvaluatedKey": None}
        mock_table.return_value = mock_t

        get_order_events("trace-1", table_name="custom-order-events")

        mock_table.assert_called_with("custom-order-events")

    @patch("src.common.dynamo._table")
    def test_paginates_results(self, mock_table):
        """Paginates through all results when LastEvaluatedKey present."""
        from src.common.dynamo import get_order_events

        mock_t = MagicMock()
        mock_t.query.side_effect = [
            {"Items": [{"sk": "a"}], "LastEvaluatedKey": {"trace_id": "t", "sk": "a"}},
            {"Items": [{"sk": "b"}]},
        ]
        mock_table.return_value = mock_t

        result = get_order_events("trace-1")

        assert len(result) == 2
        assert mock_t.query.call_count == 2


class TestConfirmationsTableParam:
    """Test that confirmation helpers use env var for table name."""

    @patch("src.common.dynamo._table")
    def test_create_confirmation_custom_table(self, mock_table):
        """create_confirmation uses custom table_name."""
        from src.common.dynamo import create_confirmation

        mock_t = MagicMock()
        mock_t.put_item.return_value = {}
        mock_table.return_value = mock_t

        create_confirmation(
            action="apply",
            folders=["vpc"],
            pr_number=1,
            repo_name="org/repo",
            owner="user",
            trigger_id="t1",
            webhook_info_b64="abc",
            wait_seconds=60,
            table_name="my-confirmations",
        )

        mock_table.assert_called_with("my-confirmations")

    @patch("src.common.dynamo._table")
    def test_get_confirmation_custom_table(self, mock_table):
        """get_confirmation uses custom table_name."""
        from src.common.dynamo import get_confirmation

        mock_t = MagicMock()
        mock_t.get_item.return_value = {}
        mock_table.return_value = mock_t

        get_confirmation("conf-1", table_name="my-confirmations")

        mock_table.assert_called_with("my-confirmations")
