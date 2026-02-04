#!/usr/bin/env python

"""
Unit tests for S3Base storage implementation.
"""

import pytest
from unittest.mock import Mock, patch
from botocore.errorfactory import ClientError

from src.storage.s3_base import S3Base, StorageError


class TestS3Base:
    """Test cases for S3Base class."""
    
    def test_init_with_credentials(self):
        """Test initialization with provided credentials."""
        s3 = S3Base(
            aws_access_key_id="test_key",
            aws_secret_access_key="test_secret",
            aws_region="us-west-2",
            aws_session_token="test_token"
        )
        
        assert s3.aws_access_key_id == "test_key"
        assert s3.aws_secret_access_key == "test_secret"
        assert s3.aws_region == "us-west-2"
        assert s3.aws_session_token == "test_token"
        assert s3.wait_int == 3
        assert s3.total_retries == 20
    
    def test_init_with_env_vars(self, monkeypatch):
        """Test initialization with environment variables."""
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", "env_key")
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "env_secret")
        monkeypatch.setenv("AWS_SESSION_TOKEN", "env_token")
        monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-1")
        
        s3 = S3Base()
        
        assert s3.aws_access_key_id == "env_key"
        assert s3.aws_secret_access_key == "env_secret"
        assert s3.aws_region == "eu-west-1"
        assert s3.aws_session_token == "env_token"
    
    def test_init_defaults(self, monkeypatch):
        """Test initialization with default values."""
        monkeypatch.delenv("AWS_DEFAULT_REGION", raising=False)
        monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
        monkeypatch.delenv("AWS_SECRET_ACCESS_KEY", raising=False)
        
        s3 = S3Base()
        
        assert s3.aws_access_key_id is None
        assert s3.aws_secret_access_key is None
        assert s3.aws_region == "us-east-1"  # Default region
        assert s3.aws_session_token is None
    
    @patch('src.storage.s3_base.boto3')
    def test_init_with_credentials_creates_boto3_clients(self, mock_boto3):
        """Test that boto3 clients are created with credentials."""
        mock_client = Mock()
        mock_resource = Mock()
        mock_boto3.client.return_value = mock_client
        mock_boto3.resource.return_value = mock_resource
        
        S3Base(
            aws_access_key_id="test_key",
            aws_secret_access_key="test_secret",
            aws_region="us-west-2"
        )
        
        mock_boto3.client.assert_called_once_with(
            's3',
            aws_access_key_id="test_key",
            aws_secret_access_key="test_secret",
            aws_session_token=None,
            region_name="us-west-2"
        )
        
        mock_boto3.resource.assert_called_once_with(
            's3',
            aws_access_key_id="test_key",
            aws_secret_access_key="test_secret",
            aws_session_token=None,
            region_name="us-west-2"
        )
    
    def test_is_retryable_error(self):
        """Test retryable error classification."""
        s3 = S3Base()
        
        # Test retryable errors
        retryable_errors = [
            'ProvisionedThroughputExceededException',
            'ThrottlingException',
            'SlowDown',
            'RequestTimeout',
            'ServiceUnavailable'
        ]
        
        for error_code in retryable_errors:
            error = Mock()
            error.response = {'Error': {'Code': error_code}}
            assert s3._is_retryable_error(error) is True
        
        # Test non-retryable errors
        non_retryable_errors = [
            'NoSuchBucket',
            'AccessDenied',
            'InvalidBucketName'
        ]
        
        for error_code in non_retryable_errors:
            error = Mock()
            error.response = {'Error': {'Code': error_code}}
            assert s3._is_retryable_error(error) is False
    
    def test_retry_operation_success(self):
        """Test retry operation succeeds on first try."""
        s3 = S3Base()
        mock_func = Mock(return_value="success")
        
        result = s3._retry_operation(mock_func, "arg1", kwarg1="value1")
        
        assert result == "success"
        mock_func.assert_called_once_with("arg1", kwarg1="value1")
    
    def test_retry_operation_retryable_error_then_success(self):
        """Test retry operation succeeds after retryable error."""
        s3 = S3Base()
        s3.wait_int = 0  # No delay for testing
        s3.total_retries = 3
        
        # Create a retryable error
        retryable_error = Mock()
        retryable_error.response = {'Error': {'Code': 'ThrottlingException'}}
        
        # First call fails, second succeeds
        mock_func = Mock(side_effect=[retryable_error, "success"])
        
        with patch.object(s3, '_is_retryable_error', return_value=True):
            with patch('time.sleep'):  # Mock sleep to speed up test
                result = s3._retry_operation(mock_func, "arg1")
        
        assert result == "success"
        assert mock_func.call_count == 2
    
    def test_retry_operation_non_retryable_error(self):
        """Test retry operation fails immediately on non-retryable error."""
        s3 = S3Base()
        s3.total_retries = 3
        
        # Create a non-retryable error
        non_retryable_error = Mock()
        non_retryable_error.response = {'Error': {'Code': 'NoSuchBucket'}}
        
        mock_func = Mock(side_effect=non_retryable_error)
        
        with patch.object(s3, '_is_retryable_error', return_value=False):
            with pytest.raises(StorageError, match="Operation failed"):
                s3._retry_operation(mock_func, "arg1")
        
        # Should only be called once (no retries for non-retryable)
        assert mock_func.call_count == 1
    
    def test_retry_operation_max_retries_exceeded(self):
        """Test retry operation fails after max retries."""
        s3 = S3Base()
        s3.wait_int = 0  # No delay for testing
        s3.total_retries = 3
        
        # Create a retryable error that persists
        retryable_error = Mock()
        retryable_error.response = {'Error': {'Code': 'ThrottlingException'}}
        
        mock_func = Mock(side_effect=retryable_error)
        
        with patch.object(s3, '_is_retryable_error', return_value=True):
            with patch('time.sleep'):  # Mock sleep to speed up test
                with pytest.raises(StorageError, match="Operation failed after"):
                    s3._retry_operation(mock_func, "arg1")
        
        # Should be called total_retries times
        assert mock_func.call_count == s3.total_retries
    
    def test_bucket_exists_true(self):
        """Test bucket exists returns True."""
        s3 = S3Base()
        mock_bucket = Mock()
        mock_bucket.creation_date = "2023-01-01"
        s3.resource = Mock()
        s3.resource.Bucket.return_value = mock_bucket
        
        result = s3.bucket_exists("test-bucket")
        
        assert result is True
        s3.resource.Bucket.assert_called_once_with("test-bucket")
    
    def test_bucket_exists_false(self):
        """Test bucket exists returns False."""
        s3 = S3Base()
        mock_bucket = Mock()
        mock_bucket.creation_date = None
        s3.resource = Mock()
        s3.resource.Bucket.return_value = mock_bucket
        
        result = s3.bucket_exists("test-bucket")
        
        assert result is False
        s3.resource.Bucket.assert_called_once_with("test-bucket")
    
    def test_create_bucket_basic(self):
        """Test basic bucket creation."""
        s3 = S3Base()
        s3.bucket_exists = Mock(return_value=False)
        s3._retry_operation = Mock()
        s3.enable_bucket_encryption = Mock()
        s3.set_bucket_lifecycle = Mock()
        
        result = s3.create_bucket("test-bucket")
        
        expected = {"name": "test-bucket", "status": "created"}
        assert result == expected
        s3._retry_operation.assert_called_once_with(s3.client.create_bucket, Bucket="test-bucket")
    
    def test_create_bucket_with_encryption(self):
        """Test bucket creation with encryption."""
        s3 = S3Base()
        s3.bucket_exists = Mock(return_value=False)
        s3._retry_operation = Mock()
        s3.enable_bucket_encryption = Mock()
        s3.set_bucket_lifecycle = Mock()
        
        result = s3.create_bucket("test-bucket", encryption=True)
        
        expected = {"name": "test-bucket", "status": "created", "encryption": True}
        assert result == expected
        s3.enable_bucket_encryption.assert_called_once_with("test-bucket")
    
    def test_create_bucket_with_lifecycle(self):
        """Test bucket creation with lifecycle policy."""
        s3 = S3Base()
        s3.bucket_exists = Mock(return_value=False)
        s3._retry_operation = Mock()
        s3.enable_bucket_encryption = Mock()
        s3.set_bucket_lifecycle = Mock()
        
        result = s3.create_bucket("test-bucket", expire_days=7)
        
        expected = {"name": "test-bucket", "status": "created", "expire_days": 7}
        assert result == expected
        s3.set_bucket_lifecycle.assert_called_once_with("test-bucket", 7)
    
    def test_create_bucket_clobber_existing(self):
        """Test bucket creation with clobber."""
        s3 = S3Base()
        s3.bucket_exists = Mock(return_value=True)
        s3.destroy_bucket = Mock()
        s3._retry_operation = Mock()
        s3.enable_bucket_encryption = Mock()
        s3.set_bucket_lifecycle = Mock()
        
        result = s3.create_bucket("test-bucket", clobber=True)
        
        s3.destroy_bucket.assert_called_once_with("test-bucket", force=True)
        s3._retry_operation.assert_called_once_with(s3.client.create_bucket, Bucket="test-bucket")
    
    def test_create_bucket_exists_no_clobber(self):
        """Test bucket creation when bucket exists and no clobber."""
        s3 = S3Base()
        s3.bucket_exists = Mock(return_value=True)
        
        result = s3.create_bucket("test-bucket", clobber=False)
        
        expected = {"name": "test-bucket", "status": "exists"}
        assert result == expected
    
    def test_destroy_bucket_force(self):
        """Test bucket destruction with force."""
        s3 = S3Base()
        s3.bucket_exists = Mock(return_value=True)
        mock_bucket = Mock()
        mock_bucket.objects.all.return_value.delete.return_value = None
        s3.resource = Mock()
        s3.resource.Bucket.return_value = mock_bucket
        s3._retry_operation = Mock()
        
        result = s3.destroy_bucket("test-bucket", force=True)
        
        assert result is True
        mock_bucket.objects.all.return_value.delete.assert_called_once()
        s3._retry_operation.assert_called_once_with(s3.client.delete_bucket, Bucket="test-bucket")
    
    def test_destroy_bucket_not_exists(self):
        """Test bucket destruction when bucket doesn't exist."""
        s3 = S3Base()
        s3.bucket_exists = Mock(return_value=False)
        
        result = s3.destroy_bucket("test-bucket")
        
        assert result is True
    
    def test_list_buckets(self):
        """Test listing buckets."""
        s3 = S3Base()
        mock_response = {
            'Buckets': [
                {'Name': 'bucket1'},
                {'Name': 'bucket2'},
                {'Name': 'bucket3'}
            ]
        }
        s3._retry_operation = Mock(return_value=mock_response)
        
        result = s3.list_buckets()
        
        expected = ['bucket1', 'bucket2', 'bucket3']
        assert result == expected
        s3._retry_operation.assert_called_once_with(s3.client.list_buckets)
    
    def test_object_exists(self):
        """Test object existence check."""
        s3 = S3Base()
        s3._retry_operation = Mock()
        
        result = s3.object_exists("test-bucket", "test-key")
        
        assert result is True
        s3._retry_operation.assert_called_once_with(
            s3.client.head_object,
            Bucket="test-bucket",
            Key="test-key"
        )
    
    def test_put_object_from_file(self):
        """Test putting object from file."""
        s3 = S3Base()
        s3._retry_operation = Mock()
        s3.object_exists = Mock(return_value=True)
        
        with patch('os.path.exists', return_value=True):
            result = s3.put_object("test-bucket", "test-key", "/path/to/file.txt")
        
        assert result is True
        s3._retry_operation.assert_called_once_with(
            s3.client.upload_file,
            "/path/to/file.txt", "test-bucket", "test-key"
        )
    
    def test_put_object_from_content(self):
        """Test putting object from content."""
        s3 = S3Base()
        s3._retry_operation = Mock()
        s3.object_exists = Mock(return_value=True)
        
        result = s3.put_object("test-bucket", "test-key", "file content")
        
        assert result is True
        s3._retry_operation.assert_called_once_with(
            s3.client.put_object,
            Bucket="test-bucket",
            Key="test-key",
            Body="file content"
        )
    
    def test_put_object_public(self):
        """Test putting object with public ACL."""
        s3 = S3Base()
        s3._retry_operation = Mock()
        s3.object_exists = Mock(return_value=True)
        
        result = s3.put_object("test-bucket", "test-key", "content", public=True)
        
        assert result is True
        s3._retry_operation.assert_called_once_with(
            s3.client.put_object,
            Bucket="test-bucket",
            Key="test-key",
            Body="content",
            ACL='public-read'
        )
    
    def test_put_object_verify(self):
        """Test putting object with verification."""
        s3 = S3Base()
        s3._retry_operation = Mock()
        s3.object_exists = Mock(return_value=True)
        
        result = s3.put_object("test-bucket", "test-key", "content", verify=True)
        
        assert result is True
        s3.object_exists.assert_called_once_with("test-bucket", "test-key")
    
    def test_get_object_to_file(self):
        """Test getting object to file."""
        s3 = S3Base()
        s3._retry_operation = Mock()
        
        result = s3.get_object("test-bucket", "test-key", dstfile="/path/to/output.txt")
        
        assert result == "/path/to/output.txt"
        s3._retry_operation.assert_called_once_with(
            s3.client.download_file,
            "test-bucket", "test-key", "/path/to/output.txt"
        )
    
    def test_get_object_content(self):
        """Test getting object content."""
        s3 = S3Base()
        mock_body = Mock()
        mock_body.read.return_value = b"file content"
        mock_obj = Mock()
        mock_obj.get.return_value = {'Body': mock_body}
        s3.resource = Mock()
        s3.resource.Object.return_value = mock_obj
        
        result = s3.get_object("test-bucket", "test-key")
        
        assert result == b"file content"
        s3.resource.Object.assert_called_once_with("test-bucket", "test-key")
    
    def test_delete_object(self):
        """Test deleting object."""
        s3 = S3Base()
        mock_obj = Mock()
        s3.resource = Mock()
        s3.resource.Object.return_value = mock_obj
        s3._retry_operation = Mock()
        
        result = s3.delete_object("test-bucket", "test-key")
        
        assert result is True
        s3.resource.Object.assert_called_once_with("test-bucket", "test-key")
        s3._retry_operation.assert_called_once_with(mock_obj.delete)
    
    def test_list_objects(self):
        """Test listing objects."""
        s3 = S3Base()
        mock_obj1 = Mock()
        mock_obj1.key = "file1.txt"
        mock_obj1.size = 1024
        mock_obj1.last_modified = "2023-01-01"
        mock_obj1.storage_class = "STANDARD"
        
        mock_obj2 = Mock()
        mock_obj2.key = "file2.txt"
        mock_obj2.size = 2048
        mock_obj2.last_modified = "2023-01-02"
        mock_obj2.storage_class = "STANDARD"
        
        mock_bucket = Mock()
        mock_bucket.objects.all.return_value = [mock_obj1, mock_obj2]
        s3.resource = Mock()
        s3.resource.Bucket.return_value = mock_bucket
        
        result = s3.list_objects("test-bucket")
        
        expected = [
            {
                "key": "file1.txt",
                "size": 1024,
                "last_modified": "2023-01-01",
                "storage_class": "STANDARD"
            },
            {
                "key": "file2.txt",
                "size": 2048,
                "last_modified": "2023-01-02",
                "storage_class": "STANDARD"
            }
        ]
        assert result == expected
    
    def test_list_objects_with_prefix(self):
        """Test listing objects with prefix."""
        s3 = S3Base()
        mock_bucket = Mock()
        mock_objects = Mock()
        mock_objects.__iter__ = Mock(return_value=iter([]))  # Make it iterable
        mock_bucket.objects.filter.return_value = mock_objects
        s3.resource = Mock()
        s3.resource.Bucket.return_value = mock_bucket
        
        result = s3.list_objects("test-bucket", prefix="logs/")
        
        assert result == []  # Should return empty list
        mock_bucket.objects.filter.assert_called_once_with(Prefix="logs/")
    
    def test_get_object_url(self):
        """Test getting object URL."""
        s3 = S3Base()
        
        result = s3.get_object_url("test-bucket", "test-key")
        
        expected = "s3://test-bucket/test-key"
        assert result == expected
    
    def test_enable_bucket_encryption(self):
        """Test enabling bucket encryption."""
        s3 = S3Base()
        s3._retry_operation = Mock()
        
        result = s3.enable_bucket_encryption("test-bucket")
        
        assert result is True
        s3._retry_operation.assert_called_once()
        
        # Check the call arguments
        call_args = s3._retry_operation.call_args
        assert call_args[0][0] == s3.client.put_bucket_encryption
        assert call_args[1]["Bucket"] == "test-bucket"
        assert "ServerSideEncryptionConfiguration" in call_args[1]
    
    def test_set_bucket_lifecycle(self):
        """Test setting bucket lifecycle."""
        s3 = S3Base()
        s3._retry_operation = Mock()
        
        result = s3.set_bucket_lifecycle("test-bucket", 7)
        
        assert result is True
        s3._retry_operation.assert_called_once()
        
        # Check the call arguments
        call_args = s3._retry_operation.call_args
        assert call_args[0][0] == s3.client.put_bucket_lifecycle_configuration
        assert call_args[1]["Bucket"] == "test-bucket"
        assert "LifecycleConfiguration" in call_args[1]
    
    def test_copy_object(self):
        """Test copying object."""
        s3 = S3Base()
        mock_obj = Mock()
        s3.resource = Mock()
        s3.resource.Object.return_value = mock_obj
        s3._retry_operation = Mock()
        
        result = s3.copy_object("src-bucket", "src-key", "dst-bucket", "dst-key")
        
        assert result is True
        s3.resource.Object.assert_called_once_with("dst-bucket", "dst-key")
        s3._retry_operation.assert_called_once_with(mock_obj.copy, {'Bucket': 'src-bucket', 'Key': 'src-key'})
