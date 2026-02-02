#!/usr/bin/env python

"""
Pre-load job processing for iac-ci platform.

This module provides the PreLoadJob class that handles SSM and Secrets Manager
data extraction, encryption, and S3 upload before job execution.
"""

import json
import os
import uuid
import boto3
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List

from ..database.queue import QueueDB
from ..database.events import EventsDB
from ..helpers.ssm_helper import SSMHelper
from ..helpers.secrets_helper import SecretsManagerHelper
from ..helpers.encryption_helper import EncryptionHelper


class PreLoadJob:
    """
    Handles pre-load processing for iac-ci jobs.
    
    This class extracts SSM parameters and Secrets Manager data,
    combines them into an encrypted package, and uploads to temporary S3
    location before job execution.
    """
    
    def __init__(self, aws_access_key_id: str = None, aws_secret_access_key: str = None,
                 aws_region: str = None, aws_session_token: str = None):
        """
        Initialize PreLoadJob with AWS credentials and database connections.
        
        Args:
            aws_access_key_id (str): AWS access key ID
            aws_secret_access_key (str): AWS secret access key
            aws_region (str): AWS region
            aws_session_token (str): AWS session token
        """
        # Initialize AWS clients
        self.aws_access_key_id = aws_access_key_id
        self.aws_secret_access_key = aws_secret_access_key
        self.aws_session_token = aws_session_token
        self.aws_region = aws_region or "us-east-1"
        
        # Initialize S3 client
        if self.aws_access_key_id and self.aws_secret_access_key:
            self.s3_client = boto3.client(
                's3',
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
        else:
            self.s3_client = boto3.client('s3', region_name=self.aws_region)
        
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
        
        # Initialize helpers (will be created as needed)
        self._ssm_helper = None
        self._secrets_helper = None
        self._encryption_helper = None
    
    @property
    def ssm_helper(self) -> SSMHelper:
        """Lazy initialization of SSMHelper."""
        if self._ssm_helper is None:
            self._ssm_helper = SSMHelper(
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_region=self.aws_region,
                aws_session_token=self.aws_session_token
            )
        return self._ssm_helper
    
    @property
    def secrets_helper(self) -> SecretsManagerHelper:
        """Lazy initialization of SecretsManagerHelper."""
        if self._secrets_helper is None:
            self._secrets_helper = SecretsManagerHelper(
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_region=self.aws_region,
                aws_session_token=self.aws_session_token
            )
        return self._secrets_helper
    
    @property
    def encryption_helper(self) -> EncryptionHelper:
        """Lazy initialization of EncryptionHelper."""
        if self._encryption_helper is None:
            # This will be set when processing a specific job
            raise ValueError("EncryptionHelper not initialized - need KMS key from job")
    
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
    
    def extract_ssm_parameters(self, aws_ssm_store: str) -> Dict[str, Any]:
        """
        Extract and decode SSM parameters.
        
        Args:
            aws_ssm_store (str): SSM parameter store name
            
        Returns:
            Dict[str, Any]: Decoded SSM parameters
            
        Raises:
            ValueError: If SSM parameter extraction fails
        """
        try:
            if not aws_ssm_store:
                return {}
            
            # Get SSM parameter and decode to dictionary
            ssm_data = self.ssm_helper.get_decoded_parameter_dict(aws_ssm_store)
            
            return ssm_data
            
        except Exception as e:
            raise ValueError(f"Failed to extract SSM parameters from {aws_ssm_store}: {e}")
    
    def extract_secrets_manager_data(self, aws_secrets_manager: str) -> Dict[str, Any]:
        """
        Extract data from AWS Secrets Manager.
        
        Args:
            aws_secrets_manager (str): Secrets Manager secret name
            
        Returns:
            Dict[str, Any]: Secrets Manager data
            
        Raises:
            ValueError: If Secrets Manager extraction fails
        """
        try:
            if not aws_secrets_manager:
                return {}
            
            # Get secret from Secrets Manager
            secrets_data = self.secrets_helper.get_secret(aws_secrets_manager)
            
            return secrets_data
            
        except Exception as e:
            raise ValueError(f"Failed to extract secrets from {aws_secrets_manager}: {e}")
    
    def create_encrypted_package(self, ssm_data: Dict[str, Any], 
                               secrets_data: Dict[str, Any], 
                               aws_kms_key: str) -> str:
        """
        Combine data and encrypt with SOPS + KMS.
        
        Args:
            ssm_data (Dict[str, Any]): SSM parameters data
            secrets_data (Dict[str, Any]): Secrets Manager data
            aws_kms_key (str): AWS KMS key ID for encryption
            
        Returns:
            str: Encrypted package content
            
        Raises:
            ValueError: If package creation or encryption fails
        """
        try:
            # Initialize encryption helper with KMS key
            self._encryption_helper = EncryptionHelper(
                kms_key_id=aws_kms_key,
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_region=self.aws_region,
                aws_session_token=self.aws_session_token
            )
            
            # Create encrypted package
            encrypted_package = self.encryption_helper.create_encrypted_package(
                ssm_data, secrets_data
            )
            
            return encrypted_package
            
        except Exception as e:
            raise ValueError(f"Failed to create encrypted package: {e}")
    
    def generate_temp_s3_location(self, run_id: str, job_num: str) -> tuple:
        """
        Generate temporary S3 location with auto-expiration.
        
        Args:
            run_id (str): Run identifier
            job_num (str): Job number
            
        Returns:
            tuple: (bucket_name, object_key) for temporary storage
        """
        # Generate unique key with expiration timestamp
        timestamp = datetime.utcnow().isoformat().replace(':', '-')
        unique_id = str(uuid.uuid4())[:8]
        
        object_key = f"iac-ci-temp/{run_id}/{job_num}/{timestamp}-{unique_id}/encrypted_package.json"
        
        # Use environment variable or default bucket
        bucket_name = os.environ.get("IAC_CI_TEMP_BUCKET", "iac-ci-temp-storage")
        
        return bucket_name, object_key
    
    def upload_to_temp_s3(self, encrypted_package: str, bucket_name: str, 
                         object_key: str, expire_hours: int = 24) -> str:
        """
        Upload encrypted package to temporary S3 location.
        
        Args:
            encrypted_package (str): Encrypted package content
            bucket_name (str): S3 bucket name
            object_key (str): S3 object key
            expire_hours (int): Expiration time in hours
            
        Returns:
            str: S3 location URI
            
        Raises:
            ValueError: If upload fails
        """
        try:
            # Upload to S3
            self.s3_client.put_object(
                Bucket=bucket_name,
                Key=object_key,
                Body=encrypted_package.encode('utf-8'),
                ContentType='application/json',
                ServerSideEncryption='AES256'
            )
            
            # Set object expiration
            expiration_date = datetime.utcnow() + timedelta(hours=expire_hours)
            
            self.s3_client.put_object_lifecycle_configuration(
                Bucket=bucket_name,
                LifecycleConfiguration={
                    'Rules': [
                        {
                            'ID': f'expire-{object_key}',
                            'Status': 'Enabled',
                            'Filter': {'Prefix': object_key},
                            'Expiration': {'Date': expiration_date.isoformat() + 'Z'}
                        }
                    ]
                }
            )
            
            return f"s3://{bucket_name}/{object_key}"
            
        except Exception as e:
            raise ValueError(f"Failed to upload to S3: {e}")
    
    def run(self, run_id: str, job_num: str, src_trace_id: str) -> str:
        """
        Main pre-load workflow.
        
        Args:
            run_id (str): Run identifier
            job_num (str): Job number
            src_trace_id (str): Source trace ID
            
        Returns:
            str: Temporary S3 location of encrypted package
            
        Raises:
            ValueError: If pre-load processing fails
        """
        trace_id = self.generate_trace_id()
        
        try:
            # Log start event
            self.log_event(run_id, trace_id, "pre_load_start", {
                "run_id": run_id,
                "job_num": job_num,
                "src_trace_id": src_trace_id
            })
            
            # Get job from queue
            job = self.queue_db.get_job(run_id, job_num)
            if not job:
                raise ValueError(f"Job {run_id}:{job_num} not found in queue")
            
            job_data = job.get("job_data", {})
            
            # Update pre-load status to in_progress
            self.queue_db.update_pre_load_status(run_id, job_num, "in_progress")
            
            # Extract job configuration
            aws_ssm_store = job_data.get("aws_ssm_store")
            aws_secrets_manager = job_data.get("aws_secrets_manager")
            aws_kms_key = job_data.get("aws_kms_key")
            
            if not aws_kms_key:
                raise ValueError("Job missing required aws_kms_key")
            
            # Log extraction start
            self.log_event(run_id, trace_id, "extraction_start", {
                "aws_ssm_store": aws_ssm_store,
                "aws_secrets_manager": aws_secrets_manager,
                "aws_kms_key": aws_kms_key
            })
            
            # Extract SSM parameters
            ssm_data = self.extract_ssm_parameters(aws_ssm_store)
            
            # Extract Secrets Manager data
            secrets_data = self.extract_secrets_manager_data(aws_secrets_manager)
            
            # Log extraction completion
            self.log_event(run_id, trace_id, "extraction_complete", {
                "ssm_param_count": len(ssm_data),
                "secrets_count": len(secrets_data)
            })
            
            # Create encrypted package
            encrypted_package = self.create_encrypted_package(
                ssm_data, secrets_data, aws_kms_key
            )
            
            # Generate temporary S3 location
            bucket_name, object_key = self.generate_temp_s3_location(run_id, job_num)
            
            # Upload to S3
            temp_s3_location = self.upload_to_temp_s3(
                encrypted_package, bucket_name, object_key
            )
            
            # Update job with pre-load completion
            self.queue_db.update_pre_load_status(
                run_id, job_num, "completed", 
                temp_s3_location=temp_s3_location
            )
            
            # Log completion
            self.log_event(run_id, trace_id, "pre_load_complete", {
                "temp_s3_location": temp_s3_location,
                "bucket_name": bucket_name,
                "object_key": object_key
            })
            
            return temp_s3_location
            
        except Exception as e:
            # Update job with error status
            try:
                self.queue_db.update_pre_load_status(
                    run_id, job_num, "failed", 
                    pre_load_error=str(e)
                )
            except:
                pass  # Don't let error handling mask original error
            
            # Log error
            self.log_event(run_id, trace_id, "pre_load_failed", {
                "error": str(e),
                "job_num": job_num
            })
            
            raise ValueError(f"Pre-load processing failed for {run_id}:{job_num}: {e}")
    
    def process_pending_jobs(self, run_id: Optional[str] = None) -> List[str]:
        """
        Process all pending pre-load jobs.
        
        Args:
            run_id (Optional[str]): Specific run ID to process, or None for all
            
        Returns:
            List[str]: List of successful S3 locations
        """
        successful_locations = []
        
        if run_id:
            # Process specific run
            jobs = self.queue_db.get_run_jobs(run_id)
        else:
            # Process all pending jobs
            jobs = self.queue_db.get_pending_pre_load_jobs()
        
        for job in jobs:
            try:
                job_run_id = job.get("run_id")
                job_num = job.get("job_num")
                
                if job.get("pre_load_status") != "pending":
                    continue
                
                temp_s3_location = self.run(job_run_id, job_num, "batch_process")
                successful_locations.append(temp_s3_location)
                
            except Exception as e:
                print(f"Failed to process job {job.get('run_id')}:{job.get('job_num')}: {e}")
                continue
        
        return successful_locations
