#!/usr/bin/env python

"""
Tests for RunsDB implementation.
"""

import pytest
from unittest.mock import Mock, patch
from datetime import datetime

from src.database.runs import RunsDB


class TestRunsDB:
    """Test cases for RunsDB class."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.db = RunsDB()
        self.run_id = "test-run-123"
        self.inputs = {"param1": "value1", "param2": "value2"}
        self.metadata = {"environment": "test", "version": "1.0"}
    
    def test_init(self):
        """Test RunsDB initialization."""
        assert self.db.table_name == "iac-ci-runs"
    
    def test_generate_key(self):
        """Test key generation."""
        key = self.db._generate_key(self.run_id)
        expected = {"_id": f"{self.run_id}:inputs"}
        assert key == expected
    
    @patch('src.database.runs.datetime')
    def test_store_run_inputs_success(self, mock_datetime):
        """Test successful run inputs storage."""
        mock_now = Mock()
        mock_now.utcnow.return_value.isoformat.return_value = "2023-01-01T12:00:00Z"
        mock_datetime.datetime = mock_now
        
        self.db.put = Mock(return_value=True)
        
        result = self.db.store_run_inputs(self.run_id, self.inputs, self.metadata)
        
        assert result is True
        self.db.put.assert_called_once()
        
        # Check the call arguments
        call_args = self.db.put.call_args
        key = call_args[0][0]
        item = call_args[0][1]
        
        expected_key = {"_id": f"{self.run_id}:inputs"}
        assert key == expected_key
        
        assert item["run_id"] == self.run_id
        assert item["inputs"] == self.inputs
        assert item["metadata"] == self.metadata
        assert item["created_at"] == "2023-01-01T12:00:00Z"
        assert item["updated_at"] == "2023-01-01T12:00:00Z"
    
    def test_store_run_inputs_without_metadata(self):
        """Test storing run inputs without metadata."""
        self.db.put = Mock(return_value=True)
        
        result = self.db.store_run_inputs(self.run_id, self.inputs)
        
        assert result is True
        
        call_args = self.db.put.call_args
        item = call_args[0][1]
        assert "metadata" not in item
    
    def test_get_run_inputs_success(self):
        """Test successful run inputs retrieval."""
        expected_run = {
            "_id": f"{self.run_id}:inputs",
            "run_id": self.run_id,
            "inputs": self.inputs,
            "metadata": self.metadata,
            "created_at": "2023-01-01T12:00:00Z",
            "updated_at": "2023-01-01T12:00:00Z"
        }
        
        self.db.get = Mock(return_value=expected_run)
        
        result = self.db.get_run_inputs(self.run_id)
        
        assert result == expected_run
        
        expected_key = {"_id": f"{self.run_id}:inputs"}
        self.db.get.assert_called_once_with(expected_key)
    
    def test_get_run_inputs_not_found(self):
        """Test run inputs retrieval when run not found."""
        self.db.get = Mock(return_value=None)
        
        result = self.db.get_run_inputs(self.run_id)
        
        assert result is None
    
    @patch('src.database.runs.datetime')
    def test_update_run_inputs_success(self, mock_datetime):
        """Test successful run inputs update."""
        mock_now = Mock()
        mock_now.utcnow.return_value.isoformat.return_value = "2023-01-01T12:05:00Z"
        mock_datetime.datetime = mock_now
        
        self.db.update = Mock(return_value=True)
        
        new_inputs = {"param1": "new_value1", "param3": "value3"}
        new_metadata = {"environment": "production", "version": "2.0"}
        
        result = self.db.update_run_inputs(self.run_id, new_inputs, new_metadata)
        
        assert result is True
        self.db.update.assert_called_once()
        
        # Check the call arguments
        call_args = self.db.update.call_args
        key = call_args[0][0]
        updates = call_args[0][1]
        
        expected_key = {"_id": f"{self.run_id}:inputs"}
        assert key == expected_key
        
        assert updates["inputs"] == new_inputs
        assert updates["metadata"] == new_metadata
        assert updates["updated_at"] == "2023-01-01T12:05:00Z"
    
    def test_update_run_inputs_only_inputs(self):
        """Test updating only run inputs."""
        self.db.update = Mock(return_value=True)
        
        new_inputs = {"param1": "updated_value"}
        
        result = self.db.update_run_inputs(self.run_id, inputs=new_inputs)
        
        assert result is True
        
        call_args = self.db.update.call_args
        updates = call_args[0][1]
        
        assert updates["inputs"] == new_inputs
        assert "metadata" not in updates
        assert "updated_at" in updates
    
    def test_update_run_inputs_only_metadata(self):
        """Test updating only metadata."""
        self.db.update = Mock(return_value=True)
        
        new_metadata = {"environment": "staging"}
        
        result = self.db.update_run_inputs(self.run_id, metadata=new_metadata)
        
        assert result is True
        
        call_args = self.db.update.call_args
        updates = call_args[0][1]
        
        assert updates["metadata"] == new_metadata
        assert "inputs" not in updates
        assert "updated_at" in updates
    
    def test_update_run_inputs_empty_updates(self):
        """Test updating with empty updates."""
        self.db.update = Mock(return_value=True)
        
        result = self.db.update_run_inputs(self.run_id)
        
        assert result is True
        
        call_args = self.db.update.call_args
        updates = call_args[0][1]
        
        assert updates == {"updated_at": pytest.any(str)}
    
    @patch('src.database.runs.datetime')
    def test_update_run_status_success(self, mock_datetime):
        """Test successful run status update."""
        mock_now = Mock()
        mock_now.utcnow.return_value.isoformat.return_value = "2023-01-01T12:10:00Z"
        mock_datetime.datetime = mock_now
        
        self.db.update = Mock(return_value=True)
        
        status = "running"
        status_message = "Processing inputs"
        
        result = self.db.update_run_status(self.run_id, status, status_message)
        
        assert result is True
        self.db.update.assert_called_once()
        
        call_args = self.db.update.call_args
        key = call_args[0][0]
        updates = call_args[0][1]
        
        expected_key = {"_id": f"{self.run_id}:inputs"}
        assert key == expected_key
        
        assert updates["status"] == status
        assert updates["status_message"] == status_message
        assert updates["updated_at"] == "2023-01-01T12:10:00Z"
    
    def test_update_run_status_without_message(self):
        """Test updating run status without message."""
        self.db.update = Mock(return_value=True)
        
        status = "completed"
        
        result = self.db.update_run_status(self.run_id, status)
        
        assert result is True
        
        call_args = self.db.update.call_args
        updates = call_args[0][1]
        
        assert updates["status"] == status
        assert "status_message" not in updates
        assert "updated_at" in updates
    
    @patch('src.database.runs.datetime')
    def test_add_run_result_success(self, mock_datetime):
        """Test successful run result addition."""
        mock_now = Mock()
        mock_now.utcnow.return_value.isoformat.return_value = "2023-01-01T12:15:00Z"
        mock_datetime.datetime = mock_now
        
        self.db.update = Mock(return_value=True)
        
        result_data = {"output": "success", "metrics": {"duration": 120}}
        
        result = self.db.add_run_result(self.run_id, result_data)
        
        assert result is True
        self.db.update.assert_called_once()
        
        call_args = self.db.update.call_args
        key = call_args[0][0]
        updates = call_args[0][1]
        
        expected_key = {"_id": f"{self.run_id}:inputs"}
        assert key == expected_key
        
        assert updates["result"] == result_data
        assert updates["updated_at"] == "2023-01-01T12:15:00Z"
    
    def test_get_all_runs_success(self):
        """Test successful retrieval of all runs."""
        runs = [
            {"_id": "run1:inputs", "run_id": "run1", "status": "completed"},
            {"_id": "run2:inputs", "run_id": "run2", "status": "running"}
        ]
        
        self.db.scan = Mock(return_value=runs)
        
        result = self.db.get_all_runs()
        
        assert result == runs
        self.db.scan.assert_called_once()
    
    def test_get_runs_by_status_success(self):
        """Test successful retrieval of runs by status."""
        runs = [
            {"_id": "run1:inputs", "run_id": "run1", "status": "running"},
            {"_id": "run3:inputs", "run_id": "run3", "status": "running"}
        ]
        
        self.db.scan = Mock(return_value=runs)
        
        status = "running"
        result = self.db.get_runs_by_status(status)
        
        assert result == runs
        self.db.scan.assert_called_once()
    
    def test_delete_run_success(self):
        """Test successful run deletion."""
        self.db.delete = Mock(return_value=True)
        
        result = self.db.delete_run(self.run_id)
        
        assert result is True
        
        expected_key = {"_id": f"{self.run_id}:inputs"}
        self.db.delete.assert_called_once_with(expected_key)
    
    def test_run_exists_true(self):
        """Test run existence check when run exists."""
        run_data = {"_id": f"{self.run_id}:inputs", "run_id": self.run_id}
        self.db.get_run_inputs = Mock(return_value=run_data)
        
        result = self.db.run_exists(self.run_id)
        
        assert result is True
        self.db.get_run_inputs.assert_called_once_with(self.run_id)
    
    def test_run_exists_false(self):
        """Test run existence check when run doesn't exist."""
        self.db.get_run_inputs = Mock(return_value=None)
        
        result = self.db.run_exists(self.run_id)
        
        assert result is False
        self.db.get_run_inputs.assert_called_once_with(self.run_id)
    
    def test_get_all_runs_empty(self):
        """Test getting all runs when no runs exist."""
        self.db.scan = Mock(return_value=[])
        
        result = self.db.get_all_runs()
        
        assert result == []
        self.db.scan.assert_called_once()
    
    def test_get_runs_by_status_empty(self):
        """Test getting runs by status when no runs match."""
        self.db.scan = Mock(return_value=[])
        
        result = self.db.get_runs_by_status("nonexistent")
        
        assert result == []
        self.db.scan.assert_called_once()
    
    def test_store_run_inputs_put_failure(self):
        """Test storing run inputs when put operation fails."""
        self.db.put = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.store_run_inputs(self.run_id, self.inputs)
    
    def test_get_run_inputs_get_failure(self):
        """Test getting run inputs when get operation fails."""
        self.db.get = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.get_run_inputs(self.run_id)
    
    def test_update_run_inputs_update_failure(self):
        """Test updating run inputs when update operation fails."""
        self.db.update = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.update_run_inputs(self.run_id, self.inputs)
    
    def test_update_run_status_update_failure(self):
        """Test updating run status when update operation fails."""
        self.db.update = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.update_run_status(self.run_id, "running")
    
    def test_add_run_result_update_failure(self):
        """Test adding run result when update operation fails."""
        self.db.update = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.add_run_result(self.run_id, {"output": "test"})
    
    def test_delete_run_delete_failure(self):
        """Test deleting run when delete operation fails."""
        self.db.delete = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.delete_run(self.run_id)
    
    def test_get_all_runs_scan_failure(self):
        """Test getting all runs when scan operation fails."""
        self.db.scan = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.get_all_runs()
    
    def test_get_runs_by_status_scan_failure(self):
        """Test getting runs by status when scan operation fails."""
        self.db.scan = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.get_runs_by_status("running")
