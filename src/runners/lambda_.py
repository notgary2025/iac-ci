"""
AWS Lambda Runner Implementation

This module provides the LambdaRunner class as a full implementation
of the IaCRunnerBase interface for AWS Lambda execution environment.
Extracts proven patterns from legacy LambdaResourceHelper.
"""

import os
import json
import uuid
import boto3
import botocore
import base64
from time import time
from typing import Dict, Any, Optional

from .base import IaCRunnerBase


class TimeoutError(Exception):
    """Custom exception for Lambda timeout scenarios."""
    pass


class LambdaRunner(IaCRunnerBase):
    """
    AWS Lambda implementation of IaCRunnerBase.
    
    This class provides Lambda-based IaC execution using proven patterns
    extracted from the legacy LambdaResourceHelper class.
    """
    
    def __init__(self, aws_access_key_id: str = None, aws_secret_access_key: str = None, 
                 aws_region: str = None, aws_session_token: str = None):
        """
        Initialize LambdaRunner with AWS credentials and configuration.
        
        Args:
            aws_access_key_id (str): AWS access key ID
            aws_secret_access_key (str): AWS secret access key
            aws_region (str): AWS region
            aws_session_token (str): AWS session token
        """
        # Credential precedence: class args > env vars > boto3 defaults
        self.aws_access_key_id = aws_access_key_id or os.getenv("AWS_ACCESS_KEY_ID")
        self.aws_secret_access_key = aws_secret_access_key or os.getenv("AWS_SECRET_ACCESS_KEY")
        self.aws_session_token = aws_session_token or os.getenv("AWS_SESSION_TOKEN")
        self.aws_region = aws_region or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        
        # Lambda function name from environment or default
        self.iac_platform = os.environ.get("IAC_PLATFORM", "config0")
        if self.iac_platform == "config0":
            self.lambda_function_name = f"{self.iac_platform}-iac"
        elif self.iac_platform == "config0-iac":
            self.lambda_function_name = "config0-iac"
        elif self.iac_platform == "iac-ci":
            self.lambda_function_name = "iac-ci"
        else:
            self.lambda_function_name = "iac-ci"
        
        # Lambda client with custom config (no retries, long timeouts)
        cfg = botocore.config.Config(
            retries={'max_attempts': 0},
            read_timeout=900,
            connect_timeout=900,
            region_name=self.aws_region
        )
        
        if self.aws_access_key_id and self.aws_secret_access_key:
            self.lambda_client = boto3.client(
                'lambda',
                config=cfg,
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
        else:
            self.lambda_client = boto3.client('lambda', config=cfg, region_name=self.aws_region)
        
        # Store execution data
        self.executions = {}
    
    def trigger(self, project_name: str, cmd: str) -> str:
        """
        Trigger a Lambda execution.
        
        Args:
            project_name (str): Lambda function name (overrides default)
            cmd (str): Command to execute
            
        Returns:
            str: Execution ID for tracking
        """
        # Use provided project_name or default function name
        function_name = project_name if project_name else self.lambda_function_name
        
        # Generate execution ID
        execution_id = str(uuid.uuid4())
        
        # Prepare payload with base64 encoding (legacy pattern)
        payload = {
            "cmds_b64": base64.b64encode(cmd.encode()).decode(),
            "env_vars_b64": base64.b64encode(json.dumps({}).encode()).decode(),
        }
        
        # Store execution data
        self.executions[execution_id] = {
            "function_name": function_name,
            "cmd": cmd,
            "start_time": time(),
            "payload": payload
        }
        
        # Invoke Lambda with legacy configuration
        invocation_config = {
            'FunctionName': function_name,
            'InvocationType': 'RequestResponse',
            'LogType': 'Tail',
            'Payload': json.dumps(payload)
        }
        
        response = self.lambda_client.invoke(**invocation_config)
        
        # Store response for later retrieval
        self.executions[execution_id]["response"] = response
        self.executions[execution_id]["end_time"] = time()
        
        return execution_id
    
    def get(self, build_id: str, include_logs: bool = True, timeout_seconds: Optional[int] = None) -> Dict[str, Any]:
        """
        Get Lambda execution results.
        
        Args:
            build_id (str): Execution ID to retrieve results for
            include_logs (bool): Whether to include execution logs
            timeout_seconds (Optional[int]): Timeout for waiting on completion
            
        Returns:
            Dict[str, Any]: Execution results
            
        Raises:
            TimeoutError: If execution doesn't complete within timeout
            ValueError: If execution ID is not found
        """
        if build_id not in self.executions:
            raise ValueError(f"Execution ID {build_id} not found")
        
        execution = self.executions[build_id]
        
        # Check timeout
        if timeout_seconds:
            elapsed = time() - execution["start_time"]
            if elapsed > timeout_seconds:
                raise TimeoutError(f"Execution {build_id} timed out after {timeout_seconds} seconds")
        
        # Process response using legacy patterns
        response = execution["response"]
        results = {
            "execution_id": build_id,
            "status": None,
            "logs": "",
            "lambda_status": int(response.get("StatusCode", 0))
        }
        
        # Parse payload
        payload = json.loads(response["Payload"].read().decode())
        
        # Parse lambda results from payload body
        lambda_results = json.loads(payload["body"])
        
        # Extract stack trace if present
        if "stackTrace" in lambda_results:
            stack_trace = lambda_results["stackTrace"]
            results["failed_message"] = " ".join(stack_trace)
            results["output"] = " ".join(stack_trace)
        
        # Determine status using legacy logic
        if lambda_results.get("status") is True and results.get("lambda_status") == 200:
            results["status"] = "SUCCEEDED"
        elif lambda_results.get("status") is False or results.get("lambda_status") != 200:
            results["status"] = "FAILED"
            if "failed_message" not in results:
                results["failed_message"] = "lambda function failed"
        elif "failed_message" in results or "stackTrace" in lambda_results:
            # If there is a failed message or stack trace, we consider it failed
            results["status"] = "FAILED"
        else:
            results["status"] = "SUCCEEDED"
        
        # Extract logs if requested
        if include_logs and "LogResult" in response:
            results["logs"] = base64.b64decode(response["LogResult"]).decode()
            if "output" not in results:
                results["output"] = results["logs"]
        
        return results
    
    def stop(self, build_id: str) -> bool:
        """
        Stop a running Lambda execution.
        
        Args:
            build_id (str): Execution ID to stop
            
        Returns:
            bool: False (Lambda doesn't support stopping)
        """
        # Lambda doesn't support stopping once invoked
        return False
    
    def get_log(self, build_id: str) -> str:
        """
        Retrieve Lambda execution logs.
        
        Args:
            build_id (str): Execution ID to retrieve logs for
            
        Returns:
            str: Execution log content
            
        Raises:
            ValueError: If execution ID is not found
        """
        if build_id not in self.executions:
            raise ValueError(f"Execution ID {build_id} not found")
        
        execution = self.executions[build_id]
        response = execution["response"]
        
        # Extract logs from LogResult
        if "LogResult" in response:
            return base64.b64decode(response["LogResult"]).decode()
        
        return ""
