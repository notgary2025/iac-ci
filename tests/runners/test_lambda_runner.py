"""
Comprehensive test suite for LambdaRunner

This module provides parametrized unit tests for the LambdaRunner class,
testing success, failure, and timeout scenarios as specified
in the implementation plan.
"""

import pytest
import os
from unittest.mock import Mock, patch, MagicMock
from botocore.exceptions import ClientError
from time import time
import json
import base64

from src.runners.lambda_ import LambdaRunner, TimeoutError


class TestLambdaRunner:
    """Test suite for LambdaRunner class."""
    
    @pytest.fixture
    def mock_aws_credentials(self):
        """Mock AWS credentials for testing."""
        return {
            "aws_access_key_id": "test_access_key",
            "aws_secret_access_key": "test_secret_key",
            "aws_region": "us-east-1"
        }
    
    @pytest.fixture
    def lambda_runner(self, mock_aws_credentials):
        """Create LambdaRunner instance with mocked credentials."""
        with patch('boto3.client'):
            runner = LambdaRunner(**mock_aws_credentials)
            return runner
    
    @pytest.fixture
    def mock_lambda_responses(self):
        """Mock Lambda responses for different scenarios."""
        return {
            "success": {
                "StatusCode": 200,
                "LogResult": base64.b64encode("SUCCESS IAC\nBuild completed successfully".encode()).decode(),
                "Payload": Mock()
            },
            "failure": {
                "StatusCode": 200,
                "LogResult": base64.b64encode("FAILED IAC\nBuild failed with error".encode()).decode(),
                "Payload": Mock()
            },
            "lambda_failure": {
                "StatusCode": 500,
                "LogResult": base64.b64encode("Lambda execution failed".encode()).decode(),
                "Payload": Mock()
            }
        }
    
    @pytest.fixture
    def mock_payload_bodies(self):
        """Mock payload bodies for different scenarios."""
        return {
            "success": json.dumps({
                "statusCode": 200,
                "continue": True,
                "body": json.dumps({
                    "status": True,
                    "output": "SUCCESS IAC\nBuild completed successfully"
                })
            }),
            "failure": json.dumps({
                "statusCode": 200,
                "continue": False,
                "body": json.dumps({
                    "status": False,
                    "stackTrace": ["Error", "Build", "Failed"],
                    "failed_message": "Build failed"
                })
            }),
            "lambda_failure": json.dumps({
                "statusCode": 500,
                "continue": False,
                "body": json.dumps({
                    "status": False,
                    "failed_message": "Lambda execution failed"
                })
            })
        }
    
    def test_lambda_runner_initialization(self, mock_aws_credentials):
        """Test LambdaRunner initialization with credentials."""
        with patch('boto3.client') as mock_client:
            runner = LambdaRunner(**mock_aws_credentials)
            
            assert runner.aws_access_key_id == "test_access_key"
            assert runner.aws_secret_access_key == "test_secret_key"
            assert runner.aws_region == "us-east-1"
            assert runner.lambda_function_name == "config0-iac"
            assert runner.executions == {}
    
    def test_lambda_runner_initialization_with_env_vars(self):
        """Test LambdaRunner initialization with environment variables."""
        with patch.dict(os.environ, {
            'AWS_ACCESS_KEY_ID': 'env_access_key',
            'AWS_SECRET_ACCESS_KEY': 'env_secret_key',
            'AWS_DEFAULT_REGION': 'us-west-2'
        }), patch('boto3.client'):
            runner = LambdaRunner()
            
            assert runner.aws_access_key_id == 'env_access_key'
            assert runner.aws_secret_access_key == 'env_secret_key'
            assert runner.aws_region == 'us-west-2'
    
    @pytest.mark.parametrize("scenario,expected_status,expected_logs", [
        ("success", "SUCCEEDED", "SUCCESS IAC"),
        ("failure", "FAILED", "FAILED IAC"),
        ("lambda_failure", "FAILED", "Lambda execution failed")
    ])
    def test_trigger_and_get_success_scenarios(self, lambda_runner, mock_lambda_responses, 
                                              mock_payload_bodies, scenario, expected_status, expected_logs):
        """Test trigger and get methods for different scenarios."""
        # Setup mock response
        mock_response = mock_lambda_responses[scenario]
        mock_response["Payload"].read.return_value.decode.return_value = mock_payload_bodies[scenario]
        
        with patch.object(lambda_runner.lambda_client, 'invoke', return_value=mock_response):
            # Trigger execution
            execution_id = lambda_runner.trigger("config0-iac", "echo test")
            
            assert execution_id in lambda_runner.executions
            assert lambda_runner.executions[execution_id]["function_name"] == "config0-iac"
            assert lambda_runner.executions[execution_id]["cmd"] == "echo test"
            
            # Get results
            results = lambda_runner.get(execution_id)
            
            assert results["execution_id"] == execution_id
            assert results["status"] == expected_status
            assert expected_logs in results["logs"]
            assert results["lambda_status"] == mock_response["StatusCode"]
    
    def test_trigger_with_custom_function_name(self, lambda_runner):
        """Test trigger method with custom function name."""
        mock_response = {
            "StatusCode": 200,
            "LogResult": base64.b64encode("Test log".encode()).decode(),
            "Payload": Mock()
        }
        mock_response["Payload"].read.return_value.decode.return_value = json.dumps({
            "statusCode": 200,
            "continue": True,
            "body": json.dumps({"status": True})
        })
        
        with patch.object(lambda_runner.lambda_client, 'invoke', return_value=mock_response):
            execution_id = lambda_runner.trigger("custom-function", "echo custom")
            
            assert lambda_runner.executions[execution_id]["function_name"] == "custom-function"
    
    def test_get_with_timeout(self, lambda_runner):
        """Test get method with timeout handling."""
        # Setup mock response
        mock_response = {
            "StatusCode": 200,
            "LogResult": base64.b64encode("Test log".encode()).decode(),
            "Payload": Mock()
        }
        mock_response["Payload"].read.return_value.decode.return_value = json.dumps({
            "statusCode": 200,
            "continue": True,
            "body": json.dumps({"status": True})
        })
        
        with patch.object(lambda_runner.lambda_client, 'invoke', return_value=mock_response):
            execution_id = lambda_runner.trigger("config0-iac", "sleep 10")
            
            # Mock time to simulate timeout - update execution start time
            with patch('time.time') as mock_time:
                mock_time.side_effect = [0, 15]  # Start time = 0, current time = 15
                
                # Update the execution start time to match mocked time
                lambda_runner.executions[execution_id]["start_time"] = 0
                
                with pytest.raises(TimeoutError, match="timed out after 10 seconds"):
                    lambda_runner.get(execution_id, timeout_seconds=10)
    
    def test_get_invalid_execution_id(self, lambda_runner):
        """Test get method with invalid execution ID."""
        with pytest.raises(ValueError, match="Execution ID invalid-id not found"):
            lambda_runner.get("invalid-id")
    
    def test_stop_always_returns_false(self, lambda_runner):
        """Test stop method always returns False for Lambda."""
        result = lambda_runner.stop("any-execution-id")
        assert result is False
    
    def test_get_log_success(self, lambda_runner):
        """Test get_log method with valid execution ID."""
        mock_response = {
            "StatusCode": 200,
            "LogResult": base64.b64encode("Test log content".encode()).decode(),
            "Payload": Mock()
        }
        mock_response["Payload"].read.return_value.decode.return_value = json.dumps({
            "statusCode": 200,
            "continue": True,
            "body": json.dumps({"status": True})
        })
        
        with patch.object(lambda_runner.lambda_client, 'invoke', return_value=mock_response):
            execution_id = lambda_runner.trigger("config0-iac", "echo test")
            
            log_content = lambda_runner.get_log(execution_id)
            assert log_content == "Test log content"
    
    def test_get_log_invalid_execution_id(self, lambda_runner):
        """Test get_log method with invalid execution ID."""
        with pytest.raises(ValueError, match="Execution ID invalid-id not found"):
            lambda_runner.get_log("invalid-id")
    
    def test_get_log_missing_log_result(self, lambda_runner):
        """Test get_log method when LogResult is missing."""
        mock_response = {
            "StatusCode": 200,
            "Payload": Mock()
        }
        mock_response["Payload"].read.return_value.decode.return_value = json.dumps({
            "statusCode": 200,
            "continue": True,
            "body": json.dumps({"status": True})
        })
        
        with patch.object(lambda_runner.lambda_client, 'invoke', return_value=mock_response):
            execution_id = lambda_runner.trigger("config0-iac", "echo test")
            
            log_content = lambda_runner.get_log(execution_id)
            assert log_content == ""
    
    def test_payload_base64_encoding(self, lambda_runner):
        """Test that payload is properly base64 encoded."""
        mock_response = {
            "StatusCode": 200,
            "LogResult": base64.b64encode("Test".encode()).decode(),
            "Payload": Mock()
        }
        mock_response["Payload"].read.return_value.decode.return_value = json.dumps({
            "statusCode": 200,
            "continue": True,
            "body": json.dumps({"status": True})
        })
        
        with patch.object(lambda_runner.lambda_client, 'invoke') as mock_invoke:
            mock_invoke.return_value = mock_response
            
            lambda_runner.trigger("config0-iac", "echo test command")
            
            # Verify invoke was called with base64 encoded payload
            call_args = mock_invoke.call_args
            payload = json.loads(call_args[1]['Payload'])
            
            assert 'cmds_b64' in payload
            assert 'env_vars_b64' in payload
            
            # Verify base64 decoding works
            decoded_cmd = base64.b64decode(payload['cmds_b64']).decode()
            assert decoded_cmd == "echo test command"
    
    def test_lambda_function_name_resolution(self):
        """Test Lambda function name resolution based on IAC_PLATFORM."""
        test_cases = [
            ("config0", "config0-iac"),
            ("config0-iac", "config0-iac"),
            ("iac-ci", "iac-ci"),
            ("unknown", "iac-ci")
        ]
        
        for platform, expected_name in test_cases:
            with patch.dict(os.environ, {'IAC_PLATFORM': platform}), \
                 patch('boto3.client'):
                runner = LambdaRunner()
                assert runner.lambda_function_name == expected_name
