#!/usr/bin/env python

"""
Unit tests for LambdaBucketDB storage implementation.
"""

import pytest
from unittest.mock import Mock, patch

from src.storage.lambda_bucket import LambdaBucketDB


class TestLambdaBucketDB:
    """Test cases for LambdaBucketDB class."""
    
    def test_init_with_bucket_name(self):
        """Test initialization with bucket name."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-abc123")
        
        assert lambda_bucket.bucket_name == "iac-ci-lambda-abc123"
    
    def test_init_without_bucket_name(self):
        """Test initialization without bucket name."""
        lambda_bucket = LambdaBucketDB()
        
        assert lambda_bucket.bucket_name is None
    
    def test_set_bucket_name(self):
        """Test setting bucket name."""
        lambda_bucket = LambdaBucketDB()
        lambda_bucket.set_bucket_name("iac-ci-lambda-xyz789")
        
        assert lambda_bucket.bucket_name == "iac-ci-lambda-xyz789"
    
    def test_create_lambda_bucket_default(self):
        """Test creating lambda bucket with default settings."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        lambda_bucket.create_bucket = Mock(return_value={"name": "iac-ci-lambda-test", "status": "created"})
        
        result = lambda_bucket.create_lambda_bucket()
        
        assert result["name"] == "iac-ci-lambda-test"
        assert result["status"] == "created"
        lambda_bucket.create_bucket.assert_called_once_with(
            "iac-ci-lambda-test",
            encryption=True
        )
    
    def test_create_lambda_bucket_with_prefix(self):
        """Test creating lambda bucket with custom prefix."""
        lambda_bucket = LambdaBucketDB()
        lambda_bucket.create_bucket = Mock(return_value={"name": "custom-prefix", "status": "created"})
        
        result = lambda_bucket.create_lambda_bucket(bucket_prefix="custom-prefix")
        
        assert result["name"] == "custom-prefix"
        assert result["status"] == "created"
        lambda_bucket.create_bucket.assert_called_once_with(
            "custom-prefix",
            encryption=True
        )
    
    def test_create_lambda_bucket_no_bucket_name(self):
        """Test creating lambda bucket without bucket name raises error."""
        lambda_bucket = LambdaBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be provided"):
            lambda_bucket.create_lambda_bucket()
    
    def test_upload_lambda_code_basic(self):
        """Test uploading lambda code."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        lambda_bucket.put_object = Mock(return_value=True)
        
        result = lambda_bucket.upload_lambda_code("test-function", "/path/to/code.zip")
        
        expected = {
            "function_name": "test-function",
            "object_key": "test-function/code.zip",
            "bucket": "iac-ci-lambda-test",
            "version": None,
            "success": True,
            "url": "s3://iac-ci-lambda-test/test-function/code.zip"
        }
        assert result == expected
        lambda_bucket.put_object.assert_called_once_with(
            "iac-ci-lambda-test",
            "test-function/code.zip",
            "/path/to/code.zip",
            verify=True
        )
    
    def test_upload_lambda_code_with_version(self):
        """Test uploading lambda code with version."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        lambda_bucket.put_object = Mock(return_value=True)
        
        result = lambda_bucket.upload_lambda_code("test-function", "/path/to/code.zip", version="v1.0.0")
        
        expected = {
            "function_name": "test-function",
            "object_key": "test-function/v1.0.0/code.zip",
            "bucket": "iac-ci-lambda-test",
            "version": "v1.0.0",
            "success": True,
            "url": "s3://iac-ci-lambda-test/test-function/v1.0.0/code.zip"
        }
        assert result == expected
        lambda_bucket.put_object.assert_called_once_with(
            "iac-ci-lambda-test",
            "test-function/v1.0.0/code.zip",
            "/path/to/code.zip",
            verify=True
        )
    
    def test_upload_lambda_code_no_bucket_name(self):
        """Test uploading lambda code without bucket name raises error."""
        lambda_bucket = LambdaBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            lambda_bucket.upload_lambda_code("test-function", "/path/to/code.zip")
    
    def test_download_lambda_code_basic(self):
        """Test downloading lambda code."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        lambda_bucket.get_object = Mock()
        
        result = lambda_bucket.download_lambda_code("test-function", "/path/to/download.zip")
        
        expected = {
            "function_name": "test-function",
            "object_key": "test-function/code.zip",
            "bucket": "iac-ci-lambda-test",
            "version": None,
            "dst_file": "/path/to/download.zip",
            "url": "s3://iac-ci-lambda-test/test-function/code.zip"
        }
        assert result == expected
        lambda_bucket.get_object.assert_called_once_with(
            "iac-ci-lambda-test",
            "test-function/code.zip",
            dstfile="/path/to/download.zip"
        )
    
    def test_download_lambda_code_with_version(self):
        """Test downloading lambda code with version."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        lambda_bucket.get_object = Mock()
        
        result = lambda_bucket.download_lambda_code("test-function", "/path/to/download.zip", version="v1.0.0")
        
        expected = {
            "function_name": "test-function",
            "object_key": "test-function/v1.0.0/code.zip",
            "bucket": "iac-ci-lambda-test",
            "version": "v1.0.0",
            "dst_file": "/path/to/download.zip",
            "url": "s3://iac-ci-lambda-test/test-function/v1.0.0/code.zip"
        }
        assert result == expected
        lambda_bucket.get_object.assert_called_once_with(
            "iac-ci-lambda-test",
            "test-function/v1.0.0/code.zip",
            dstfile="/path/to/download.zip"
        )
    
    def test_download_lambda_code_no_bucket_name(self):
        """Test downloading lambda code without bucket name raises error."""
        lambda_bucket = LambdaBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            lambda_bucket.download_lambda_code("test-function", "/path/to/download.zip")
    
    def test_list_lambda_functions(self):
        """Test listing lambda functions."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        
        # Mock objects list
        mock_objects = [
            {"key": "func1/code.zip", "size": 1024, "last_modified": "2023-01-01", "storage_class": "STANDARD"},
            {"key": "func1/v1.0.0/code.zip", "size": 2048, "last_modified": "2023-01-02", "storage_class": "STANDARD"},
            {"key": "func2/code.zip", "size": 1536, "last_modified": "2023-01-03", "storage_class": "STANDARD"},
            {"key": "func2/v2.0.0/code.zip", "size": 2560, "last_modified": "2023-01-04", "storage_class": "STANDARD"}
        ]
        lambda_bucket.list_objects = Mock(return_value=mock_objects)
        
        result = lambda_bucket.list_lambda_functions()
        
        assert len(result) == 2  # Two functions
        
        # Check first function
        func1 = next(f for f in result if f["function_name"] == "func1")
        assert func1["function_name"] == "func1"
        assert len(func1["versions"]) == 2
        assert func1["latest_size"] == 2048  # Latest version size
        
        # Check second function
        func2 = next(f for f in result if f["function_name"] == "func2")
        assert func2["function_name"] == "func2"
        assert len(func2["versions"]) == 2
        assert func2["latest_size"] == 2560  # Latest version size
    
    def test_list_lambda_functions_with_prefix(self):
        """Test listing lambda functions with prefix."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        lambda_bucket.list_objects = Mock(return_value=[])
        
        lambda_bucket.list_lambda_functions(prefix="test-")
        
        lambda_bucket.list_objects.assert_called_once_with("iac-ci-lambda-test", "test-")
    
    def test_list_lambda_functions_no_bucket_name(self):
        """Test listing lambda functions without bucket name raises error."""
        lambda_bucket = LambdaBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            lambda_bucket.list_lambda_functions()
    
    def test_delete_lambda_function_all_versions(self):
        """Test deleting lambda function (all versions)."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        
        # Mock objects list
        mock_objects = [
            {"key": "test-func/code.zip", "size": 1024, "last_modified": "2023-01-01", "storage_class": "STANDARD"},
            {"key": "test-func/v1.0.0/code.zip", "size": 2048, "last_modified": "2023-01-02", "storage_class": "STANDARD"}
        ]
        lambda_bucket.list_objects = Mock(return_value=mock_objects)
        lambda_bucket.delete_object = Mock()
        
        result = lambda_bucket.delete_lambda_function("test-func")
        
        expected = {
            "function_name": "test-func",
            "version": None,
            "deleted_objects": ["test-func/code.zip", "test-func/v1.0.0/code.zip"],
            "bucket": "iac-ci-lambda-test"
        }
        assert result == expected
        assert lambda_bucket.delete_object.call_count == 2
    
    def test_delete_lambda_function_specific_version(self):
        """Test deleting lambda function (specific version)."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        lambda_bucket.object_exists = Mock(return_value=True)
        lambda_bucket.delete_object = Mock()
        
        result = lambda_bucket.delete_lambda_function("test-func", version="v1.0.0")
        
        expected = {
            "function_name": "test-func",
            "version": "v1.0.0",
            "deleted_objects": ["test-func/v1.0.0/code.zip"],
            "bucket": "iac-ci-lambda-test"
        }
        assert result == expected
        lambda_bucket.object_exists.assert_called_once_with("iac-ci-lambda-test", "test-func/v1.0.0/code.zip")
        lambda_bucket.delete_object.assert_called_once_with("iac-ci-lambda-test", "test-func/v1.0.0/code.zip")
    
    def test_delete_lambda_function_version_not_exists(self):
        """Test deleting lambda function version that doesn't exist."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        lambda_bucket.object_exists = Mock(return_value=False)
        lambda_bucket.delete_object = Mock()
        
        result = lambda_bucket.delete_lambda_function("test-func", version="v1.0.0")
        
        expected = {
            "function_name": "test-func",
            "version": "v1.0.0",
            "deleted_objects": [],
            "bucket": "iac-ci-lambda-test"
        }
        assert result == expected
        lambda_bucket.object_exists.assert_called_once_with("iac-ci-lambda-test", "test-func/v1.0.0/code.zip")
        lambda_bucket.delete_object.assert_not_called()
    
    def test_get_lambda_info_found(self):
        """Test getting lambda function info when found."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        
        # Mock function list
        mock_functions = [
            {
                "function_name": "test-func",
                "versions": [{"version": "latest", "size": 1024}],
                "latest_size": 1024,
                "latest_modified": "2023-01-01"
            }
        ]
        lambda_bucket.list_lambda_functions = Mock(return_value=mock_functions)
        
        result = lambda_bucket.get_lambda_info("test-func")
        
        assert result["function_name"] == "test-func"
        assert len(result["versions"]) == 1
    
    def test_get_lambda_info_not_found(self):
        """Test getting lambda function info when not found."""
        lambda_bucket = LambdaBucketDB(bucket_name="iac-ci-lambda-test")
        lambda_bucket.list_lambda_functions = Mock(return_value=[])
        
        result = lambda_bucket.get_lambda_info("test-func")
        
        expected = {
            "function_name": "test-func",
            "found": False,
            "message": "Function not found in bucket"
        }
        assert result == expected
    
    def test_get_lambda_info_no_bucket_name(self):
        """Test getting lambda info without bucket name raises error."""
        lambda_bucket = LambdaBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            lambda_bucket.get_lambda_info("test-func")
