#!/usr/bin/env python

"""
Tests for PreLoadJob class functionality.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from src.jobs.pre_load import PreLoadJob
from src.database.queue import QueueDB
from src.database.events import EventsDB


class TestPreLoadJob:
    """Test cases for PreLoadJob class."""
    
    @pytest.fixture
    def pre_load_job(self):
        """Create a PreLoadJob instance for testing."""
        with patch('boto3.client'):
            return PreLoadJob(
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
    def sample_queue_job(self, sample_job_data):
        """Sample queue job record."""
        return {
            "_id": "test-run-id:1",
            "run_id": "test-run-id",
            "job_num": "1",
            "job_data": sample_job_data,
            "status": "queued",
            "pre_load_status": "pending",
            "temp_s3_location": None,
            "pre_load_error": None
        }
    
    def test_init(self, pre_load_job):
        """Test PreLoadJob initialization."""
        assert pre_load_job.aws_access_key_id == "test_access_key"
        assert pre_load_job.aws_secret_access_key == "test_secret_key"
        assert pre_load_job.aws_region == "us-east-1"
        assert pre_load_job.queue_db is not None
        assert pre_load_job.events_db is not None
        assert pre_load_job._ssm_helper is None
        assert pre_load_job._secrets_helper is None
        assert pre_load_job._encryption_helper is None
    
    def test_generate_trace_id(self, pre_load_job):
        """Test trace ID generation."""
        trace_id1 = pre_load_job.generate_trace_id()
        trace_id2 = pre_load_job.generate_trace_id()
        
        assert trace_id1 != trace_id2
        assert isinstance(trace_id1, str)
        assert len(trace_id1) == 36  # UUID length
    
    def test_log_event(self, pre_load_job):
        """Test event logging."""
        with patch.object(pre_load_job.events_db, 'log_event', return_value=True) as mock_log:
            result = pre_load_job.log_event("test-run", "test-trace", "test-event", {"key": "value"})
            
            assert result is True
            mock_log.assert_called_once_with("test-run", "test-trace", "test-event", {"key": "value"})
    
    def test_extract_ssm_parameters_success(self, pre_load_job):
        """Test successful SSM parameter extraction."""
        with patch.object(pre_load_job.ssm_helper, 'get_decoded_parameter_dict') as mock_ssm:
            mock_ssm.return_value = {"PARAM1": "value1", "PARAM2": "value2"}
            
            result = pre_load_job.extract_ssm_parameters("/test/parameters")
            
            assert result == {"PARAM1": "value1", "PARAM2": "value2"}
            mock_ssm.assert_called_once_with("/test/parameters")
    
    def test_extract_ssm_parameters_empty(self, pre_load_job):
        """Test SSM parameter extraction with empty input."""
        result = pre_load_job.extract_ssm_parameters("")
        assert result == {}
        
        result = pre_load_job.extract_ssm_parameters(None)
        assert result == {}
    
    def test_extract_ssm_parameters_failure(self, pre_load_job):
        """Test SSM parameter extraction failure."""
        with patch.object(pre_load_job.ssm_helper, 'get_decoded_parameter_dict') as mock_ssm:
            mock_ssm.side_effect = Exception("SSM error")
            
            with pytest.raises(ValueError, match="Failed to extract SSM parameters"):
                pre_load_job.extract_ssm_parameters("/test/parameters")
    
    def test_extract_secrets_manager_data_success(self, pre_load_job):
        """Test successful Secrets Manager data extraction."""
        with patch.object(pre_load_job.secrets_helper, 'get_secret') as mock_secrets:
            mock_secrets.return_value = {"SECRET1": "secret1", "SECRET2": "secret2"}
            
            result = pre_load_job.extract_secrets_manager_data("test-secret")
            
            assert result == {"SECRET1": "secret1", "SECRET2": "secret2"}
            mock_secrets.assert_called_once_with("test-secret")
    
    def test_extract_secrets_manager_data_empty(self, pre_load_job):
        """Test Secrets Manager data extraction with empty input."""
        result = pre_load_job.extract_secrets_manager_data("")
        assert result == {}
        
        result = pre_load_job.extract_secrets_manager_data(None)
        assert result == {}
    
    def test_extract_secrets_manager_data_failure(self, pre_load_job):
        """Test Secrets Manager data extraction failure."""
        with patch.object(pre_load_job.secrets_helper, 'get_secret') as mock_secrets:
            mock_secrets.side_effect = Exception("Secrets error")
            
            with pytest.raises(ValueError, match="Failed to extract secrets"):
                pre_load_job.extract_secrets_manager_data("test-secret")
    
    def test_create_encrypted_package_success(self, pre_load_job):
        """Test successful encrypted package creation."""
        with patch('src.jobs.pre_load.EncryptionHelper') as mock_encryption_class:
            mock_helper = Mock()
            mock_helper.create_encrypted_package.return_value = "encrypted_content"
            mock_encryption_class.return_value = mock_helper
            
            ssm_data = {"PARAM1": "value1"}
            secrets_data = {"SECRET1": "secret1"}
            kms_key = "test-key-id"
            
            result = pre_load_job.create_encrypted_package(ssm_data, secrets_data, kms_key)
            
            assert result == "encrypted_content"
            mock_encryption_class.assert_called_once_with(
                kms_key_id=kms_key,
                aws_access_key_id="test_access_key",
                aws_secret_access_key="test_secret_key",
                aws_region="us-east-1",
                aws_session_token=None
            )
            mock_helper.create_encrypted_package.assert_called_once_with(ssm_data, secrets_data)
    
    def test_create_encrypted_package_failure(self, pre_load_job):
        """Test encrypted package creation failure."""
        with patch('src.jobs.pre_load.EncryptionHelper') as mock_encryption_class:
            mock_helper = Mock()
            mock_helper.create_encrypted_package.side_effect = Exception("Encryption error")
            mock_encryption_class.return_value = mock_helper
            
            with pytest.raises(ValueError, match="Failed to create encrypted package"):
                pre_load_job.create_encrypted_package({}, {}, "test-key")
    
    def test_generate_temp_s3_location(self, pre_load_job):
        """Test temporary S3 location generation."""
        with patch.dict('os.environ', {'IAC_CI_TEMP_BUCKET': 'test-bucket'}):
            bucket, key = pre_load_job.generate_temp_s3_location("test-run", "1")
            
            assert bucket == "test-bucket"
            assert key.startswith("iac-ci-temp/test-run/1/")
            assert "encrypted_package.json" in key
    
    def test_generate_temp_s3_location_default_bucket(self, pre_load_job):
        """Test temporary S3 location generation with default bucket."""
        with patch.dict('os.environ', {}, clear=True):
            bucket, key = pre_load_job.generate_temp_s3_location("test-run", "1")
            
            assert bucket == "iac-ci-temp-storage"
            assert key.startswith("iac-ci-temp/test-run/1/")
    
    def test_upload_to_temp_s3_success(self, pre_load_job):
        """Test successful upload to temporary S3."""
        with patch.object(pre_load_job.s3_client, 'put_object') as mock_put, \
             patch.object(pre_load_job.s3_client, 'put_object_lifecycle_configuration') as mock_lifecycle:
            
            result = pre_load_job.upload_to_temp_s3(
                "encrypted_content", "test-bucket", "test-key"
            )
            
            assert result == "s3://test-bucket/test-key"
            mock_put.assert_called_once()
            mock_lifecycle.assert_called_once()
    
    def test_upload_to_temp_s3_failure(self, pre_load_job):
        """Test upload to temporary S3 failure."""
        with patch.object(pre_load_job.s3_client, 'put_object') as mock_put:
            mock_put.side_effect = Exception("S3 error")
            
            with pytest.raises(ValueError, match="Failed to upload to S3"):
                pre_load_job.upload_to_temp_s3("content", "bucket", "key")
    
    def test_run_success(self, pre_load_job, sample_queue_job):
        """Test successful pre-load job run."""
        with patch.object(pre_load_job.queue_db, 'get_job', return_value=sample_queue_job), \
             patch.object(pre_load_job.queue_db, 'update_pre_load_status') as mock_update, \
             patch.object(pre_load_job, 'extract_ssm_parameters', return_value={"PARAM": "value"}), \
             patch.object(pre_load_job, 'extract_secrets_manager_data', return_value={"SECRET": "secret"}), \
             patch.object(pre_load_job, 'create_encrypted_package', return_value="encrypted"), \
             patch.object(pre_load_job, 'generate_temp_s3_location', return_value=("bucket", "key")), \
             patch.object(pre_load_job, 'upload_to_temp_s3', return_value="s3://bucket/key"), \
             patch.object(pre_load_job, 'log_event') as mock_log:
            
            result = pre_load_job.run("test-run-id", "1", "src-trace")
            
            assert result == "s3://bucket/key"
            mock_update.assert_called_with("test-run-id", "1", "in_progress")
            mock_update.assert_called_with("test-run-id", "1", "completed", temp_s3_location="s3://bucket/key")
            mock_log.assert_called()
    
    def test_run_job_not_found(self, pre_load_job):
        """Test pre-load job run with job not found."""
        with patch.object(pre_load_job.queue_db, 'get_job', return_value=None), \
             patch.object(pre_load_job, 'log_event') as mock_log:
            
            with pytest.raises(ValueError, match="Job test-run:1 not found"):
                pre_load_job.run("test-run", "1", "src-trace")
    
    def test_run_missing_kms_key(self, pre_load_job):
        """Test pre-load job run with missing KMS key."""
        job_data = {"executor_type": "lambda"}  # Missing aws_kms_key
        job = {"_id": "test:1", "run_id": "test", "job_num": "1", "job_data": job_data}
        
        with patch.object(pre_load_job.queue_db, 'get_job', return_value=job), \
             patch.object(pre_load_job.queue_db, 'update_pre_load_status'), \
             patch.object(pre_load_job, 'log_event'):
            
            with pytest.raises(ValueError, match="Job missing required aws_kms_key"):
                pre_load_job.run("test", "1", "src-trace")
    
    def test_run_extraction_failure(self, pre_load_job, sample_queue_job):
        """Test pre-load job run with extraction failure."""
        with patch.object(pre_load_job.queue_db, 'get_job', return_value=sample_queue_job), \
             patch.object(pre_load_job.queue_db, 'update_pre_load_status') as mock_update, \
             patch.object(pre_load_job, 'extract_ssm_parameters', side_effect= ValueError("SSM error")), \
             patch.object(pre_load_job, 'log_event') as mock_log:
            
            with pytest.raises(ValueError, match="Pre-load processing failed"):
                pre_load_job.run("test-run-id", "1", "src-trace")
            
            # Verify error status update
            mock_update.assert_called_with("test-run-id", "1", "failed", pre_load_error=pytest.ANY)
    
    def test_process_pending_jobs_success(self, pre_load_job):
        """Test successful processing of pending jobs."""
        job1 = {"run_id": "test-run", "job_num": "1", "pre_load_status": "pending"}
        job2 = {"run_id": "test-run", "job_num": "2", "pre_load_status": "pending"}
        
        with patch.object(pre_load_job.queue_db, 'get_pending_pre_load_jobs', return_value=[job1, job2]), \
             patch.object(pre_load_job, 'run', side_effect=["s3://bucket1/key", "s3://bucket2/key"]):
            
            result = pre_load_job.process_pending_jobs()
            
            assert len(result) == 2
            assert "s3://bucket1/key" in result
            assert "s3://bucket2/key" in result
    
    def test_process_pending_jobs_specific_run(self, pre_load_job):
        """Test processing pending jobs for specific run."""
        job1 = {"run_id": "test-run", "job_num": "1", "pre_load_status": "pending"}
        job2 = {"run_id": "other-run", "job_num": "1", "pre_load_status": "pending"}
        
        with patch.object(pre_load_job.queue_db, 'get_run_jobs', return_value=[job1]), \
             patch.object(pre_load_job, 'run', return_value="s3://bucket/key"):
            
            result = pre_load_job.process_pending_jobs("test-run")
            
            assert len(result) == 1
            assert result[0] == "s3://bucket/key"
    
    def test_process_pending_jobs_with_failures(self, pre_load_job):
        """Test processing pending jobs with some failures."""
        job1 = {"run_id": "test-run", "job_num": "1", "pre_load_status": "pending"}
        job2 = {"run_id": "test-run", "job_num": "2", "pre_load_status": "pending"}
        
        with patch.object(pre_load_job.queue_db, 'get_pending_pre_load_jobs', return_value=[job1, job2]), \
             patch.object(pre_load_job, 'run', side_effect=["s3://bucket1/key", ValueError("Failed")]):
            
            result = pre_load_job.process_pending_jobs()
            
            assert len(result) == 1
            assert result[0] == "s3://bucket1/key"
    
    def test_ssm_helper_lazy_initialization(self, pre_load_job):
        """Test lazy initialization of SSMHelper."""
        assert pre_load_job._ssm_helper is None
        
        helper = pre_load_job.ssm_helper
        assert pre_load_job._ssm_helper is not None
        assert helper is pre_load_job._ssm_helper
    
    def test_secrets_helper_lazy_initialization(self, pre_load_job):
        """Test lazy initialization of SecretsManagerHelper."""
        assert pre_load_job._secrets_helper is None
        
        helper = pre_load_job.secrets_helper
        assert pre_load_job._secrets_helper is not None
        assert helper is pre_load_job._secrets_helper
    
    def test_encryption_helper_not_initialized(self, pre_load_job):
        """Test EncryptionHelper raises error when not initialized."""
        with pytest.raises(ValueError, match="EncryptionHelper not initialized"):
            _ = pre_load_job.encryption_helper
