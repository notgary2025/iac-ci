#!/usr/bin/env python

"""
QueueDB implementation for iac-ci-queue table.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime

from .dynamo_base import DynamoDBBase


class QueueDB(DynamoDBBase):
    """
    Database interface for iac-ci-queue table.
    
    Key pattern: <run_id>:<job_num>
    
    This table manages job queue operations, including job lifecycle
    tracking, status updates, and queue management for the platform.
    """
    
    def __init__(self, **kwargs):
        """
        Initialize QueueDB for iac-ci-queue table.
        
        Args:
            **kwargs: Arguments passed to DynamoDBBase constructor
        """
        super().__init__(table_name="iac-ci-queue", **kwargs)
    
    def _generate_key(self, run_id: str, job_num: str) -> Dict[str, str]:
        """
        Generate the primary key for a queue job.
        
        Args:
            run_id: The run identifier
            job_num: The job number within the run
            
        Returns:
            Dictionary containing the primary key
        """
        return {"_id": f"{run_id}:{job_num}"}
    
    def enqueue_job(self, 
                   run_id: str, 
                   job_num: str,
                   job_data: Dict[str, Any],
                   priority: Optional[int] = 0) -> bool:
        """
        Add a job to the queue.
        
        Args:
            run_id: The run identifier
            job_num: The job number within the run
            job_data: Dictionary containing job-specific data
            priority: Optional priority level (higher numbers = higher priority)
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id, job_num)
        
        item = {
            "run_id": run_id,
            "job_num": job_num,
            "job_data": job_data,
            "status": "queued",
            "priority": priority,
            "created_at": datetime.utcnow().isoformat() + 'Z',
            "updated_at": datetime.utcnow().isoformat() + 'Z',
            "pre_load_status": "pending",
            "temp_s3_location": None,
            "pre_load_error": None
        }
        
        return self.put(key, item)
    
    def get_job(self, run_id: str, job_num: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve a specific job from the queue.
        
        Args:
            run_id: The run identifier
            job_num: The job number within the run
            
        Returns:
            Job data if found, None otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id, job_num)
        return self.get(key)
    
    def update_job_status(self, 
                          run_id: str, 
                          job_num: str, 
                          status: str,
                          status_message: Optional[str] = None) -> bool:
        """
        Update the status of a job.
        
        Args:
            run_id: The run identifier
            job_num: The job number within the run
            status: New status (e.g., 'queued', 'running', 'completed', 'failed')
            status_message: Optional status message
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id, job_num)
        
        updates = {
            "status": status,
            "updated_at": datetime.utcnow().isoformat() + 'Z'
        }
        
        if status_message:
            updates["status_message"] = status_message
        
        # Add timestamp for status transitions
        if status == "running":
            updates["started_at"] = datetime.utcnow().isoformat() + 'Z'
        elif status in ["completed", "failed"]:
            updates["finished_at"] = datetime.utcnow().isoformat() + 'Z'
        
        return self.update(key, updates)
    
    def update_pre_load_status(self, 
                              run_id: str, 
                              job_num: str, 
                              pre_load_status: str,
                              temp_s3_location: Optional[str] = None,
                              pre_load_error: Optional[str] = None) -> bool:
        """
        Update the pre-load status of a job.
        
        Args:
            run_id: The run identifier
            job_num: The job number within the run
            pre_load_status: New pre-load status (pending, in_progress, completed, failed)
            temp_s3_location: Optional temporary S3 location for completed pre-loads
            pre_load_error: Optional error message for failed pre-loads
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id, job_num)
        
        updates = {
            "pre_load_status": pre_load_status,
            "updated_at": datetime.utcnow().isoformat() + 'Z'
        }
        
        if temp_s3_location:
            updates["temp_s3_location"] = temp_s3_location
        
        if pre_load_error:
            updates["pre_load_error"] = pre_load_error
        
        return self.update(key, updates)
    
    def get_jobs_by_pre_load_status(self, pre_load_status: str) -> List[Dict[str, Any]]:
        """
        Get all jobs with a specific pre-load status.
        
        Args:
            pre_load_status: The pre-load status to filter by
            
        Returns:
            List of jobs with the specified pre-load status, ordered by priority and created_at
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        from boto3.dynamodb.conditions import Key
        
        filter_expr = Key("pre_load_status").eq(pre_load_status)
        jobs = self.scan(filter_expression=filter_expr)
        
        # Sort by priority (descending) then created_at (ascending)
        jobs.sort(key=lambda x: (-x.get('priority', 0), x.get('created_at', '')))
        return jobs
    
    def get_ready_jobs(self) -> List[Dict[str, Any]]:
        """
        Get jobs that are ready for execution (pre_load_status='completed').
        
        Returns:
            List of jobs ready for execution
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        return self.get_jobs_by_pre_load_status("completed")
    
    def get_pending_pre_load_jobs(self) -> List[Dict[str, Any]]:
        """
        Get jobs that need pre-load processing (pre_load_status='pending').
        
        Returns:
            List of jobs needing pre-load processing
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        return self.get_jobs_by_pre_load_status("pending")
    
    def get_run_jobs(self, run_id: str) -> List[Dict[str, Any]]:
        """
        Get all jobs for a specific run.
        
        Args:
            run_id: The run identifier
            
        Returns:
            List of jobs for the run, ordered by job_num
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        from boto3.dynamodb.conditions import Key
        
        filter_expr = Key("run_id").eq(run_id)
        jobs = self.scan(filter_expression=filter_expr)
        
        # Sort by job_num (convert to int for proper numeric sorting)
        jobs.sort(key=lambda x: int(x.get('job_num', '0')))
        return jobs
    
    def get_jobs_by_status(self, status: str) -> List[Dict[str, Any]]:
        """
        Get all jobs with a specific status.
        
        Args:
            status: The status to filter by
            
        Returns:
            List of jobs with the specified status, ordered by priority and created_at
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        from boto3.dynamodb.conditions import Key
        
        filter_expr = Key("status").eq(status)
        jobs = self.scan(filter_expression=filter_expr)
        
        # Sort by priority (descending) then created_at (ascending)
        jobs.sort(key=lambda x: (-x.get('priority', 0), x.get('created_at', '')))
        return jobs
    
    def get_next_job(self) -> Optional[Dict[str, Any]]:
        """
        Get the next job to process (highest priority queued job).
        
        Returns:
            Next job data if available, None otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        queued_jobs = self.get_jobs_by_status("queued")
        return queued_jobs[0] if queued_jobs else None
    
    def update_job_result(self, 
                         run_id: str, 
                         job_num: str, 
                         result: Dict[str, Any]) -> bool:
        """
        Update job result data.
        
        Args:
            run_id: The run identifier
            job_num: The job number within the run
            result: Dictionary containing job results
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id, job_num)
        
        updates = {
            "result": result,
            "updated_at": datetime.utcnow().isoformat() + 'Z'
        }
        
        return self.update(key, updates)
    
    def delete_job(self, run_id: str, job_num: str) -> bool:
        """
        Delete a job from the queue.
        
        Args:
            run_id: The run identifier
            job_num: The job number within the run
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id, job_num)
        return self.delete(key)
    
    def delete_run_jobs(self, run_id: str) -> bool:
        """
        Delete all jobs for a specific run.
        
        Args:
            run_id: The run identifier
            
        Returns:
            True if all jobs were successfully deleted
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        jobs = self.get_run_jobs(run_id)
        success = True
        
        for job in jobs:
            key = {"_id": job["_id"]}
            if not self.delete(key):
                success = False
        
        return success
    
    def get_queue_stats(self) -> Dict[str, int]:
        """
        Get statistics about the queue.
        
        Returns:
            Dictionary with counts for each status
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        all_jobs = self.scan()
        
        stats = {
            "queued": 0,
            "running": 0,
            "completed": 0,
            "failed": 0,
            "total": len(all_jobs)
        }
        
        for job in all_jobs:
            status = job.get("status", "unknown")
            if status in stats:
                stats[status] += 1
        
        return stats
    
    def job_exists(self, run_id: str, job_num: str) -> bool:
        """
        Check if a job exists in the queue.
        
        Args:
            run_id: The run identifier
            job_num: The job number within the run
            
        Returns:
            True if job exists, False otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        job_data = self.get_job(run_id, job_num)
        return job_data is not None
