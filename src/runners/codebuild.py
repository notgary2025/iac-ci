"""
AWS CodeBuild Runner Implementation

This module provides the CodeBuildRunner class which implements the IaCRunnerBase
interface for AWS CodeBuild execution environment. It extracts proven patterns
from the legacy CodebuildResourceHelper class.
"""

import os
import re
import gzip
import boto3
import logging
from io import BytesIO
from time import sleep
from time import time
from typing import Dict, Any, Optional, List
from botocore.exceptions import ClientError

from .base import IaCRunnerBase


class TimeoutError(Exception):
    """Custom exception for build timeout scenarios."""
    pass


class CodeBuildRunner(IaCRunnerBase):
    """
    AWS CodeBuild implementation of IaCRunnerBase.
    
    This class provides functionality for triggering builds, monitoring status,
    and retrieving build logs from AWS CodeBuild service. It follows proven
    patterns extracted from the legacy CodebuildResourceHelper class.
    """
    
    def __init__(self, aws_access_key_id: str = None, aws_secret_access_key: str = None, 
                 aws_region: str = None, aws_session_token: str = None):
        """
        Initialize CodeBuildRunner with AWS credentials and configuration.
        
        Args:
            aws_access_key_id (str): AWS access key ID (optional)
            aws_secret_access_key (str): AWS secret access key (optional) 
            aws_region (str): AWS region (optional, defaults to us-east-1)
            aws_session_token (str): AWS session token (optional)
        """
        # Credential precedence: class args > env vars > boto3 defaults
        self.aws_access_key_id = aws_access_key_id or os.getenv("AWS_ACCESS_KEY_ID")
        self.aws_secret_access_key = aws_secret_access_key or os.getenv("AWS_SECRET_ACCESS_KEY")
        self.aws_session_token = aws_session_token or os.getenv("AWS_SESSION_TOKEN")
        self.aws_region = aws_region or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        
        # Create boto3 client with explicit credentials or let boto3 handle defaults
        if self.aws_access_key_id and self.aws_secret_access_key:
            self.codebuild_client = boto3.client(
                'codebuild',
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
            self.s3_client = boto3.client(
                's3',
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
            self.s3_resource = boto3.resource(
                's3',
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
        else:
            # Let boto3 use its default credential chain
            self.codebuild_client = boto3.client('codebuild', region_name=self.aws_region)
            self.s3_client = boto3.client('s3', region_name=self.aws_region)
            self.s3_resource = boto3.resource('s3', region_name=self.aws_region)
        
        # Configure logging to reduce noise
        logging.basicConfig()
        logging.getLogger('botocore').setLevel(logging.WARNING)
        logging.getLogger('boto3.resources.action').setLevel(logging.WARNING)
        logging.getLogger('s3transfer').setLevel(logging.WARNING)
        logging.getLogger('urllib3.connectionpool').setLevel(logging.WARNING)
    
    def trigger(self, project_name: str, cmd: str) -> str:
        """
        Trigger a CodeBuild execution.
        
        Args:
            project_name (str): CodeBuild project name
            cmd (str): Command to execute (passed as environment variable)
            
        Returns:
            str: Build ID for tracking the execution
            
        Raises:
            Exception: If build triggering fails
        """
        # Find available projects matching the basename
        available_projects = self._get_codebuild_projects(project_name)
        
        if not available_projects:
            # Fallback to the provided project name
            available_projects = [project_name]
        
        # Convert command to CodeBuild environment variable format
        env_vars = self._env_vars_to_codebuild_format({"CMD": cmd})
        
        # Try to trigger build on available projects
        for project in available_projects:
            inputargs = {
                "projectName": project,
                "environmentVariablesOverride": env_vars,
                "timeoutInMinutesOverride": 60  # Default 1 hour timeout
            }
            
            response = self.codebuild_client.start_build(**inputargs)
            build_id = response['build']['id']
            
            if build_id:
                return build_id
        
        raise Exception(f"Could not trigger CodeBuild execution for project: {project_name}")
    
    def get(self, build_id: str, include_logs: bool = True, timeout_seconds: Optional[int] = None) -> Dict[str, Any]:
        """
        Get build results and status.
        
        Args:
            build_id (str): Build ID to retrieve results for
            include_logs (bool): Whether to include build logs in results
            timeout_seconds (Optional[int]): Timeout for waiting on build completion
            
        Returns:
            Dict[str, Any]: Build results containing status, logs, and metadata
            
        Raises:
            TimeoutError: If build doesn't complete within timeout
            Exception: If build retrieval fails
        """
        if timeout_seconds is None:
            timeout_seconds = 3600  # Default 1 hour timeout
        
        start_time = time()
        
        while True:
            # Check build status
            build_status = self._get_build_status([build_id])
            
            if not build_status or build_id not in build_status:
                raise Exception(f"Build ID {build_id} not found")
            
            status_info = build_status[build_id]
            current_status = status_info["status"]
            
            # Check if build is complete
            if current_status in ["SUCCEEDED", "FAILED", "STOPPED", "TIMED_OUT", "FAULT"]:
                result = {
                    "status": current_status,
                    "build_id": build_id,
                    "logarn": status_info.get("logarn")
                }
                
                if include_logs:
                    result["logs"] = self.get_log(build_id)
                    result["log_source"] = self._detect_log_source(status_info.get("logarn"))
                
                return result
            
            # Check timeout
            elapsed_time = time() - start_time
            if elapsed_time > timeout_seconds:
                raise TimeoutError(f"Build {build_id} timed out after {timeout_seconds} seconds")
            
            # Wait before next check
            sleep(10)
    
    def stop(self, build_id: str) -> bool:
        """
        Stop a running CodeBuild.
        
        Args:
            build_id (str): Build ID to stop
            
        Returns:
            bool: True if build was successfully stopped, False otherwise
            
        Raises:
            Exception: If stop operation fails
        """
        try:
            self.codebuild_client.stop_build(id=build_id)
            return True
        except ClientError as e:
            raise Exception(f"Failed to stop build {build_id}: {e}")
    
    def get_log(self, build_id: str) -> str:
        """
        Retrieve CodeBuild logs using dual source approach (S3 primary, CloudWatch fallback).
        
        Args:
            build_id (str): Build ID to retrieve logs for
            
        Returns:
            str: Build log content
            
        Raises:
            Exception: If log retrieval fails from both sources
        """
        # Get build info to find log location
        build_status = self._get_build_status([build_id])
        
        if not build_status or build_id not in build_status:
            raise Exception(f"Build ID {build_id} not found")
        
        build_info = build_status[build_id]
        logarn = build_info.get("logarn")
        cloudwatch_log_group = build_info.get("cloudwatch_log_group")
        cloudwatch_log_stream = build_info.get("cloudwatch_log_stream")
        
        # Extract build ID suffix for temporary file
        build_id_suffix = build_id.split(":")[1] if ":" in build_id else build_id
        
        # Try S3 logs first (primary source)
        if logarn:
            try:
                return self._get_log_from_s3(logarn, build_id_suffix)
            except Exception as e:
                logging.warning(f"S3 log retrieval failed for build {build_id}: {e}")

        # Fallback to CloudWatch logs
        if cloudwatch_log_group and cloudwatch_log_stream:
            try:
                return self._get_log_from_cloudwatch(cloudwatch_log_group, cloudwatch_log_stream)
            except Exception as e:
                logging.warning(f"CloudWatch log retrieval failed for build {build_id}: {e}")

        # If neither source is available, try S3 with default naming
        try:
            return self._get_log_from_s3(None, build_id_suffix)
        except Exception as e:
            logging.warning(f"S3 log retrieval with default naming failed for build {build_id}: {e}")

        return f"Failed to retrieve logs for build {build_id} from S3 or CloudWatch"
    
    def _get_build_status(self, build_ids: List[str]) -> Dict[str, Dict[str, str]]:
        """
        Retrieve the build status for a list of build IDs.
        
        Args:
            build_ids (List[str]): List of build IDs to check status for
            
        Returns:
            Dict[str, Dict[str, str]]: Mapping build IDs to status and log information
        """
        builds = self.codebuild_client.batch_get_builds(ids=build_ids)['builds']
        
        return {
            build["id"]: {
                "status": build["buildStatus"],
                "logarn": build.get("logs", {}).get("s3LogsArn"),
                "cloudwatch_log_group": build.get("logs", {}).get("groupName"),
                "cloudwatch_log_stream": build.get("logs", {}).get("streamName"),
            }
            for build in builds
        }
    
    def _env_vars_to_codebuild_format(self, env_vars: Dict[str, str]) -> List[Dict[str, str]]:
        """
        Convert environment variables to the format required by CodeBuild.
        
        Args:
            env_vars (Dict[str, str]): Environment variables dictionary
            
        Returns:
            List[Dict[str, str]]: List of environment variable dictionaries for CodeBuild
        """
        skip_keys = [
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY", 
            "AWS_SESSION_TOKEN"
        ]
        
        codebuild_env_vars = []
        added_keys = []
        
        for key, value in env_vars.items():
            if not value:
                continue
                
            if key in skip_keys:
                continue
                
            if re.search(r"^CODEBUILD", key):
                continue
                
            if key in added_keys:
                continue
            
            added_keys.append(key)
            
            env_var = {
                'name': key,
                'value': value,
                'type': 'PLAINTEXT'
            }
            
            codebuild_env_vars.append(env_var)
        
        return codebuild_env_vars
    
    def _get_codebuild_projects(self, basename: str, max_queue_size: int = 5) -> List[str]:
        """
        Get available CodeBuild projects that can be triggered.
        
        Args:
            basename (str): Base name to filter projects
            max_queue_size (int): Maximum number of concurrent builds allowed
            
        Returns:
            List[str]: List of available CodeBuild project names
        """
        response = self.codebuild_client.list_projects()
        available_projects = {}
        
        for project in response['projects']:
            if basename not in project:
                continue
            
            # Check current build count for this project
            builds_response = self.codebuild_client.list_builds_for_project(
                projectName=project,
                sortOrder='ASCENDING'
            )
            
            if not builds_response["ids"]:
                available_projects[project] = 0
                continue
            
            build_statuses = self._get_build_status(builds_response["ids"])
            in_progress_count = 0
            
            for build_id, status_info in build_statuses.items():
                if status_info["status"] == "IN_PROGRESS":
                    in_progress_count += 1
            
            if in_progress_count < max_queue_size:
                available_projects[project] = in_progress_count
        
        if available_projects:
            # Sort by build count (least busy first)
            return sorted(available_projects, key=lambda x: available_projects[x])
        
        return []
    
    def _detect_log_source(self, logarn: str) -> str:
        """
        Detect the log source based on log ARN.
        
        Args:
            logarn (str): Log ARN from CodeBuild
            
        Returns:
            str: Log source type ('s3', 'cloudwatch', or 'unknown')
        """
        if logarn and "s3" in logarn:
            return "s3"
        elif logarn and "logs" in logarn:
            return "cloudwatch"
        else:
            return "unknown"
    
    def _get_log_from_s3(self, logarn: str, build_id_suffix: str) -> str:
        """
        Retrieve logs from S3 with enhanced error handling.
        
        Args:
            logarn (str): S3 log ARN or None for default naming
            build_id_suffix (str): Build ID suffix for fallback naming
            
        Returns:
            str: Decompressed log content
            
        Raises:
            Exception: If S3 log retrieval fails
        """
        if logarn:
            # Extract bucket and log name from ARN
            log_elements = logarn.split("/codebuild/logs/")
            log_name = f"codebuild/logs/{log_elements[1]}"
            log_bucket = log_elements[0].split("arn:aws:s3:::")[1]
        else:
            # Use default naming convention (configurable via environment)
            log_name = f"codebuild/logs/{build_id_suffix}.gz"
            log_bucket = os.getenv("IAC_CI_LOG_BUCKET", "config0-logs")
        
        # Get S3 object using resource (not client)
        obj = self.s3_resource.Object(log_bucket, log_name)
        log_data = obj.get()['Body'].read()
        
        # Decompress gzip content
        gzip_file = BytesIO(log_data)
        gzip_file = gzip.GzipFile(fileobj=gzip_file)
        log_content = gzip_file.read().decode('utf-8')
        
        return log_content
    
    def _get_log_from_cloudwatch(self, log_group: str, log_stream: str) -> str:
        """
        Retrieve logs from CloudWatch Logs with robust pagination and error handling.
        
        Args:
            log_group (str): CloudWatch log group name
            log_stream (str): CloudWatch log stream name
            
        Returns:
            str: CloudWatch log content
            
        Raises:
            Exception: If CloudWatch log retrieval fails
        """
        # Create CloudWatch Logs client
        logs_client = boto3.client(
            'logs',
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
            aws_session_token=self.aws_session_token,
            region_name=self.aws_region
        ) if self.aws_access_key_id and self.aws_secret_access_key else boto3.client('logs', region_name=self.aws_region)
        
        log_lines = []
        next_token = None
        previous_token = None
        max_time = 30  # 30 second timeout
        t0 = int(time())
        
        while True:
            _time_elapsed = int(time()) - t0
            if _time_elapsed > max_time:
                raise Exception(f"CloudWatch log retrieval timeout after {_time_elapsed} seconds")
            
            # Make API call to get log events
            if next_token:
                response = logs_client.get_log_events(
                    logGroupName=log_group,
                    logStreamName=log_stream,
                    startFromHead=True,
                    nextToken=next_token
                )
            else:
                response = logs_client.get_log_events(
                    logGroupName=log_group,
                    logStreamName=log_stream,
                    startFromHead=True
                )

            # Process response
            events = response.get('events', [])
            for event in events:
                log_lines.append(event['message'])

            # Get next token for pagination
            next_forward_token = response.get('nextForwardToken')
            next_backward_token = response.get('nextBackwardToken')
            
            # Break conditions:
            # 1. No next token (reached end)
            # 2. Same token as previous (no progress)
            # 3. Empty events and no new token (reached end)
            # 4. nextForwardToken equals nextBackwardToken (reached end)
            if not next_forward_token:
                # No more tokens, we're done
                break
            
            if next_forward_token == previous_token:
                # Same token as before, no progress - break to avoid infinite loop
                break
            
            if not events and next_forward_token == next_backward_token:
                # Empty events and tokens match - reached end
                break
            
            # Safety check to avoid excessive data
            if len(log_lines) > 100000:  # Limit to 100k lines
                raise Exception(f"CloudWatch log retrieval hit 100k line limit after {_time_elapsed} seconds")
            
            # Update tokens for next iteration
            previous_token = next_token
            next_token = next_forward_token
        
        # Build final log string
        log = ''.join(log_lines)
        if not log:
            raise Exception(f"CloudWatch log stream exists but contains no log events - log_group={log_group}, log_stream={log_stream}")
        return log
