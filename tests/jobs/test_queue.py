#!/usr/bin/env python

"""
Tests for JobQueueManager class functionality.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock

from src.jobs.queue import JobQueueManager, load_job
from src.database.queue import QueueDB
from src.database.events import EventsDB


class TestJobQueueManager:
    """Test cases for JobQueueManager class."""
    
    @pytest.fixture
    def queue_manager(self):
        """Create a JobQueueManager instance for testing."""
        with patch('boto3.client'):
            return JobQueueManager(
                aws_access_key_id="test_access_key",
                aws_secret_access_key="test_secret_key",
                aws_region="us-east-1"
            )
    
    @pytest.fixture
    def sample_job_data(self):
        """Sample job data for testing."""
        return {
            "aws_ssm_store": "/iac-ci/test/parameters",
            "aws_secrets_manager": "iac-ci/test/secrets",
            "aws_kms_key": "arn:aws:kms:us-east-1:123456789012:key/test-key-id",
            "executor_type": "lambda",
            "timeout": 3600
        }
    
    @pytest.fixture
    def sample_ready_job(self, sample_job_data):
        """Sample ready job record."""
        return {
            "_id": "test-run-id:1",
            "run_id": "test-run-id",
            "job_num": "1",
            "job_data": sample_job_data,
            "status": "queued",
            "pre_load_status": "completed",
            "temp_s3_location": "s3://test-bucket/test-key",
            "pre_load_error": None
        }
    
    @pytest.fixture
    def sample_pending_job(self, sample_job_data):
        """Sample pending job record."""
        return {
            "_id": "test-run-id:2",
            "run_id": "test-run-id",
            "job_num": "2",
            "job_data": sample_job_data,
            "status": "queued",
            "pre_load_status": "pending",
            "temp_s3_location": None,
            "pre_load_error": None
        }
    
    def test_init(self, queue_manager):
        """Test JobQueueManager initialization."""
        assert queue_manager.aws_access_key_id == "test_access_key"
        assert queue_manager.aws_secret_access_key == "test_secret_key"
        assert queue_manager.aws_region == "us-east-1"
        assert queue_manager.queue_db is not None
        assert queue_manager.events_db is not None
        assert queue_manager.pre_load_job is not None
    
    def test_generate_trace_id(self, queue_manager):
        """Test trace ID generation."""
        trace_id1 = queue_manager.generate_trace_id()
        trace_id2 = queue_manager.generate_trace_id()
        
        assert trace_id1 != trace_id2
        assert isinstance(trace_id1, str)
        assert len(trace_id1) == 36  # UUID length
    
    def test_log_event(self, queue_manager):
        """Test event logging."""
        with patch.object(queue_manager.events_db, 'log_event', return_value=True) as mock_log:
            result = queue_manager.log_event("test-run", "test-trace", "test-event", {"key": "value"})
            
            assert result is True
            mock_log.assert_called_once_with("test-run", "test-trace", "test-event", {"key": "value"})
    
    def test_check_active_jobs_for_timeout(self, queue_manager):
        """Test checking active jobs for timeout."""
        # Mock a running job that has timed out
        timed_out_job = {
            "run_id": "test-run",
            "job_num": "1",
            "job_data": {"executor_type": "codebuild", "timeout": 3600},
            "status": "running",
            "started_at": "2023-01-01T00:00:00Z"  # Old timestamp
        }
        
        with patch.object(queue_manager.queue_db, 'get_run_jobs', return_value=[timed_out_job]), \
             patch.object(queue_manager.queue_db, 'update_job_status') as mock_update, \
             patch.object(queue_manager, '_stop_codebuild_job') as mock_stop, \
             patch('datetime.datetime') as mock_datetime:
            
            # Mock current time to be after timeout
            mock_datetime.utcnow.return_value.isoformat.return_value = "2023-01-02T00:00:00Z"
            
            result = queue_manager.check_active_jobs_for_timeout("test-run")
            
            assert len(result) == 1
            assert "test-run:1" in result[0]
            mock_update.assert_called_once()
            mock_stop.assert_called_once_with("test-run", "1")
    
    def test_trigger_executor_lambda(self, queue_manager, sample_job_data):
        """Test triggering Lambda executor."""
        with patch.object(queue_manager, '_trigger_lambda_executor', return_value=True) as mock_trigger:
            result = queue_manager.trigger_executor("test-run", "1", sample_job_data, "s3://bucket/key")
            
            assert result is True
            mock_trigger.assert_called_once_with("test-run", "1", sample_job_data, "s3://bucket/key")
    
    def test_trigger_executor_codebuild(self, queue_manager, sample_job_data):
        """Test triggering CodeBuild executor."""
        sample_job_data["executor_type"] = "codebuild"
        
        with patch.object(queue_manager, '_trigger_codebuild_executor', return_value=True) as mock_trigger:
            result = queue_manager.trigger_executor("test-run", "1", sample_job_data, "s3://bucket/key")
            
            assert result is True
            mock_trigger.assert_called_once_with("test-run", "1", sample_job_data, "s3://bucket/key")
    
    def test_trigger_executor_unknown_type(self, queue_manager, sample_job_data):
        """Test triggering executor with unknown type."""
        sample_job_data["executor_type"] = "unknown"
        
        with pytest.raises(ValueError, match="Unknown executor type"):
            queue_manager.trigger_executor("test-run", "1", sample_job_data, "s3://bucket/key")
    
    def test_trigger_lambda_executor(self, queue_manager, sample_job_data):
        """Test Lambda executor triggering."""
        with patch.object(queue_manager.queue_db, 'update_job_status') as mock_update:
            result = queue_manager._trigger_lambda_executor("test-run", "1", sample_job_data, "s3://bucket/key")
            
            assert result is True
            mock_update.assert_called_once_with("test-run", "1", "running")
    
    def test_trigger_codebuild_executor(self, queue_manager, sample_job_data):
        """Test CodeBuild executor triggering."""
        with patch.object(queue_manager.queue_db, 'update_job_status') as mock_update:
            result = queue_manager._trigger_codebuild_executor("test-run", "1", sample_job_data, "s3://bucket/key")
            
            assert result is True
            mock_update.assert_called_once_with("test-run", "1", "running")
    
    def test_load_job_success(self, queue_manager, sample_ready_job, sample_pending_job):
        """Test successful load job execution."""
        with patch.object(queue_manager, 'check_active_jobs_for_timeout', return_value=[]), \
             patch.object(queue_manager.queue_db, 'get_pending_pre_load_jobs', return_value=[sample_pending_job]), \
             patch.object(queue_manager.queue_db, 'get_ready_jobs', return_value=[sample_ready_job]), \
             patch.object(queue_manager.pre_load_job, 'run'), \
             patch.object(queue_manager, 'trigger_executor', return_value=True), \
             patch.object(queue_manager, 'log_event') as mock_log:
            
            result = queue_manager.load_job("test-run-id", "src-trace")
            
            assert result["triggered_executors"] == 1
            assert result["failed_executors"] == 0
            assert result["pre_load_triggered"] == 1
            assert len(result["errors"]) == 0
            mock_log.assert_called()
    
    def test_load_job_with_failures(self, queue_manager, sample_ready_job, sample_pending_job):
        """Test load job execution with some failures."""
        with patch.object(queue_manager, 'check_active_jobs_for_timeout', return_value=[]), \
             patch.object(queue_manager.queue_db, 'get_pending_pre_load_jobs', return_value=[sample_pending_job]), \
             patch.object(queue_manager.queue_db, 'get_ready_jobs', return_value=[sample_ready_job]), \
             patch.object(queue_manager.pre_load_job, 'run', side_effect=Exception("Pre-load failed")), \
             patch.object(queue_manager, 'trigger_executor', return_value=False), \
             patch.object(queue_manager, 'log_event') as mock_log:
            
            result = queue_manager.load_job("test-run-id", "src-trace")
            
            assert result["triggered_executors"] == 0
            assert result["failed_executors"] == 1
            assert result["pre_load_triggered"] == 0
            assert len(result["errors"]) == 2
    
    def test_load_job_exception(self, queue_manager):
        """Test load job with exception."""
        with patch.object(queue_manager, 'check_active_jobs_for_timeout', side_effect=Exception("Database error")), \
             patch.object(queue_manager, 'log_event') as mock_log:
            
            with pytest.raises(ValueError, match="Load job processing failed"):
                queue_manager.load_job("test-run-id", "src-trace")
    
    def test_get_job_status_summary(self, queue_manager):
        """Test job status summary generation."""
        jobs = [
            {"pre_load_status": "pending", "status": "queued"},
            {"pre_load_status": "completed", "status": "queued"},
            {"pre_load_status": "completed", "status": "running"},
            {"pre_load_status": "failed", "status": "queued"},
            {"pre_load_status": "completed", "status": "completed"}
        ]
        
        with patch.object(queue_manager.queue_db, 'get_run_jobs', return_value=jobs):
            result = queue_manager.get_job_status_summary("test-run")
            
            assert result["total_jobs"] == 5
            assert result["pre_load_pending"] == 1
            assert result["pre_load_completed"] == 3
            assert result["pre_load_failed"] == 1
            assert result["job_queued"] == 3
            assert result["job_running"] == 1
            assert result["job_completed"] == 1
            assert result["ready_for_execution"] == 2  # completed pre-load + queued status
    
    def test_get_job_status_summary_error(self, queue_manager):
        """Test job status summary with error."""
        with patch.object(queue_manager.queue_db, 'get_run_jobs', side_effect=Exception("Database error")):
            with pytest.raises(ValueError, match="Failed to get job status summary"):
                queue_manager.get_job_status_summary("test-run")


class TestLoadJobFunction:
    """Test cases for the legacy load_job function."""
    
    def test_load_job_function(self):
        """Test the legacy load_job function wrapper."""
        with patch('src.jobs.queue.JobQueueManager') as mock_manager_class:
            mock_manager = Mock()
            mock_manager.load_job.return_value = {"triggered_executors": 1}
            mock_manager_class.return_value = mock_manager
            
            result = load_job("test-run", "src-trace", 
                            aws_access_key_id="test_key",
                            aws_secret_access_key="test_secret")
            
            assert result["triggered_executors"] == 1
            mock_manager_class.assert_called_once_with(
                aws_access_key_id="test_key",
                aws_secret_access_key="test_secret"
            )
            mock_manager.load_job.assert_called_once_with("test-run", "src-trace")
