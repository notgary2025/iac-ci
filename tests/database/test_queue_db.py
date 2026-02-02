#!/usr/bin/env python

"""
Tests for QueueDB implementation.
"""

import pytest
from unittest.mock import Mock, patch
from datetime import datetime

from src.database.queue import QueueDB


class TestQueueDB:
    """Test cases for QueueDB class."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.db = QueueDB()
        self.run_id = "test-run-123"
        self.job_num = "1"
        self.job_data = {"task": "deploy", "target": "production"}
        self.priority = 5
    
    def test_init(self):
        """Test QueueDB initialization."""
        assert self.db.table_name == "iac-ci-queue"
    
    def test_generate_key(self):
        """Test key generation."""
        key = self.db._generate_key(self.run_id, self.job_num)
        expected = {"_id": f"{self.run_id}:{self.job_num}"}
        assert key == expected
    
    @patch('src.database.queue.datetime')
    def test_enqueue_job_success(self, mock_datetime):
        """Test successful job enqueue."""
        mock_now = Mock()
        mock_now.utcnow.return_value.isoformat.return_value = "2023-01-01T12:00:00Z"
        mock_datetime.datetime = mock_now
        
        self.db.put = Mock(return_value=True)
        
        result = self.db.enqueue_job(self.run_id, self.job_num, self.job_data, self.priority)
        
        assert result is True
        self.db.put.assert_called_once()
        
        # Check the call arguments
        call_args = self.db.put.call_args
        key = call_args[0][0]
        item = call_args[0][1]
        
        expected_key = {"_id": f"{self.run_id}:{self.job_num}"}
        assert key == expected_key
        
        assert item["run_id"] == self.run_id
        assert item["job_num"] == self.job_num
        assert item["job_data"] == self.job_data
        assert item["status"] == "queued"
        assert item["priority"] == self.priority
        assert item["created_at"] == "2023-01-01T12:00:00Z"
        assert item["updated_at"] == "2023-01-01T12:00:00Z"
    
    def test_enqueue_job_default_priority(self):
        """Test job enqueue with default priority."""
        self.db.put = Mock(return_value=True)
        
        result = self.db.enqueue_job(self.run_id, self.job_num, self.job_data)
        
        assert result is True
        
        call_args = self.db.put.call_args
        item = call_args[0][1]
        assert item["priority"] == 0
    
    def test_get_job_success(self):
        """Test successful job retrieval."""
        expected_job = {
            "_id": f"{self.run_id}:{self.job_num}",
            "run_id": self.run_id,
            "job_num": self.job_num,
            "job_data": self.job_data,
            "status": "queued"
        }
        
        self.db.get = Mock(return_value=expected_job)
        
        result = self.db.get_job(self.run_id, self.job_num)
        
        assert result == expected_job
        
        expected_key = {"_id": f"{self.run_id}:{self.job_num}"}
        self.db.get.assert_called_once_with(expected_key)
    
    def test_get_job_not_found(self):
        """Test job retrieval when job not found."""
        self.db.get = Mock(return_value=None)
        
        result = self.db.get_job(self.run_id, self.job_num)
        
        assert result is None
    
    @patch('src.database.queue.datetime')
    def test_update_job_status_success(self, mock_datetime):
        """Test successful job status update."""
        mock_now = Mock()
        mock_now.utcnow.return_value.isoformat.return_value = "2023-01-01T12:05:00Z"
        mock_datetime.datetime = mock_now
        
        self.db.update = Mock(return_value=True)
        
        status = "running"
        status_message = "Processing deployment"
        
        result = self.db.update_job_status(self.run_id, self.job_num, status, status_message)
        
        assert result is True
        self.db.update.assert_called_once()
        
        # Check the call arguments
        call_args = self.db.update.call_args
        key = call_args[0][0]
        updates = call_args[0][1]
        
        expected_key = {"_id": f"{self.run_id}:{self.job_num}"}
        assert key == expected_key
        
        assert updates["status"] == status
        assert updates["status_message"] == status_message
        assert updates["updated_at"] == "2023-01-01T12:05:00Z"
        assert updates["started_at"] == "2023-01-01T12:05:00Z"
    
    @patch('src.database.queue.datetime')
    def test_update_job_status_completed(self, mock_datetime):
        """Test updating job status to completed."""
        mock_now = Mock()
        mock_now.utcnow.return_value.isoformat.return_value = "2023-01-01T12:10:00Z"
        mock_datetime.datetime = mock_now
        
        self.db.update = Mock(return_value=True)
        
        result = self.db.update_job_status(self.run_id, self.job_num, "completed")
        
        assert result is True
        
        call_args = self.db.update.call_args
        updates = call_args[0][1]
        
        assert updates["status"] == "completed"
        assert "status_message" not in updates
        assert updates["updated_at"] == "2023-01-01T12:10:00Z"
        assert updates["finished_at"] == "2023-01-01T12:10:00Z"
    
    @patch('src.database.queue.datetime')
    def test_update_job_status_failed(self, mock_datetime):
        """Test updating job status to failed."""
        mock_now = Mock()
        mock_now.utcnow.return_value.isoformat.return_value = "2023-01-01T12:10:00Z"
        mock_datetime.datetime = mock_now
        
        self.db.update = Mock(return_value=True)
        
        result = self.db.update_job_status(self.run_id, self.job_num, "failed")
        
        assert result is True
        
        call_args = self.db.update.call_args
        updates = call_args[0][1]
        
        assert updates["status"] == "failed"
        assert updates["finished_at"] == "2023-01-01T12:10:00Z"
    
    def test_get_run_jobs_success(self):
        """Test successful run jobs retrieval."""
        jobs = [
            {
                "_id": f"{self.run_id}:1",
                "run_id": self.run_id,
                "job_num": "1",
                "status": "completed",
                "created_at": "2023-01-01T12:00:00Z"
            },
            {
                "_id": f"{self.run_id}:2",
                "run_id": self.run_id,
                "job_num": "2",
                "status": "running",
                "created_at": "2023-01-01T12:02:00Z"
            },
            {
                "_id": f"{self.run_id}:10",
                "run_id": self.run_id,
                "job_num": "10",
                "status": "queued",
                "created_at": "2023-01-01T12:05:00Z"
            }
        ]
        
        self.db.scan = Mock(return_value=jobs)
        
        result = self.db.get_run_jobs(self.run_id)
        
        assert len(result) == 3
        # Should be sorted by job_num numerically
        assert result[0]["job_num"] == "1"
        assert result[1]["job_num"] == "2"
        assert result[2]["job_num"] == "10"
        
        self.db.scan.assert_called_once()
    
    def test_get_jobs_by_status_success(self):
        """Test successful jobs by status retrieval."""
        jobs = [
            {
                "_id": "run1:1",
                "run_id": "run1",
                "job_num": "1",
                "status": "queued",
                "priority": 5,
                "created_at": "2023-01-01T12:00:00Z"
            },
            {
                "_id": "run2:1",
                "run_id": "run2",
                "job_num": "1",
                "status": "queued",
                "priority": 10,
                "created_at": "2023-01-01T12:01:00Z"
            },
            {
                "_id": "run3:1",
                "run_id": "run3",
                "job_num": "1",
                "status": "queued",
                "priority": 3,
                "created_at": "2023-01-01T12:02:00Z"
            }
        ]
        
        self.db.scan = Mock(return_value=jobs)
        
        result = self.db.get_jobs_by_status("queued")
        
        assert len(result) == 3
        # Should be sorted by priority (descending) then created_at (ascending)
        assert result[0]["priority"] == 10
        assert result[1]["priority"] == 5
        assert result[2]["priority"] == 3
        
        self.db.scan.assert_called_once()
    
    def test_get_next_job_success(self):
        """Test successful next job retrieval."""
        queued_jobs = [
            {
                "_id": "run1:1",
                "run_id": "run1",
                "job_num": "1",
                "status": "queued",
                "priority": 10,
                "created_at": "2023-01-01T12:01:00Z"
            },
            {
                "_id": "run2:1",
                "run_id": "run2",
                "job_num": "1",
                "status": "queued",
                "priority": 5,
                "created_at": "2023-01-01T12:00:00Z"
            }
        ]
        
        self.db.get_jobs_by_status = Mock(return_value=queued_jobs)
        
        result = self.db.get_next_job()
        
        assert result == queued_jobs[0]  # Should return highest priority job
        self.db.get_jobs_by_status.assert_called_once_with("queued")
    
    def test_get_next_job_no_jobs(self):
        """Test next job retrieval when no jobs available."""
        self.db.get_jobs_by_status = Mock(return_value=[])
        
        result = self.db.get_next_job()
        
        assert result is None
        self.db.get_jobs_by_status.assert_called_once_with("queued")
    
    @patch('src.database.queue.datetime')
    def test_update_job_result_success(self, mock_datetime):
        """Test successful job result update."""
        mock_now = Mock()
        mock_now.utcnow.return_value.isoformat.return_value = "2023-01-01T12:15:00Z"
        mock_datetime.datetime = mock_now
        
        self.db.update = Mock(return_value=True)
        
        result_data = {"output": "success", "logs": ["Deployment completed"]}
        
        result = self.db.update_job_result(self.run_id, self.job_num, result_data)
        
        assert result is True
        self.db.update.assert_called_once()
        
        call_args = self.db.update.call_args
        key = call_args[0][0]
        updates = call_args[0][1]
        
        expected_key = {"_id": f"{self.run_id}:{self.job_num}"}
        assert key == expected_key
        
        assert updates["result"] == result_data
        assert updates["updated_at"] == "2023-01-01T12:15:00Z"
    
    def test_delete_job_success(self):
        """Test successful job deletion."""
        self.db.delete = Mock(return_value=True)
        
        result = self.db.delete_job(self.run_id, self.job_num)
        
        assert result is True
        
        expected_key = {"_id": f"{self.run_id}:{self.job_num}"}
        self.db.delete.assert_called_once_with(expected_key)
    
    def test_delete_run_jobs_success(self):
        """Test successful run jobs deletion."""
        jobs = [
            {"_id": f"{self.run_id}:1"},
            {"_id": f"{self.run_id}:2"},
            {"_id": f"{self.run_id}:3"}
        ]
        
        self.db.get_run_jobs = Mock(return_value=jobs)
        self.db.delete = Mock(return_value=True)
        
        result = self.db.delete_run_jobs(self.run_id)
        
        assert result is True
        assert self.db.delete.call_count == 3
        
        # Check that delete was called for each job
        expected_calls = [
            ({"_id": f"{self.run_id}:1"},),
            ({"_id": f"{self.run_id}:2"},),
            ({"_id": f"{self.run_id}:3"},)
        ]
        
        actual_calls = [call[0] for call in self.db.delete.call_args_list]
        assert actual_calls == expected_calls
    
    def test_delete_run_jobs_partial_failure(self):
        """Test run jobs deletion with partial failure."""
        jobs = [
            {"_id": f"{self.run_id}:1"},
            {"_id": f"{self.run_id}:2"}
        ]
        
        self.db.get_run_jobs = Mock(return_value=jobs)
        self.db.delete = Mock(side_effect=[True, False])  # Second delete fails
        
        result = self.db.delete_run_jobs(self.run_id)
        
        assert result is False
        assert self.db.delete.call_count == 2
    
    def test_get_queue_stats_success(self):
        """Test successful queue statistics retrieval."""
        jobs = [
            {"status": "queued"},
            {"status": "queued"},
            {"status": "running"},
            {"status": "completed"},
            {"status": "completed"},
            {"status": "completed"},
            {"status": "failed"}
        ]
        
        self.db.scan = Mock(return_value=jobs)
        
        result = self.db.get_queue_stats()
        
        expected_stats = {
            "queued": 2,
            "running": 1,
            "completed": 3,
            "failed": 1,
            "total": 7
        }
        
        assert result == expected_stats
        self.db.scan.assert_called_once()
    
    def test_job_exists_true(self):
        """Test job existence check when job exists."""
        job_data = {"_id": f"{self.run_id}:{self.job_num}", "run_id": self.run_id}
        self.db.get_job = Mock(return_value=job_data)
        
        result = self.db.job_exists(self.run_id, self.job_num)
        
        assert result is True
        self.db.get_job.assert_called_once_with(self.run_id, self.job_num)
    
    def test_job_exists_false(self):
        """Test job existence check when job doesn't exist."""
        self.db.get_job = Mock(return_value=None)
        
        result = self.db.job_exists(self.run_id, self.job_num)
        
        assert result is False
        self.db.get_job.assert_called_once_with(self.run_id, self.job_num)
    
    def test_get_run_jobs_empty(self):
        """Test getting run jobs when no jobs exist."""
        self.db.scan = Mock(return_value=[])
        
        result = self.db.get_run_jobs(self.run_id)
        
        assert result == []
        self.db.scan.assert_called_once()
    
    def test_get_jobs_by_status_empty(self):
        """Test getting jobs by status when no jobs match."""
        self.db.scan = Mock(return_value=[])
        
        result = self.db.get_jobs_by_status("nonexistent")
        
        assert result == []
        self.db.scan.assert_called_once()
    
    def test_get_queue_stats_empty(self):
        """Test getting queue statistics when no jobs exist."""
        self.db.scan = Mock(return_value=[])
        
        result = self.db.get_queue_stats()
        
        expected_stats = {
            "queued": 0,
            "running": 0,
            "completed": 0,
            "failed": 0,
            "total": 0
        }
        
        assert result == expected_stats
    
    def test_delete_run_jobs_no_jobs(self):
        """Test deleting run jobs when no jobs exist."""
        self.db.get_run_jobs = Mock(return_value=[])
        
        result = self.db.delete_run_jobs(self.run_id)
        
        assert result is True
        self.db.delete.assert_not_called()
    
    def test_enqueue_job_put_failure(self):
        """Test job enqueue when put operation fails."""
        self.db.put = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.enqueue_job(self.run_id, self.job_num, self.job_data)
    
    def test_get_job_get_failure(self):
        """Test job retrieval when get operation fails."""
        self.db.get = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.get_job(self.run_id, self.job_num)
    
    def test_update_job_status_update_failure(self):
        """Test job status update when update operation fails."""
        self.db.update = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.update_job_status(self.run_id, self.job_num, "running")
    
    def test_get_run_jobs_scan_failure(self):
        """Test run jobs retrieval when scan operation fails."""
        self.db.scan = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.get_run_jobs(self.run_id)
    
    def test_get_jobs_by_status_scan_failure(self):
        """Test jobs by status retrieval when scan operation fails."""
        self.db.scan = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.get_jobs_by_status("queued")
    
    def test_update_job_result_update_failure(self):
        """Test job result update when update operation fails."""
        self.db.update = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.update_job_result(self.run_id, self.job_num, {"output": "test"})
    
    def test_delete_job_delete_failure(self):
        """Test job deletion when delete operation fails."""
        self.db.delete = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.delete_job(self.run_id, self.job_num)
    
    def test_get_queue_stats_scan_failure(self):
        """Test queue statistics retrieval when scan operation fails."""
        self.db.scan = Mock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception, match="Database error"):
            self.db.get_queue_stats()
