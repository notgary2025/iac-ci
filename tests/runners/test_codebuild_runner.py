"""
Comprehensive test suite for CodeBuildRunner

This module provides parametrized unit tests for the CodeBuildRunner class,
testing success, failure, timeout, and stopped scenarios as specified
in the implementation plan.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from botocore.exceptions import ClientError
from time import time

from src.runners.codebuild import CodeBuildRunner, TimeoutError


class TestCodeBuildRunner:
    """Test suite for CodeBuildRunner class."""
    
    @pytest.fixture
    def mock_aws_credentials(self):
        """Mock AWS credentials for testing."""
        return {
            "aws_access_key_id": "test_access_key",
            "aws_secret_access_key": "test_secret_key",
            "aws_region": "us-east-1"
        }
    
    @pytest.fixture
    def codebuild_runner(self, mock_aws_credentials):
        """Create CodeBuildRunner instance with mocked credentials."""
        with patch('boto3.client'), patch('boto3.resource'):
            runner = CodeBuildRunner(**mock_aws_credentials)
            return runner
    
    @pytest.fixture
    def mock_build_responses(self):
        """Mock build responses for different scenarios."""
        return {
            "success": {
                "build": {
                    "id": "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
                }
            },
            "build_status_success": {
                "builds": [
                    {
                        "id": "codebuild/config0-iac:12345678-1234-1234-1234-123456789012",
                        "buildStatus": "SUCCEEDED",
                        "logs": {
                            "s3LogsArn": "arn:aws:s3:::config0-logs/codebuild/logs/12345678-1234-1234-1234-123456789012.gz",
                            "groupName": "/aws/codebuild/config0-iac",
                            "streamName": "12345678-1234-1234-1234-123456789012"
                        }
                    }
                ]
            },
            "build_status_failed": {
                "builds": [
                    {
                        "id": "codebuild/config0-iac:12345678-1234-1234-1234-123456789012",
                        "buildStatus": "FAILED",
                        "logs": {
                            "s3LogsArn": "arn:aws:s3:::config0-logs/codebuild/logs/12345678-1234-1234-1234-123456789012.gz",
                            "groupName": "/aws/codebuild/config0-iac",
                            "streamName": "12345678-1234-1234-1234-123456789012"
                        }
                    }
                ]
            },
            "build_status_in_progress": {
                "builds": [
                    {
                        "id": "codebuild/config0-iac:12345678-1234-1234-1234-123456789012",
                        "buildStatus": "IN_PROGRESS",
                        "logs": {
                            "s3LogsArn": "arn:aws:s3:::config0-logs/codebuild/logs/12345678-1234-1234-1234-123456789012.gz",
                            "groupName": "/aws/codebuild/config0-iac",
                            "streamName": "12345678-1234-1234-1234-123456789012"
                        }
                    }
                ]
            },
            "build_status_stopped": {
                "builds": [
                    {
                        "id": "codebuild/config0-iac:12345678-1234-1234-1234-123456789012",
                        "buildStatus": "STOPPED",
                        "logs": {
                            "cloudWatchLogsArn": "arn:aws:logs:us-east-1:123456789012:log-group:/aws/codebuild/config0-iac",
                            "groupName": "/aws/codebuild/config0-iac",
                            "streamName": "12345678-1234-1234-1234-123456789012"
                        }
                    }
                ]
            },
            "build_status_cloudwatch_only": {
                "builds": [
                    {
                        "id": "codebuild/config0-iac:12345678-1234-1234-1234-123456789012",
                        "buildStatus": "SUCCEEDED",
                        "logs": {
                            "groupName": "/aws/codebuild/config0-iac",
                            "streamName": "12345678-1234-1234-1234-123456789012"
                        }
                    }
                ]
            },
            "list_projects": {
                "projects": ["config0-iac", "config0-iac-2", "other-project"]
            },
            "list_builds_for_project": {
                "ids": []
            },
            "s3_log_content": b"Build log content here",
            "cloudwatch_log_content": [
                {"message": "CloudWatch log line 1\n"},
                {"message": "CloudWatch log line 2\n"},
                {"message": "Build completed successfully\n"}
            ]
        }
    
    def test_init_with_credentials(self, mock_aws_credentials):
        """Test CodeBuildRunner initialization with explicit credentials."""
        with patch('boto3.client') as mock_client:
            runner = CodeBuildRunner(**mock_aws_credentials)
            
            # Verify boto3.client was called with credentials
            assert mock_client.call_count == 2  # codebuild and s3 clients
            mock_client.assert_any_call(
                'codebuild',
                aws_access_key_id='test_access_key',
                aws_secret_access_key='test_secret_key',
                aws_session_token=None,
                region_name='us-east-1'
            )
    
    def test_init_with_env_vars(self):
        """Test CodeBuildRunner initialization with environment variables."""
        with patch.dict('os.environ', {
            'AWS_ACCESS_KEY_ID': 'env_access_key',
            'AWS_SECRET_ACCESS_KEY': 'env_secret_key',
            'AWS_DEFAULT_REGION': 'us-west-2'
        }):
            with patch('boto3.client') as mock_client:
                runner = CodeBuildRunner()
                
                # Verify boto3.client was called with env vars
                mock_client.assert_any_call(
                    'codebuild',
                    aws_access_key_id='env_access_key',
                    aws_secret_access_key='env_secret_key',
                    aws_session_token=None,
                    region_name='us-west-2'
                )
    
    def test_init_with_defaults(self):
        """Test CodeBuildRunner initialization with boto3 defaults."""
        with patch.dict('os.environ', {}, clear=True):
            with patch('boto3.client') as mock_client:
                runner = CodeBuildRunner()
                
                # Verify boto3.client was called with defaults
                mock_client.assert_any_call('codebuild', region_name='us-east-1')
    
    @pytest.mark.parametrize("scenario", [
        "success",
        "failure", 
        "timeout",
        "stopped"
    ])
    def test_trigger_success(self, codebuild_runner, mock_build_responses, scenario):
        """Test successful build triggering."""
        # Mock the project listing and build triggering
        codebuild_runner.codebuild_client.list_projects.return_value = mock_build_responses["list_projects"]
        codebuild_runner.codebuild_client.list_builds_for_project.return_value = mock_build_responses["list_builds_for_project"]
        codebuild_runner.codebuild_client.start_build.return_value = mock_build_responses["success"]
        
        # Trigger build
        build_id = codebuild_runner.trigger("config0-iac", "echo hello")
        
        # Verify build ID is returned
        assert build_id == "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Verify start_build was called
        codebuild_runner.codebuild_client.start_build.assert_called_once()
        
        # Verify environment variables were formatted correctly
        call_args = codebuild_runner.codebuild_client.start_build.call_args[1]
        assert "environmentVariablesOverride" in call_args
        env_vars = call_args["environmentVariablesOverride"]
        assert any(env["name"] == "CMD" and env["value"] == "echo hello" for env in env_vars)
    
    def test_trigger_failure_no_projects(self, codebuild_runner):
        """Test build triggering failure when no projects available."""
        # Mock empty project list
        codebuild_runner.codebuild_client.list_projects.return_value = {"projects": []}
        
        # Should raise exception
        with pytest.raises(Exception, match="Could not trigger CodeBuild execution"):
            codebuild_runner.trigger("config0-iac", "echo hello")
    
    def test_trigger_failure_all_projects_fail(self, codebuild_runner, mock_build_responses):
        """Test build triggering failure when all projects fail to start."""
        # Mock project listing but all start_build calls fail
        codebuild_runner.codebuild_client.list_projects.return_value = mock_build_responses["list_projects"]
        codebuild_runner.codebuild_client.list_builds_for_project.return_value = mock_build_responses["list_builds_for_project"]
        codebuild_runner.codebuild_client.start_build.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied"}}, "StartBuild"
        )
        
        # Should raise exception
        with pytest.raises(Exception, match="Could not trigger CodeBuild execution"):
            codebuild_runner.trigger("config0-iac", "echo hello")
    
    def test_get_success_scenario(self, codebuild_runner, mock_build_responses):
        """Test get method with successful build scenario."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status returning success
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_success"]
        
        # Mock S3 log retrieval using s3_resource (not s3_client)
        mock_s3_obj = Mock()
        mock_s3_obj.get.return_value = {"Body": Mock(read=Mock(return_value=mock_build_responses["s3_log_content"]))}
        codebuild_runner.s3_resource.Object.return_value = mock_s3_obj
        
        # Get build results
        result = codebuild_runner.get(build_id, include_logs=True, timeout_seconds=60)
        
        # Verify result structure
        assert result["status"] == "SUCCEEDED"
        assert result["build_id"] == build_id
        assert "logs" in result
        assert result["log_source"] == "s3"
        assert "Build log content here" in result["logs"]
    
    def test_get_failure_scenario(self, codebuild_runner, mock_build_responses):
        """Test get method with failed build scenario."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status returning failure
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_failed"]
        
        # Mock S3 log retrieval using s3_resource (not s3_client)
        mock_s3_obj = Mock()
        mock_s3_obj.get.return_value = {"Body": Mock(read=Mock(return_value=mock_build_responses["s3_log_content"]))}
        codebuild_runner.s3_resource.Object.return_value = mock_s3_obj
        
        # Get build results
        result = codebuild_runner.get(build_id, include_logs=True, timeout_seconds=60)
        
        # Verify result structure
        assert result["status"] == "FAILED"
        assert result["build_id"] == build_id
        assert "logs" in result
        assert result["log_source"] == "s3"
    
    def test_get_timeout_scenario(self, codebuild_runner, mock_build_responses):
        """Test get method with timeout scenario."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status returning IN_PROGRESS, then timeout
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_in_progress"]
        
        # Mock sleep to speed up test
        with patch('time.sleep', return_value=None):
            with patch('time.time', side_effect=[0, 1, 2]):  # Simulate time passing
                # Should raise TimeoutError
                with pytest.raises(TimeoutError, match="timed out after 60 seconds"):
                    codebuild_runner.get(build_id, timeout_seconds=60)
    
    def test_get_stopped_scenario(self, codebuild_runner, mock_build_responses):
        """Test get method with stopped build scenario."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status returning stopped with CloudWatch logs
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_stopped"]
        
        # Get build results - logs will return a failure message when retrieval fails
        result = codebuild_runner.get(build_id, include_logs=True, timeout_seconds=60)
        
        # Verify result structure
        assert result["status"] == "STOPPED"
        assert result["build_id"] == build_id
        assert "logs" in result
        assert result["log_source"] == "cloudwatch"
    
    def test_get_build_not_found(self, codebuild_runner):
        """Test get method when build ID is not found."""
        build_id = "nonexistent-build-id"
        
        # Mock empty build status response
        codebuild_runner.codebuild_client.batch_get_builds.return_value = {"builds": []}
        
        # Should raise exception
        with pytest.raises(Exception, match="Build ID .* not found"):
            codebuild_runner.get(build_id)
    
    def test_stop_success(self, codebuild_runner):
        """Test successful build stopping."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock successful stop
        codebuild_runner.codebuild_client.stop_build.return_value = {}
        
        # Stop build
        result = codebuild_runner.stop(build_id)
        
        # Verify result
        assert result is True
        codebuild_runner.codebuild_client.stop_build.assert_called_once_with(id=build_id)
    
    def test_stop_failure(self, codebuild_runner):
        """Test build stopping failure."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock stop failure
        codebuild_runner.codebuild_client.stop_build.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "Access Denied"}}, "StopBuild"
        )
        
        # Should raise exception with our custom message
        with pytest.raises(Exception, match=f"Failed to stop build {build_id}"):
            codebuild_runner.stop(build_id)
    
    def test_get_log_success(self, codebuild_runner, mock_build_responses):
        """Test successful log retrieval."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_success"]
        
        # Mock S3 log retrieval using s3_resource (not s3_client)
        mock_s3_obj = Mock()
        mock_s3_obj.get.return_value = {"Body": Mock(read=Mock(return_value=mock_build_responses["s3_log_content"]))}
        codebuild_runner.s3_resource.Object.return_value = mock_s3_obj
        
        # Get logs
        log_content = codebuild_runner.get_log(build_id)
        
        # Verify log content
        assert "Build log content here" in log_content
    
    def test_get_log_build_not_found(self, codebuild_runner):
        """Test log retrieval when build ID is not found."""
        build_id = "nonexistent-build-id"
        
        # Mock empty build status response
        codebuild_runner.codebuild_client.batch_get_builds.return_value = {"builds": []}
        
        # Should raise exception
        with pytest.raises(Exception, match="Build ID .* not found"):
            codebuild_runner.get_log(build_id)
    
    def test_get_log_no_logarn(self, codebuild_runner, mock_build_responses):
        """Test log retrieval when no log ARN is available - falls back to default S3 naming."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status without log ARN
        codebuild_runner.codebuild_client.batch_get_builds.return_value = {
            "builds": [
                {
                    "id": build_id,
                    "buildStatus": "SUCCEEDED",
                    "logs": {}
                }
            ]
        }
        
        # Mock S3 resource for default naming fallback
        mock_s3_obj = Mock()
        mock_s3_obj.get.return_value = {"Body": Mock(read=Mock(return_value=mock_build_responses["s3_log_content"]))}
        codebuild_runner.s3_resource.Object.return_value = mock_s3_obj
        
        # Should try S3 with default naming
        log_content = codebuild_runner.get_log(build_id)
        assert "Build log content here" in log_content
    
    def test_get_log_cloudwatch_fallback(self, codebuild_runner, mock_build_responses):
        """Test log retrieval falling back to CloudWatch when S3 fails."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status with both S3 and CloudWatch info
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_success"]
        
        # Mock S3 failure using s3_resource
        codebuild_runner.s3_resource.Object.side_effect = ClientError(
            {"Error": {"Code": "NoSuchKey"}}, "GetObject"
        )
        
        # Mock CloudWatch success
        with patch('boto3.client') as mock_boto3:
            mock_logs_client = Mock()
            mock_boto3.return_value = mock_logs_client
            
            mock_logs_client.get_log_events.return_value = {
                'events': mock_build_responses["cloudwatch_log_content"],
                'nextForwardToken': None
            }
            
            # Get logs
            log_content = codebuild_runner.get_log(build_id)
            
            # Verify CloudWatch was used
            assert "CloudWatch log line 1" in log_content
            assert "CloudWatch log line 2" in log_content
    
    def test_get_log_cloudwatch_only(self, codebuild_runner, mock_build_responses):
        """Test log retrieval when only CloudWatch logs are available."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status with only CloudWatch info
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_cloudwatch_only"]
        
        # Mock CloudWatch success
        with patch('boto3.client') as mock_boto3:
            mock_logs_client = Mock()
            mock_boto3.return_value = mock_logs_client
            
            mock_logs_client.get_log_events.return_value = {
                'events': mock_build_responses["cloudwatch_log_content"],
                'nextForwardToken': None
            }
            
            # Get logs
            log_content = codebuild_runner.get_log(build_id)
            
            # Verify CloudWatch was used
            assert "CloudWatch log line 1" in log_content
            assert "CloudWatch log line 2" in log_content
    
    def test_get_log_both_sources_fail(self, codebuild_runner, mock_build_responses):
        """Test log retrieval failure when both S3 and CloudWatch fail."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status with both S3 and CloudWatch info
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_success"]
        
        # Mock S3 failure using s3_resource
        codebuild_runner.s3_resource.Object.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied"}}, "GetObject"
        )
        
        # Mock CloudWatch failure
        with patch('boto3.client') as mock_boto3:
            mock_logs_client = Mock()
            mock_boto3.return_value = mock_logs_client
            
            mock_logs_client.get_log_events.side_effect = ClientError(
                {"Error": {"Code": "AccessDeniedException"}}, "GetLogEvents"
            )
            
            # Should raise exception
            with pytest.raises(Exception, match="Failed to retrieve logs from both S3 and CloudWatch"):
                codebuild_runner.get_log(build_id)
    
    def test_get_log_s3_fallback_default_naming(self, codebuild_runner, mock_build_responses):
        """Test S3 log retrieval with default naming when no ARN available."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status without log ARN
        codebuild_runner.codebuild_client.batch_get_builds.return_value = {
            "builds": [
                {
                    "id": build_id,
                    "buildStatus": "SUCCEEDED",
                    "logs": {}
                }
            ]
        }
        
        # Mock S3 success with default naming using s3_resource
        mock_s3_obj = Mock()
        mock_s3_obj.get.return_value = {"Body": Mock(read=Mock(return_value=mock_build_responses["s3_log_content"]))}
        codebuild_runner.s3_resource.Object.return_value = mock_s3_obj
        
        # Get logs
        log_content = codebuild_runner.get_log(build_id)
        
        # Verify S3 was called with default naming
        codebuild_runner.s3_resource.Object.assert_called_with("config0-logs", "codebuild/logs/12345678-1234-1234-1234-123456789012.gz")
        assert "Build log content here" in log_content
    
    def test_get_cloudwatch_log_pagination(self, codebuild_runner, mock_build_responses):
        """Test CloudWatch log retrieval with pagination."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status with CloudWatch info
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_cloudwatch_only"]
        
        # Mock CloudWatch pagination
        with patch('boto3.client') as mock_boto3:
            mock_logs_client = Mock()
            mock_boto3.return_value = mock_logs_client
            
            # First call returns some events and a next token
            mock_logs_client.get_log_events.side_effect = [
                {
                    'events': [{"message": "Page 1 content\n"}],
                    'nextForwardToken': 'token123',
                    'nextBackwardToken': 'token456'
                },
                {
                    'events': [{"message": "Page 2 content\n"}],
                    'nextForwardToken': None  # End of logs
                }
            ]
            
            # Get logs
            log_content = codebuild_runner.get_log(build_id)
            
            # Verify pagination worked
            assert "Page 1 content" in log_content
            assert "Page 2 content" in log_content
            assert mock_logs_client.get_log_events.call_count == 2
    
    def test_get_cloudwatch_log_permission_error(self, codebuild_runner, mock_build_responses):
        """Test CloudWatch log retrieval with permission error."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status with CloudWatch info
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_cloudwatch_only"]
        
        # Mock CloudWatch permission error
        with patch('boto3.client') as mock_boto3:
            mock_logs_client = Mock()
            mock_boto3.return_value = mock_logs_client
            
            mock_logs_client.get_log_events.side_effect = Exception("AccessDeniedException: User is not authorized")
            
            # Should raise detailed permission error
            with pytest.raises(Exception, match="CloudWatch permission denied.*logs:GetLogEvents permission"):
                codebuild_runner.get_log(build_id)
    
    def test_get_log_s3_specific_errors(self, codebuild_runner, mock_build_responses):
        """Test S3 log retrieval with specific error codes."""
        build_id = "codebuild/config0-iac:12345678-1234-1234-1234-123456789012"
        
        # Mock build status with S3 info
        codebuild_runner.codebuild_client.batch_get_builds.return_value = mock_build_responses["build_status_success"]
        
        # Test NoSuchKey error using s3_resource
        codebuild_runner.s3_resource.Object.side_effect = ClientError(
            {"Error": {"Code": "NoSuchKey", "Message": "The specified key does not exist"}}, "GetObject"
        )
        
        # When S3 fails, it falls back and returns a failure message
        log_content = codebuild_runner.get_log(build_id)
        assert "Failed to retrieve logs" in log_content
    
    def test_env_vars_to_codebuild_format(self, codebuild_runner):
        """Test environment variable formatting for CodeBuild."""
        env_vars = {
            "CMD": "echo hello",
            "AWS_ACCESS_KEY_ID": "should_be_skipped",
            "CODEBUILD_VAR": "should_be_skipped",
            "NORMAL_VAR": "should_be_included",
            "EMPTY_VAR": "",
            "None_VAR": None
        }
        
        result = codebuild_runner._env_vars_to_codebuild_format(env_vars)
        
        # Verify filtering and formatting
        assert len(result) == 2  # CMD and NORMAL_VAR
        
        cmd_var = next((env for env in result if env["name"] == "CMD"), None)
        assert cmd_var is not None
        assert cmd_var["value"] == "echo hello"
        assert cmd_var["type"] == "PLAINTEXT"
        
        normal_var = next((env for env in result if env["name"] == "NORMAL_VAR"), None)
        assert normal_var is not None
        assert normal_var["value"] == "should_be_included"
        assert normal_var["type"] == "PLAINTEXT"
    
    def test_get_codebuild_projects_success(self, codebuild_runner, mock_build_responses):
        """Test successful CodeBuild project discovery."""
        # Mock project listing
        codebuild_runner.codebuild_client.list_projects.return_value = mock_build_responses["list_projects"]
        codebuild_runner.codebuild_client.list_builds_for_project.return_value = mock_build_responses["list_builds_for_project"]
        codebuild_runner.codebuild_client.batch_get_builds.return_value = {"builds": []}
        
        # Get projects
        projects = codebuild_runner._get_codebuild_projects("config0-iac")
        
        # Verify results
        assert len(projects) == 2  # config0-iac and config0-iac-2
        assert "config0-iac" in projects
        assert "config0-iac-2" in projects
        assert "other-project" not in projects
    
    def test_get_codebuild_projects_with_queue(self, codebuild_runner, mock_build_responses):
        """Test CodeBuild project discovery with existing builds."""
        # Mock project listing with builds in progress
        codebuild_runner.codebuild_client.list_projects.return_value = mock_build_responses["list_projects"]
        codebuild_runner.codebuild_client.list_builds_for_project.return_value = {
            "ids": ["build1", "build2"]
        }
        codebuild_runner.codebuild_client.batch_get_builds.return_value = {
            "builds": [
                {"id": "build1", "buildStatus": "IN_PROGRESS"},
                {"id": "build2", "buildStatus": "SUCCEEDED"}
            ]
        }
        
        # Get projects
        projects = codebuild_runner._get_codebuild_projects("config0-iac", max_queue_size=3)
        
        # Verify results - should still be available since only 1 build is IN_PROGRESS
        assert len(projects) == 2
    
    def test_get_codebuild_projects_failure(self, codebuild_runner):
        """Test CodeBuild project discovery failure."""
        # Mock ClientError
        codebuild_runner.codebuild_client.list_projects.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied"}}, "ListProjects"
        )
        
        # Should return empty list
        projects = codebuild_runner._get_codebuild_projects("config0-iac")
        assert projects == []
    
    def test_detect_log_source(self, codebuild_runner):
        """Test log source detection."""
        # Test S3 log source
        s3_arn = "arn:aws:s3:::bucket/codebuild/logs/build.gz"
        assert codebuild_runner._detect_log_source(s3_arn) == "s3"
        
        # Test CloudWatch log source
        cw_arn = "arn:aws:logs:us-east-1:123456789012:log-group:/aws/codebuild/project"
        assert codebuild_runner._detect_log_source(cw_arn) == "cloudwatch"
        
        # Test unknown log source
        unknown_arn = "arn:aws:unknown:resource"
        assert codebuild_runner._detect_log_source(unknown_arn) == "unknown"
        
        # Test empty ARN
        assert codebuild_runner._detect_log_source("") == "unknown"
        assert codebuild_runner._detect_log_source(None) == "unknown"
