#!/usr/bin/env python

"""
Queue management for iac-ci platform.

This module provides the refactored load_job function that uses pre-loaded
packages and coordinates executor triggering.
"""

import uuid
from typing import Dict, Any, Optional, List

from ..database.queue import QueueDB
from ..database.events import EventsDB
from ..pre_load import PreLoadJob


class JobQueueManager:
    """
    Manages job queue operations and executor coordination.
    
    This class handles the refactored load_job function that focuses on
    orchestration using pre-loaded packages rather than inline SSM/Secrets
    processing.
    """
    
    def __init__(self, aws_access_key_id: str = None, aws_secret_access_key: str = None,
                 aws_region: str = None, aws_session_token: str = None):
        """
        Initialize JobQueueManager with AWS credentials and database connections.
        
        Args:
            aws_access_key_id (str): AWS access key ID
            aws_secret_access_key (str): AWS secret access key
            aws_region (str): AWS region
            aws_session_token (str): AWS session token
        """
        # Initialize database connections
        self.queue_db = QueueDB(
            aws_access_key_id=aws_access_key_id,
            aws_secret_access_key=aws_secret_access_key,
            aws_region=aws_region,
            aws_session_token=aws_session_token
        )
        
        self.events_db = EventsDB(
            aws_access_key_id=aws_access_key_id,
            aws_secret_access_key=aws_secret_access_key,
            aws_region=aws_region,
            aws_session_token=aws_session_token
        )
        
        # Initialize pre-load job processor
        self.pre_load_job = PreLoadJob(
            aws_access_key_id=aws_access_key_id,
            aws_secret_access_key=aws_secret_access_key,
            aws_region=aws_region,
            aws_session_token=aws_session_token
        )
    
    def generate_trace_id(self) -> str:
        """
        Generate a unique trace ID for tracking.
        
        Returns:
            str: Unique trace identifier
        """
        return str(uuid.uuid4())
    
    def log_event(self, run_id: str, trace_id: str, event_type: str, 
                  event_data: Dict[str, Any]) -> bool:
        """
        Log an event to the events database.
        
        Args:
            run_id (str): Run identifier
            trace_id (str): Trace identifier
            event_type (str): Type of event
            event_data (Dict[str, Any]): Event-specific data
            
        Returns:
            bool: True if successful
        """
        try:
            return self.events_db.log_event(run_id, trace_id, event_type, event_data)
        except Exception as e:
            print(f"Failed to log event: {e}")
            return False
    
    def check_active_jobs_for_timeout(self, run_id: str) -> List[str]:
        """
        Check active jobs for timeout and stop them if needed.
        
        Args:
            run_id (str): Run identifier
            
        Returns:
            List[str]: List of stopped job IDs
        """
        stopped_jobs = []
        
        try:
            # Get running jobs for the run
            running_jobs = self.queue_db.get_run_jobs(run_id)
            running_jobs = [job for job in running_jobs if job.get("status") == "running"]
            
            for job in running_jobs:
                job_num = job.get("job_num")
                job_data = job.get("job_data", {})
                timeout = job_data.get("timeout", 3600)  # Default 1 hour
                
                # Check if job has timed out
                started_at = job.get("started_at")
                if started_at:
                    from datetime import datetime
                    start_time = datetime.fromisoformat(started_at.replace('Z', '+00:00'))
                    elapsed = (datetime.utcnow().replace(tzinfo=start_time.tzinfo) - start_time).total_seconds()
                    
                    if elapsed > timeout:
                        # Stop the job (implementation depends on executor type)
                        executor_type = job_data.get("executor_type", "lambda")
                        
                        if executor_type == "codebuild":
                            self._stop_codebuild_job(run_id, job_num)
                        elif executor_type == "lambda":
                            # Lambda jobs can't be stopped once invoked
                            pass
                        
                        # Update job status
                        self.queue_db.update_job_status(run_id, job_num, "failed", "Job timed out")
                        stopped_jobs.append(f"{run_id}:{job_num}")
            
        except Exception as e:
            print(f"Error checking job timeouts: {e}")
        
        return stopped_jobs
    
    def _stop_codebuild_job(self, run_id: str, job_num: str):
        """
        Stop a CodeBuild job.
        
        Args:
            run_id (str): Run identifier
            job_num (str): Job number
        """
        # Implementation would depend on CodeBuild integration
        # This is a placeholder for the actual stop logic
        print(f"Stopping CodeBuild job {run_id}:{job_num}")
        pass
    
    def trigger_executor(self, run_id: str, job_num: str, job_data: Dict[str, Any], 
                       temp_s3_location: str) -> bool:
        """
        Trigger executor with pre-loaded package.
        
        Args:
            run_id (str): Run identifier
            job_num (str): Job number
            job_data (Dict[str, Any]): Job configuration data
            temp_s3_location (str): S3 location of encrypted package
            
        Returns:
            bool: True if executor triggered successfully
        """
        try:
            executor_type = job_data.get("executor_type", "lambda")
            
            if executor_type == "codebuild":
                return self._trigger_codebuild_executor(run_id, job_num, job_data, temp_s3_location)
            elif executor_type == "lambda":
                return self._trigger_lambda_executor(run_id, job_num, job_data, temp_s3_location)
            else:
                raise ValueError(f"Unknown executor type: {executor_type}")
                
        except Exception as e:
            print(f"Failed to trigger executor for {run_id}:{job_num}: {e}")
            return False
    
    def _trigger_codebuild_executor(self, run_id: str, job_num: str, job_data: Dict[str, Any], 
                                  temp_s3_location: str) -> bool:
        """
        Trigger CodeBuild executor.
        
        Args:
            run_id (str): Run identifier
            job_num (str): Job number
            job_data (Dict[str, Any]): Job configuration data
            temp_s3_location (str): S3 location of encrypted package
            
        Returns:
            bool: True if triggered successfully
        """
        # Implementation would depend on CodeBuild integration
        print(f"Triggering CodeBuild executor for {run_id}:{job_num} with {temp_s3_location}")
        
        # Update job status to running
        self.queue_db.update_job_status(run_id, job_num, "running")
        
        return True
    
    def _trigger_lambda_executor(self, run_id: str, job_num: str, job_data: Dict[str, Any], 
                               temp_s3_location: str) -> bool:
        """
        Trigger Lambda executor.
        
        Args:
            run_id (str): Run identifier
            job_num (str): Job number
            job_data (Dict[str, Any]): Job configuration data
            temp_s3_location (str): S3 location of encrypted package
            
        Returns:
            bool: True if triggered successfully
        """
        # Implementation would depend on Lambda integration
        print(f"Triggering Lambda executor for {run_id}:{job_num} with {temp_s3_location}")
        
        # Update job status to running
        self.queue_db.update_job_status(run_id, job_num, "running")
        
        return True
    
    def load_job(self, run_id: str, src_trace_id: str) -> Dict[str, Any]:
        """
        Refactored load_job function using pre-loaded packages.
        
        This function focuses on orchestration rather than data preparation.
        It checks for jobs with completed pre-load status and triggers executors.
        
        Args:
            run_id (str): Run identifier
            src_trace_id (str): Source trace ID
            
        Returns:
            Dict[str, Any]: Load job results with triggered executors count
            
        Raises:
            ValueError: If load job processing fails
        """
        trace_id = self.generate_trace_id()
        results = {
            "triggered_executors": 0,
            "failed_executors": 0,
            "pre_load_triggered": 0,
            "errors": []
        }
        
        try:
            # Log start event
            self.log_event(run_id, trace_id, "load_job_start", {
                "run_id": run_id,
                "src_trace_id": src_trace_id
            })
            
            # Check active jobs for timeout
            stopped_jobs = self.check_active_jobs_for_timeout(run_id)
            if stopped_jobs:
                self.log_event(run_id, trace_id, "jobs_stopped", {
                    "stopped_jobs": stopped_jobs
                })
            
            # Get jobs that need pre-load processing
            pending_jobs = self.queue_db.get_pending_pre_load_jobs()
            pending_jobs = [job for job in pending_jobs if job.get("run_id") == run_id]
            
            # Trigger pre-load for pending jobs
            for job in pending_jobs:
                job_num = job.get("job_num")
                try:
                    # Trigger pre-load processing
                    self.pre_load_job.run(run_id, job_num, trace_id)
                    results["pre_load_triggered"] += 1
                except Exception as e:
                    results["errors"].append(f"Pre-load failed for {job_num}: {e}")
                    continue
            
            # Get jobs ready for execution (pre-load completed)
            ready_jobs = self.queue_db.get_ready_jobs()
            ready_jobs = [job for job in ready_jobs if job.get("run_id") == run_id]
            
            # Trigger executors for ready jobs
            for job in ready_jobs:
                job_num = job.get("job_num")
                job_data = job.get("job_data", {})
                temp_s3_location = job.get("temp_s3_location")
                
                if not temp_s3_location:
                    results["errors"].append(f"No temp_s3_location for job {job_num}")
                    continue
                
                try:
                    # Trigger executor with pre-loaded package
                    success = self.trigger_executor(run_id, job_num, job_data, temp_s3_location)
                    
                    if success:
                        results["triggered_executors"] += 1
                        self.log_event(run_id, trace_id, "executor_triggered", {
                            "job_num": job_num,
                            "temp_s3_location": temp_s3_location
                        })
                    else:
                        results["failed_executors"] += 1
                        results["errors"].append(f"Failed to trigger executor for job {job_num}")
                        
                except Exception as e:
                    results["failed_executors"] += 1
                    results["errors"].append(f"Executor trigger failed for {job_num}: {e}")
            
            # Log completion
            self.log_event(run_id, trace_id, "load_job_complete", results)
            
            return results
            
        except Exception as e:
            # Log error
            self.log_event(run_id, trace_id, "load_job_failed", {
                "error": str(e),
                "results": results
            })
            
            raise ValueError(f"Load job processing failed for {run_id}: {e}")
    
    def get_job_status_summary(self, run_id: str) -> Dict[str, Any]:
        """
        Get a summary of job statuses for a run.
        
        Args:
            run_id (str): Run identifier
            
        Returns:
            Dict[str, Any]: Job status summary
        """
        try:
            jobs = self.queue_db.get_run_jobs(run_id)
            
            summary = {
                "total_jobs": len(jobs),
                "pre_load_pending": 0,
                "pre_load_in_progress": 0,
                "pre_load_completed": 0,
                "pre_load_failed": 0,
                "job_queued": 0,
                "job_running": 0,
                "job_completed": 0,
                "job_failed": 0,
                "ready_for_execution": 0
            }
            
            for job in jobs:
                # Pre-load status counts
                pre_load_status = job.get("pre_load_status", "pending")
                summary[f"pre_load_{pre_load_status}"] = summary.get(f"pre_load_{pre_load_status}", 0) + 1
                
                # Job status counts
                job_status = job.get("status", "queued")
                summary[f"job_{job_status}"] = summary.get(f"job_{job_status}", 0) + 1
                
                # Ready for execution (pre-load completed and job queued)
                if pre_load_status == "completed" and job_status == "queued":
                    summary["ready_for_execution"] += 1
            
            return summary
            
        except Exception as e:
            raise ValueError(f"Failed to get job status summary for {run_id}: {e}")


# Legacy function wrapper for backward compatibility
def load_job(run_id: str, src_trace_id: str, **kwargs) -> Dict[str, Any]:
    """
    Legacy load_job function wrapper.
    
    Args:
        run_id (str): Run identifier
        src_trace_id (str): Source trace ID
        **kwargs: Additional arguments for JobQueueManager initialization
        
    Returns:
        Dict[str, Any]: Load job results
    """
    manager = JobQueueManager(**kwargs)
    return manager.load_job(run_id, src_trace_id)
