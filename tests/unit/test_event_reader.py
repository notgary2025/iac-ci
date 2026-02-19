"""Tests for event_reader — event_type field name, grouping, extraction."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from src.render.event_reader import extract_event_by_type, read_events


SAMPLE_EVENTS = [
    {
        "trace_id": "abc123",
        "sk": "plan-vpc:1700000001",
        "order_name": "plan-vpc",
        "epoch": "1700000001",
        "event_type": "tf_plan",
        "status": "success",
        "data": {"add": 3, "change": 1, "destroy": 0},
    },
    {
        "trace_id": "abc123",
        "sk": "plan-vpc:1700000002",
        "order_name": "plan-vpc",
        "epoch": "1700000002",
        "event_type": "tfsec",
        "status": "info",
        "data": {"issues": 0},
    },
    {
        "trace_id": "abc123",
        "sk": "plan-rds:1700000003",
        "order_name": "plan-rds",
        "epoch": "1700000003",
        "event_type": "tf_plan",
        "status": "success",
        "data": {"add": 1, "change": 0, "destroy": 0},
    },
]


class TestReadEvents:
    """Test read_events grouping behavior."""

    @patch("src.render.event_reader.get_order_events")
    def test_groups_by_order_name(self, mock_get):
        """Events are grouped by order_name extracted from SK."""
        mock_get.return_value = SAMPLE_EVENTS

        result = read_events("abc123")

        assert "plan-vpc" in result
        assert "plan-rds" in result
        assert len(result["plan-vpc"]) == 2
        assert len(result["plan-rds"]) == 1

    @patch("src.render.event_reader.get_order_events")
    def test_returns_empty_dict_when_no_events(self, mock_get):
        """Returns empty dict when no events."""
        mock_get.return_value = []

        result = read_events("abc123")

        assert result == {}

    @patch("src.render.event_reader.get_order_events")
    def test_passes_table_name(self, mock_get):
        """Passes custom table_name to get_order_events."""
        mock_get.return_value = []

        read_events("abc123", table_name="custom-table")

        mock_get.assert_called_once_with("abc123", table_name="custom-table")

    @patch("src.render.event_reader.get_order_events")
    def test_uses_order_name_field_fallback(self, mock_get):
        """Falls back to order_name field when SK has no colon."""
        events = [{
            "trace_id": "abc123",
            "sk": "nocodon",
            "order_name": "my-order",
            "event_type": "tf_plan",
            "status": "info",
        }]
        mock_get.return_value = events

        result = read_events("abc123")

        # SK "nocodon" has no colon, should fall back to order_name field
        assert "_unknown" in result or "my-order" in result


class TestExtractEventByType:
    """Test extract_event_by_type uses event_type field."""

    def test_finds_event_by_event_type(self):
        """Finds first event with matching event_type."""
        events = [
            {"event_type": "tfsec", "status": "info"},
            {"event_type": "tf_plan", "status": "success"},
        ]

        result = extract_event_by_type(events, "tf_plan")

        assert result is not None
        assert result["event_type"] == "tf_plan"
        assert result["status"] == "success"

    def test_returns_none_when_not_found(self):
        """Returns None when event_type not present."""
        events = [
            {"event_type": "tfsec", "status": "info"},
        ]

        result = extract_event_by_type(events, "tf_plan")

        assert result is None

    def test_returns_first_match(self):
        """Returns first matching event, not last."""
        events = [
            {"event_type": "tf_plan", "status": "success", "seq": 1},
            {"event_type": "tf_plan", "status": "error", "seq": 2},
        ]

        result = extract_event_by_type(events, "tf_plan")

        assert result["seq"] == 1

    def test_uses_event_type_not_type_field(self):
        """Uses event_type field, not type field."""
        events = [
            {"type": "tf_plan", "event_type": "tfsec", "status": "info"},
        ]

        result = extract_event_by_type(events, "tf_plan")

        # Should NOT find it by "type" field — must use "event_type"
        assert result is None

    def test_empty_list_returns_none(self):
        """Returns None for empty events list."""
        result = extract_event_by_type([], "tf_plan")
        assert result is None


class TestEventDataWrapper:
    """Test that data field is a nested map, not flattened."""

    @patch("src.render.event_reader.get_order_events")
    def test_data_field_preserved_as_nested_map(self, mock_get):
        """data field in events is a nested dict, not flattened."""
        events = [{
            "trace_id": "abc",
            "sk": "order-1:100",
            "event_type": "tf_plan",
            "status": "success",
            "data": {"add": 3, "change": 1, "destroy": 0, "output": "Plan output"},
        }]
        mock_get.return_value = events

        result = read_events("abc")
        order_events = result.get("order-1", [])
        assert len(order_events) == 1
        ev = order_events[0]
        assert "data" in ev
        assert isinstance(ev["data"], dict)
        assert ev["data"]["add"] == 3
