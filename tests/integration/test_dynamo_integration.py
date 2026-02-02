#!/usr/bin/env python

"""
Integration tests for DynamoDB database implementations.
These tests use real DynamoDB (local or AWS) and require proper credentials.
"""

import os
import pytest
from datetime import datetime
from botocore.exceptions import ClientError

from src.database import DynamoDBBase, EventsDB, RunsDB, QueueDB


class TestDynamoDBIntegration:
    """Integration tests for DynamoDB implementations."""
    
    @classmethod
    def setup_class(cls):
        """Set up test class with DynamoDB connection."""
        # Use environment variables for AWS credentials
        cls.aws_access_key_id = os.getenv("AWS_ACCESS_KEY_ID")
        cls.aws_secret_access_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        cls.aws_region = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        
        if not cls.aws_access_key_id or not cls.aws_secret_access_key:
            pytest.skip("AWS credentials not found in environment variables")
        
        # Test table names (use test-specific names)
        cls.test_prefix = "test-iac-ci"
        cls.events_table = f"{cls.test_prefix}-events"
        cls.runs_table = f"{cls.test_prefix}-runs"
        cls.queue_table = f"{cls.test_prefix}-queue"
        
        # Initialize database instances with test table names
        cls.events_db = EventsDB(
            aws_access_key_id=cls.aws_access_key_id,
            aws_secret_access_key=cls.aws_secret_access_key,
            aws_region=cls.aws_region
        )
        cls.events_db.set_table_name(cls.events_table)
        
        cls.runs_db = RunsDB(
            aws_access_key_id=cls.aws_access_key_id,
            aws_secret_access_key=cls.aws_secret_access_key,
            aws_region=cls.aws_region
        )
        cls.runs_db.set_table_name(cls.runs_table)
        
        cls.queue_db = QueueDB(
            aws_access_key_id=cls.aws_access_key_id,
            aws_secret_access_key=cls.aws_secret_access_key,
            aws_region=cls.aws_region
        )
        cls.queue_db.set_table_name(cls.queue_table)
    
    def setup_method(self):
        """Clean up test data before each test."""
        self._cleanup_test_data()
    
    def teardown_method(self):
        """Clean up test data after each test."""
        self._cleanup_test_data()
    
    def _cleanup_test_data(self):
        """Clean up all test data from tables."""
        # Clean up events - errors propagate naturally as specified
        events = self.events_db.scan()
        for event in events:
            self.events_db.delete({"_id": event["_id"]})
        
        # Clean up runs
        runs = self.runs_db.scan()
        for run in runs:
            self.runs_db.delete({"_id": run["_id"]})
        
        # Clean up queue
        jobs = self.queue_db.scan()
        for job in jobs:
            self.queue_db.delete({"_id": job["_id"]})
    
    @classmethod
    def teardown_class(cls):
        """Clean up after all tests - tables remain for inspection."""
        print(f"Test tables {cls.events_table}, {cls.runs_table}, {cls.queue_table} remain for inspection")
        print(f"To delete them manually:")
        print(f"aws dynamodb delete-table --table-name {cls.events_table} --region us-east-1")
        print(f"aws dynamodb delete-table --table-name {cls.runs_table} --region us-east-1") 
        print(f"aws dynamodb delete-table --table-name {cls.queue_table} --region us-east-1")
    
    def test_events_db_lifecycle(self):
        """Test complete events database lifecycle."""
        run_id = "test-run-events"
        trace_id = "test-trace-123"
        event_type = "start"
        event_data = {"message": "Test event started", "component": "test"}
        
        # Log event
        result = self.events_db.log_event(run_id, trace_id, event_type, event_data)
        assert result is True
        
        # Get event
        retrieved_event = self.events_db.get_event(run_id, trace_id, event_type)
        assert retrieved_event is not None
        assert retrieved_event["run_id"] == run_id
        assert retrieved_event["trace_id"] == trace_id
        assert retrieved_event["event_type"] == event_type
        assert retrieved_event["event_data"] == event_data
        assert "timestamp" in retrieved_event
        
        # Log another event for the same trace
        end_event_data = {"message": "Test event completed", "component": "test"}
        self.events_db.log_event(run_id, trace_id, "end", end_event_data)
        
        # Get trace events
        trace_events = self.events_db.get_trace_events(run_id, trace_id)
        assert len(trace_events) == 2
        assert trace_events[0]["event_type"] == "start"
        assert trace_events[1]["event_type"] == "end"
        
        # Get run events
        run_events = self.events_db.get_run_events(run_id)
        assert len(run_events) == 2
        
        # Get events by type
        start_events = self.events_db.get_events_by_type(run_id, "start")
        assert len(start_events) == 1
        assert start_events[0]["event_type"] == "start"
        
        # Delete trace events
        result = self.events_db.delete_trace_events(run_id, trace_id)
        assert result is True
        
        # Verify deletion
        remaining_events = self.events_db.get_trace_events(run_id, trace_id)
        assert len(remaining_events) == 0
    
    def test_runs_db_lifecycle(self):
        """Test complete runs database lifecycle."""
        run_id = "test-run-runs"
        inputs = {"param1": "value1", "param2": "value2"}
        metadata = {"environment": "test", "version": "1.0"}
        
        # Store run inputs
        result = self.runs_db.store_run_inputs(run_id, inputs, metadata)
        assert result is True
        
        # Get run inputs
        retrieved_run = self.runs_db.get_run_inputs(run_id)
        assert retrieved_run is not None
        assert retrieved_run["run_id"] == run_id
        assert retrieved_run["inputs"] == inputs
        assert retrieved_run["metadata"] == metadata
        assert "created_at" in retrieved_run
        assert "updated_at" in retrieved_run
        
        # Update run status
        result = self.runs_db.update_run_status(run_id, "running", "Processing inputs")
        assert result is True
        
        # Verify status update
        updated_run = self.runs_db.get_run_inputs(run_id)
        assert updated_run["status"] == "running"
        assert updated_run["status_message"] == "Processing inputs"
        
        # Add run result
        result_data = {"output": "success", "metrics": {"duration": 120}}
        result = self.runs_db.add_run_result(run_id, result_data)
        assert result is True
        
        # Verify result addition
        final_run = self.runs_db.get_run_inputs(run_id)
        assert final_run["result"] == result_data
        
        # Check run exists
        assert self.runs_db.run_exists(run_id) is True
        
        # Update run inputs
        new_inputs = {"param1": "updated_value", "param3": "value3"}
        result = self.runs_db.update_run_inputs(run_id, inputs=new_inputs)
        assert result is True
        
        # Verify inputs update
        updated_run = self.runs_db.get_run_inputs(run_id)
        assert updated_run["inputs"] == new_inputs
        
        # Get all runs
        all_runs = self.runs_db.get_all_runs()
        assert len(all_runs) >= 1
        assert any(run["run_id"] == run_id for run in all_runs)
        
        # Get runs by status
        running_runs = self.runs_db.get_runs_by_status("running")
        assert len(running_runs) >= 1
        assert any(run["run_id"] == run_id for run in running_runs)
        
        # Delete run
        result = self.runs_db.delete_run(run_id)
        assert result is True
        
        # Verify deletion
        assert self.runs_db.run_exists(run_id) is False
    
    def test_queue_db_lifecycle(self):
        """Test complete queue database lifecycle."""
        run_id = "test-run-queue"
        job_num = "1"
        job_data = {"task": "deploy", "target": "production"}
        priority = 5
        
        # Enqueue job
        result = self.queue_db.enqueue_job(run_id, job_num, job_data, priority)
        assert result is True
        
        # Get job
        retrieved_job = self.queue_db.get_job(run_id, job_num)
        assert retrieved_job is not None
        assert retrieved_job["run_id"] == run_id
        assert retrieved_job["job_num"] == job_num
        assert retrieved_job["job_data"] == job_data
        assert retrieved_job["status"] == "queued"
        assert retrieved_job["priority"] == priority
        assert "created_at" in retrieved_job
        assert "updated_at" in retrieved_job
        
        # Check job exists
        assert self.queue_db.job_exists(run_id, job_num) is True
        
        # Update job status
        result = self.queue_db.update_job_status(run_id, job_num, "running", "Starting deployment")
        assert result is True
        
        # Verify status update
        updated_job = self.queue_db.get_job(run_id, job_num)
        assert updated_job["status"] == "running"
        assert updated_job["status_message"] == "Starting deployment"
        assert "started_at" in updated_job
        
        # Add job result
        result_data = {"output": "Deployment successful", "logs": ["Step 1 completed", "Step 2 completed"]}
        result = self.queue_db.update_job_result(run_id, job_num, result_data)
        assert result is True
        
        # Verify result addition
        job_with_result = self.queue_db.get_job(run_id, job_num)
        assert job_with_result["result"] == result_data
        
        # Complete job
        result = self.queue_db.update_job_status(run_id, job_num, "completed")
        assert result is True
        
        # Verify completion
        completed_job = self.queue_db.get_job(run_id, job_num)
        assert completed_job["status"] == "completed"
        assert "finished_at" in completed_job
        
        # Add more jobs for testing
        self.queue_db.enqueue_job(run_id, "2", {"task": "test"}, priority=10)
        self.queue_db.enqueue_job(run_id, "3", {"task": "cleanup"}, priority=1)
        
        # Get run jobs
        run_jobs = self.queue_db.get_run_jobs(run_id)
        assert len(run_jobs) == 3
        # Should be sorted by job_num
        assert run_jobs[0]["job_num"] == "1"
        assert run_jobs[1]["job_num"] == "2"
        assert run_jobs[2]["job_num"] == "3"
        
        # Get jobs by status
        queued_jobs = self.queue_db.get_jobs_by_status("queued")
        assert len(queued_jobs) == 2
        # Should be sorted by priority (descending)
        assert queued_jobs[0]["priority"] == 10
        assert queued_jobs[1]["priority"] == 1
        
        # Get next job
        next_job = self.queue_db.get_next_job()
        assert next_job is not None
        assert next_job["priority"] == 10  # Highest priority queued job
        
        # Get queue stats
        stats = self.queue_db.get_queue_stats()
        assert stats["total"] == 3
        assert stats["queued"] == 2
        assert stats["running"] == 0
        assert stats["completed"] == 1
        assert stats["failed"] == 0
        
        # Delete run jobs
        result = self.queue_db.delete_run_jobs(run_id)
        assert result is True
        
        # Verify deletion
        remaining_jobs = self.queue_db.get_run_jobs(run_id)
        assert len(remaining_jobs) == 0
    
    def test_cross_table_operations(self):
        """Test operations that span multiple tables."""
        run_id = "test-run-cross-table"
        
        # Create run
        inputs = {"param1": "value1"}
        self.runs_db.store_run_inputs(run_id, inputs)
        
        # Update run status
        self.runs_db.update_run_status(run_id, "running")
        
        # Log events
        self.events_db.log_event(run_id, "trace1", "start", {"message": "Run started"})
        self.events_db.log_event(run_id, "trace1", "progress", {"message": "Processing"})
        
        # Queue jobs
        self.queue_db.enqueue_job(run_id, "1", {"task": "deploy"}, priority=5)
        self.queue_db.enqueue_job(run_id, "2", {"task": "test"}, priority=3)
        
        # Verify data consistency
        run_data = self.runs_db.get_run_inputs(run_id)
        assert run_data["status"] == "running"
        
        events = self.events_db.get_run_events(run_id)
        assert len(events) == 2
        
        jobs = self.queue_db.get_run_jobs(run_id)
        assert len(jobs) == 2
        
        # Complete workflow
        self.events_db.log_event(run_id, "trace1", "end", {"message": "Run completed"})
        self.runs_db.update_run_status(run_id, "completed")
        self.queue_db.update_job_status(run_id, "1", "completed")
        self.queue_db.update_job_status(run_id, "2", "completed")
        
        # Final verification
        final_run = self.runs_db.get_run_inputs(run_id)
        assert final_run["status"] == "completed"
        
        final_events = self.events_db.get_run_events(run_id)
        assert len(final_events) == 3
        assert final_events[-1]["event_type"] == "end"
        
        final_jobs = self.queue_db.get_run_jobs(run_id)
        assert all(job["status"] == "completed" for job in final_jobs)
        
        final_stats = self.queue_db.get_queue_stats()
        assert final_stats["completed"] == 2
    
    def test_error_handling(self):
        """Test error handling in real DynamoDB operations."""
        # Test invalid table access (should raise DatabaseError)
        invalid_db = DynamoDBBase("nonexistent-table", 
                                 aws_access_key_id=self.aws_access_key_id,
                                 aws_secret_access_key=self.aws_secret_access_key,
                                 aws_region=self.aws_region)
        
        with pytest.raises(Exception):  # Should raise DatabaseError or ClientError
            invalid_db.get({"_id": "test"})
        
        # Test invalid key operations
        run_id = "test-run-errors"
        
        # Try to get non-existent run
        result = self.runs_db.get_run_inputs(run_id)
        assert result is None
        
        # Try to update non-existent job
        result = self.queue_db.update_job_status(run_id, "999", "running")
        # This should either succeed (DynamoDB doesn't validate existence) or raise an error
        assert isinstance(result, bool)
        
        # Try to delete non-existent event
        result = self.events_db.delete({"_id": f"{run_id}:nonexistent-event"})
        # This should either succeed or raise an error
        assert isinstance(result, bool)
