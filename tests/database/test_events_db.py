#!/usr/bin/env python

"""
Tests for EventsDB implementation.
"""

import pytest
from unittest.mock import Mock, patch
from datetime import datetime

from src.database.events import EventsDB


class TestEventsDB:
    """Test cases for EventsDB class."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.db = EventsDB()
        self.run_id = "test-run-123"
        self.trace_id = "trace-456"
        self.event_type = "start"
        self.event_data = {"message": "Test event", "status": "success"}
    
    def test_init(self):
        """Test EventsDB initialization."""
        assert self.db.table_name == "iac-ci-events"
    
    def test_generate_key(self):
        """Test key generation."""
        key = self.db._generate_key(self.run_id, self.trace_id, self.event_type)
        expected = {"_id": f"{self.run_id}:{self.trace_id}-{self.event_type}"}
        assert key == expected
    
    @patch('src.database.events.datetime')
    def test_log_event_success(self, mock_datetime):
        """Test successful event logging."""
        mock_now = Mock()
        mock_now.utcnow.return_value.isoformat.return_value = "2023-01-01T12:00:00Z"
        mock_datetime.datetime = mock_now
        
        self.db.put = Mock(return_value=True)
        
        result = self.db.log_event(self.run_id, self.trace_id, self.event_type, self.event_data)
        
        assert result is True
        self.db.put.assert_called_once()
        
        # Check the call arguments
        call_args = self.db.put.call_args
        key = call_args[0][0]
        item = call_args[0][1]
        
        expected_key = {"_id": f"{self.run_id}:{self.trace_id}-{self.event_type}"}
        assert key == expected_key
        
        assert item["run_id"] == self.run_id
        assert item["trace_id"] == self.trace_id
        assert item["event_type"] == self.event_type
        assert item["timestamp"] == "2023-01-01T12:00:00Z"
        assert item["event_data"] == self.event_data
    
    def test_log_event_with_custom_timestamp(self):
        """Test event logging with custom timestamp."""
        custom_timestamp = "2023-01-01T15:30:00Z"
        self.db.put = Mock(return_value=True)
        
        result = self.db.log_event(
            self.run_id, 
            self.trace_id, 
            self.event_type, 
            self.event_data,
            timestamp=custom_timestamp
        )
        
        assert result is True
        
        call_args = self.db.put.call_args
        item = call_args[0][1]
        assert item["timestamp"] == custom_timestamp
    
    def test_get_event_success(self):
        """Test successful event retrieval."""
        expected_event = {
            "_id": f"{self.run_id}:{self.trace_id}-{self.event_type}",
            "run_id": self.run_id,
            "trace_id": self.trace_id,
            "event_type": self.event_type,
            "event_data": self.event_data
        }
        
        self.db.get = Mock(return_value=expected_event)
        
        result = self.db.get_event(self.run_id, self.trace_id, self.event_type)
        
        assert result == expected_event
        
        expected_key = {"_id": f"{self.run_id}:{self.trace_id}-{self.event_type}"}
        self.db.get.assert_called_once_with(expected_key)
    
    def test_get_event_not_found(self):
        """Test event retrieval when event not found."""
        self.db.get = Mock(return_value=None)
        
        result = self.db.get_event(self.run_id, self.trace_id, self.event_type)
        
        assert result is None
    
    def test_get_trace_events_success(self):
        """Test successful trace events retrieval."""
        events = [
            {
                "_id": f"{self.run_id}:{self.trace_id}-start",
                "run_id": self.run_id,
                "trace_id": self.trace_id,
                "event_type": "start",
                "timestamp": "2023-01-01T12:00:00Z",
                "event_data": {"message": "Started"}
            },
            {
                "_id": f"{self.run_id}:{self.trace_id}-end",
                "run_id": self.run_id,
                "trace_id": self.trace_id,
                "event_type": "end",
                "timestamp": "2023-01-01T12:05:00Z",
                "event_data": {"message": "Completed"}
            }
        ]
        
        self.db.scan = Mock(return_value=events)
        
        result = self.db.get_trace_events(self.run_id, self.trace_id)
        
        assert len(result) == 2
        assert result[0]["event_type"] == "start"  # Should be sorted by timestamp
        assert result[1]["event_type"] == "end"
        
        # Check that scan was called with filter
        self.db.scan.assert_called_once()
        call_args = self.db.scan.call_args
        filter_expr = call_args[0][0] if call_args[0] else call_args[1].get('filter_expression')
        assert filter_expr is not None
    
    def test_get_run_events_success(self):
        """Test successful run events retrieval."""
        events = [
            {
                "_id": f"{self.run_id}:trace1-start",
                "run_id": self.run_id,
                "trace_id": "trace1",
                "event_type": "start",
                "timestamp": "2023-01-01T12:00:00Z"
            },
            {
                "_id": f"{self.run_id}:trace2-start",
                "run_id": self.run_id,
                "trace_id": "trace2",
                "event_type": "start",
                "timestamp": "2023-01-01T12:02:00Z"
            }
        ]
        
        self.db.scan = Mock(return_value=events)
        
        result = self.db.get_run_events(self.run_id)
        
        assert len(result) == 2
        assert result[0]["trace_id"] == "trace1"
        assert result[1]["trace_id"] == "trace2"
        
        self.db.scan.assert_called_once()
    
    def test_get_events_by_type_success(self):
        """Test successful events by type retrieval."""
        events = [
            {
                "_id": f"{self.run_id}:trace1-{self.event_type}",
                "run_id": self.run_id,
                "trace_id": "trace1",
                "event_type": self.event_type,
                "timestamp": "2023-01-01T12:00:00Z"
            },
            {
                "_id": f"{self.run_id}:trace2-{self.event_type}",
                "run_id": self.run_id,
                "trace_id": "trace2",
                "event_type": self.event_type,
                "timestamp": "2023-01-01T12:02:00Z"
            }
        ]
        
        self.db.scan = Mock(return_value=events)
        
        result = self.db.get_events_by_type(self.run_id, self.event_type)
        
        assert len(result) == 2
        assert all(event["event_type"] == self.event_type for event in result)
        
        self.db.scan.assert_called_once()
    
    def test_delete_trace_events_success(self):
        """Test successful trace events deletion."""
        events = [
            {"_id": f"{self.run_id}:{self.trace_id}-start"},
            {"_id": f"{self.run_id}:{self.trace_id}-end"}
        ]
        
        self.db.get_trace_events = Mock(return_value=events)
        self.db.delete = Mock(return_value=True)
        
        result = self.db.delete_trace_events(self.run_id, self.trace_id)
        
        assert result is True
        assert self.db.delete.call_count == 2
        
        # Check that delete was called for each event
        expected_calls = [
            ({"_id": f"{self.run_id}:{self.trace_id}-start"},),
            ({"_id": f"{self.run_id}:{self.trace_id}-end"},)
        ]
        
        actual_calls = [call[0] for call in self.db.delete.call_args_list]
        assert actual_calls == expected_calls
    
    def test_delete_trace_events_partial_failure(self):
        """Test trace events deletion with partial failure."""
        events = [
            {"_id": f"{self.run_id}:{self.trace_id}-start"},
            {"_id": f"{self.run_id}:{self.trace_id}-end"}
        ]
        
        self.db.get_trace_events = Mock(return_value=events)
        self.db.delete = Mock(side_effect=[True, False])  # Second delete fails
        
        result = self.db.delete_trace_events(self.run_id, self.trace_id)
        
        assert result is False
        assert self.db.delete.call_count == 2
    
    def test_delete_run_events_success(self):
        """Test successful run events deletion."""
        events = [
            {"_id": f"{self.run_id}:trace1-start"},
            {"_id": f"{self.run_id}:trace1-end"},
            {"_id": f"{self.run_id}:trace2-start"}
        ]
        
        self.db.get_run_events = Mock(return_value=events)
        self.db.delete = Mock(return_value=True)
        
        result = self.db.delete_run_events(self.run_id)
        
        assert result is True
        assert self.db.delete.call_count == 3
    
    def test_delete_trace_events_no_events(self):
        """Test deleting trace events when no events exist."""
        self.db.get_trace_events = Mock(return_value=[])
        
        result = self.db.delete_trace_events(self.run_id, self.trace_id)
        
        assert result is True
        self.db.delete.assert_not_called()
    
    def test_delete_run_events_no_events(self):
        """Test deleting run events when no events exist."""
        self.db.get_run_events = Mock(return_value=[])
        
        result = self.db.delete_run_events(self.run_id)
        
        assert result is True
        self.db.delete.assert_not_called()
    
    def test_get_trace_events_empty_result(self):
        """Test getting trace events with empty result."""
        self.db.scan = Mock(return_value=[])
        
        result = self.db.get_trace_events(self.run_id, self.trace_id)
        
        assert result == []
        self.db.scan.assert_called_once()
    
    def test_get_run_events_empty_result(self):
        """Test getting run events with empty result."""
        self.db.scan = Mock(return_value=[])
        
        result = self.db.get_run_events(self.run_id)
        
        assert result == []
        self.db.scan.assert_called_once()
    
    def test_get_events_by_type_empty_result(self):
        """Test getting events by type with empty result."""
        self.db.scan = Mock(return_value=[])
        
        result = self.db.get_events_by_type(self.run_id, self.event_type)
        
        assert result == []
        self.db.scan.assert_called_once()
    
    def test_log_event_put_failure(self):
        """Test event logging when put operation fails."""
        self.db.put = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.log_event(self.run_id, self.trace_id, self.event_type, self.event_data)
    
    def test_get_event_get_failure(self):
        """Test event retrieval when get operation fails."""
        self.db.get = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.get_event(self.run_id, self.trace_id, self.event_type)
    
    def test_get_trace_events_scan_failure(self):
        """Test trace events retrieval when scan operation fails."""
        self.db.scan = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.get_trace_events(self.run_id, self.trace_id)
