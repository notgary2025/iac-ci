#!/usr/bin/env python

"""
Unit tests for TmpBucketDB storage implementation.
"""

import pytest
from unittest.mock import Mock, patch

from src.storage.tmp_bucket import TmpBucketDB


class TestTmpBucketDB:
    """Test cases for TmpBucketDB class."""
    
    def test_init_with_bucket_name(self):
        """Test initialization with bucket name."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-abc123")
        
        assert tmp_bucket.bucket_name == "iac-ci-tmp-abc123"
    
    def test_init_without_bucket_name(self):
        """Test initialization without bucket name."""
        tmp_bucket = TmpBucketDB()
        
        assert tmp_bucket.bucket_name is None
    
    def test_set_bucket_name(self):
        """Test setting bucket name."""
        tmp_bucket = TmpBucketDB()
        tmp_bucket.set_bucket_name("iac-ci-tmp-xyz789")
        
        assert tmp_bucket.bucket_name == "iac-ci-tmp-xyz789"
    
    def test_create_tmp_bucket_default(self):
        """Test creating temporary bucket with default settings."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        tmp_bucket.create_bucket = Mock(return_value={"name": "iac-ci-tmp-test", "status": "created"})
        
        result = tmp_bucket.create_tmp_bucket()
        
        assert result["name"] == "iac-ci-tmp-test"
        assert result["status"] == "created"
        tmp_bucket.create_bucket.assert_called_once_with(
            "iac-ci-tmp-test",
            encryption=True,
            expire_days=1
        )
    
    def test_create_tmp_bucket_with_prefix(self):
        """Test creating temporary bucket with custom prefix."""
        tmp_bucket = TmpBucketDB()
        tmp_bucket.create_bucket = Mock(return_value={"name": "custom-prefix", "status": "created"})
        
        result = tmp_bucket.create_tmp_bucket(bucket_prefix="custom-prefix")
        
        assert result["name"] == "custom-prefix"
        assert result["status"] == "created"
        tmp_bucket.create_bucket.assert_called_once_with(
            "custom-prefix",
            encryption=True,
            expire_days=1
        )
    
    def test_create_tmp_bucket_no_bucket_name(self):
        """Test creating temporary bucket without bucket name raises error."""
        tmp_bucket = TmpBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be provided"):
            tmp_bucket.create_tmp_bucket()
    
    def test_store_temp_file(self):
        """Test storing a temporary file."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        tmp_bucket.put_object = Mock(return_value=True)
        
        with patch('src.storage.tmp_bucket.datetime') as mock_datetime:
            mock_datetime.utcnow.return_value.isoformat.return_value = "2023-01-01T12:00:00"
            
            result = tmp_bucket.store_temp_file("run-123", "logs", "/path/to/logs.txt")
        
        expected = {
            "run_id": "run-123",
            "file_type": "logs",
            "object_key": "temp/run-123/logs/2023-01-01T12:00:00_logs.txt",
            "bucket": "iac-ci-tmp-test",
            "filename": "logs.txt",
            "timestamp": "2023-01-01T12:00:00",
            "success": True,
            "url": "s3://iac-ci-tmp-test/temp/run-123/logs/2023-01-01T12:00:00_logs.txt"
        }
        assert result == expected
        tmp_bucket.put_object.assert_called_once_with(
            "iac-ci-tmp-test",
            "temp/run-123/logs/2023-01-01T12:00:00_logs.txt",
            "/path/to/logs.txt",
            verify=True
        )
    
    def test_store_temp_file_no_bucket_name(self):
        """Test storing temporary file without bucket name raises error."""
        tmp_bucket = TmpBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            tmp_bucket.store_temp_file("run-123", "logs", "/path/to/logs.txt")
    
    def test_retrieve_temp_file(self):
        """Test retrieving a temporary file."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        
        # Mock temp files list
        mock_temp_files = [
            {
                "object_key": "temp/run-123/logs/2023-01-01T12:00:00_logs.txt",
                "filename": "logs.txt",
                "run_id": "run-123",
                "file_type": "logs"
            }
        ]
        tmp_bucket.list_temp_files = Mock(return_value=mock_temp_files)
        tmp_bucket.get_object = Mock()
        
        result = tmp_bucket.retrieve_temp_file("run-123", "logs", "logs.txt", "/path/to/output.txt")
        
        expected = {
            "run_id": "run-123",
            "file_type": "logs",
            "filename": "logs.txt",
            "object_key": "temp/run-123/logs/2023-01-01T12:00:00_logs.txt",
            "bucket": "iac-ci-tmp-test",
            "dst_file": "/path/to/output.txt",
            "url": "s3://iac-ci-tmp-test/temp/run-123/logs/2023-01-01T12:00:00_logs.txt"
        }
        assert result == expected
        tmp_bucket.get_object.assert_called_once_with(
            "iac-ci-tmp-test",
            "temp/run-123/logs/2023-01-01T12:00:00_logs.txt",
            dstfile="/path/to/output.txt"
        )
    
    def test_retrieve_temp_file_not_found(self):
        """Test retrieving temporary file that doesn't exist."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        tmp_bucket.list_temp_files = Mock(return_value=[])
        
        with pytest.raises(ValueError, match="File logs.txt not found for run run-123 and type logs"):
            tmp_bucket.retrieve_temp_file("run-123", "logs", "logs.txt", "/path/to/output.txt")
    
    def test_retrieve_temp_file_no_bucket_name(self):
        """Test retrieving temporary file without bucket name raises error."""
        tmp_bucket = TmpBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            tmp_bucket.retrieve_temp_file("run-123", "logs", "logs.txt", "/path/to/output.txt")
    
    def test_list_temp_files_all(self):
        """Test listing all temporary files."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        
        # Mock objects list
        mock_objects = [
            {"key": "temp/run-123/logs/2023-01-01T12:00:00_logs.txt", "size": 1024, "last_modified": "2023-01-01", "storage_class": "STANDARD"},
            {"key": "temp/run-123/build/2023-01-01T13:00:00_build.zip", "size": 2048, "last_modified": "2023-01-01", "storage_class": "STANDARD"},
            {"key": "temp/run-456/logs/2023-01-02T12:00:00_logs.txt", "size": 1536, "last_modified": "2023-01-02", "storage_class": "STANDARD"}
        ]
        tmp_bucket.list_objects = Mock(return_value=mock_objects)
        
        result = tmp_bucket.list_temp_files()
        
        assert len(result) == 3
        
        # Check first temp file (should be sorted by timestamp, newest first)
        temp_file1 = result[0]
        assert temp_file1["run_id"] == "run-123"
        assert temp_file1["file_type"] == "build"
        assert temp_file1["filename"] == "build.zip"
        assert temp_file1["timestamp"] == "2023-01-01T13:00:00"
    
    def test_list_temp_files_filtered_by_run_id(self):
        """Test listing temporary files filtered by run ID."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        tmp_bucket.list_objects = Mock(return_value=[])
        
        tmp_bucket.list_temp_files(run_id="run-123")
        
        tmp_bucket.list_objects.assert_called_once_with("iac-ci-tmp-test", "temp/run-123")
    
    def test_list_temp_files_filtered_by_type(self):
        """Test listing temporary files filtered by file type."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        tmp_bucket.list_objects = Mock(return_value=[])
        
        tmp_bucket.list_temp_files(file_type="logs")
        
        tmp_bucket.list_objects.assert_called_once_with("iac-ci-tmp-test", "temp/logs")
    
    def test_list_temp_files_filtered_by_both(self):
        """Test listing temporary files filtered by run ID and type."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        tmp_bucket.list_objects = Mock(return_value=[])
        
        tmp_bucket.list_temp_files(run_id="run-123", file_type="logs")
        
        tmp_bucket.list_objects.assert_called_once_with("iac-ci-tmp-test", "temp/run-123/logs")
    
    def test_list_temp_files_no_bucket_name(self):
        """Test listing temporary files without bucket name raises error."""
        tmp_bucket = TmpBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            tmp_bucket.list_temp_files()
    
    def test_cleanup_temp_files(self):
        """Test cleaning up temporary files older than specified hours."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        
        # Mock old temp files
        mock_temp_files = [
            {
                "object_key": "temp/run-123/logs/2023-01-01T12:00:00_logs.txt",
                "timestamp": "2023-01-01T12:00:00",
                "run_id": "run-123",
                "file_type": "logs"
            }
        ]
        tmp_bucket.list_temp_files = Mock(return_value=mock_temp_files)
        tmp_bucket.delete_object = Mock()
        
        with patch('src.storage.tmp_bucket.datetime') as mock_datetime:
            # Mock current time as 2023-01-02 (24 hours later)
            mock_datetime.utcnow.return_value = Mock()
            mock_datetime.timedelta = Mock()
            mock_datetime.datetime.utcnow.return_value = Mock()
            
            result = tmp_bucket.cleanup_temp_files(older_than_hours=24)
        
        expected = {
            "run_id": None,
            "file_type": None,
            "older_than_hours": 24,
            "deleted_objects": ["temp/run-123/logs/2023-01-01T12:00:00_logs.txt"],
            "deleted_count": 1,
            "bucket": "iac-ci-tmp-test"
        }
        assert result == expected
        tmp_bucket.delete_object.assert_called_once_with("iac-ci-tmp-test", "temp/run-123/logs/2023-01-01T12:00:00_logs.txt")
    
    def test_cleanup_temp_files_filtered(self):
        """Test cleaning up temporary files with filters."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        tmp_bucket.list_temp_files = Mock(return_value=[])
        tmp_bucket.delete_object = Mock()
        
        result = tmp_bucket.cleanup_temp_files(run_id="run-123", older_than_hours=12)
        
        expected = {
            "run_id": "run-123",
            "file_type": None,
            "older_than_hours": 12,
            "deleted_objects": [],
            "deleted_count": 0,
            "bucket": "iac-ci-tmp-test"
        }
        assert result == expected
        tmp_bucket.list_temp_files.assert_called_once_with("run-123", None)
    
    def test_cleanup_temp_files_no_bucket_name(self):
        """Test cleaning up temporary files without bucket name raises error."""
        tmp_bucket = TmpBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            tmp_bucket.cleanup_temp_files()
    
    def test_delete_temp_files(self):
        """Test deleting temporary files."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        
        # Mock temp files
        mock_temp_files = [
            {"object_key": "temp/run-123/logs/2023-01-01T12:00:00_logs.txt"},
            {"object_key": "temp/run-123/build/2023-01-01T13:00:00_build.zip"}
        ]
        tmp_bucket.list_temp_files = Mock(return_value=mock_temp_files)
        tmp_bucket.delete_object = Mock()
        
        result = tmp_bucket.delete_temp_files()
        
        expected = {
            "run_id": None,
            "file_type": None,
            "deleted_objects": ["temp/run-123/logs/2023-01-01T12:00:00_logs.txt", "temp/run-123/build/2023-01-01T13:00:00_build.zip"],
            "deleted_count": 2,
            "bucket": "iac-ci-tmp-test"
        }
        assert result == expected
        assert tmp_bucket.delete_object.call_count == 2
    
    def test_delete_temp_files_filtered(self):
        """Test deleting temporary files with filters."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        tmp_bucket.list_temp_files = Mock(return_value=[])
        tmp_bucket.delete_object = Mock()
        
        result = tmp_bucket.delete_temp_files(run_id="run-123", file_type="logs")
        
        expected = {
            "run_id": "run-123",
            "file_type": "logs",
            "deleted_objects": [],
            "deleted_count": 0,
            "bucket": "iac-ci-tmp-test"
        }
        assert result == expected
        tmp_bucket.list_temp_files.assert_called_once_with("run-123", "logs")
    
    def test_delete_temp_files_no_bucket_name(self):
        """Test deleting temporary files without bucket name raises error."""
        tmp_bucket = TmpBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            tmp_bucket.delete_temp_files()
    
    def test_get_bucket_stats(self):
        """Test getting bucket statistics."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        
        # Mock objects list
        mock_objects = [
            {"key": "temp/run-123/logs/2023-01-01T12:00:00_logs.txt", "size": 1024, "last_modified": "2023-01-01", "storage_class": "STANDARD"},
            {"key": "temp/run-123/build/2023-01-01T13:00:00_build.zip", "size": 2048, "last_modified": "2023-01-01", "storage_class": "STANDARD"},
            {"key": "temp/run-456/logs/2023-01-02T12:00:00_logs.txt", "size": 1536, "last_modified": "2023-01-02", "storage_class": "STANDARD"}
        ]
        tmp_bucket.list_objects = Mock(return_value=mock_objects)
        
        result = tmp_bucket.get_bucket_stats()
        
        expected = {
            "bucket": "iac-ci-tmp-test",
            "total_objects": 3,
            "total_size": 4608,  # 1024 + 2048 + 1536
            "unique_runs": 2,
            "file_types": {"logs": 2, "build": 1},
            "run_ids": ["run-123", "run-456"]
        }
        assert result == expected
    
    def test_get_bucket_stats_no_bucket_name(self):
        """Test getting bucket stats without bucket name raises error."""
        tmp_bucket = TmpBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            tmp_bucket.get_bucket_stats()
    
    def test_copy_to_stateful(self):
        """Test copying temporary file to stateful bucket."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        
        # Mock source file
        mock_temp_files = [
            {
                "object_key": "temp/run-123/logs/2023-01-01T12:00:00_logs.txt",
                "filename": "logs.txt",
                "run_id": "run-123",
                "file_type": "logs"
            }
        ]
        tmp_bucket.list_temp_files = Mock(return_value=mock_temp_files)
        tmp_bucket.copy_object = Mock()
        
        with patch('src.storage.tmp_bucket.datetime') as mock_datetime:
            mock_datetime.utcnow.return_value.isoformat.return_value = "2023-01-01T14:00:00"
            
            result = tmp_bucket.copy_to_stateful("run-123", "logs", "logs.txt", "iac-ci-stateful-test")
        
        expected = {
            "run_id": "run-123",
            "file_type": "logs",
            "artifact_type": "logs",
            "filename": "logs.txt",
            "source_bucket": "iac-ci-tmp-test",
            "source_key": "temp/run-123/logs/2023-01-01T12:00:00_logs.txt",
            "destination_bucket": "iac-ci-stateful-test",
            "destination_key": "artifacts/run-123/logs/2023-01-01T14:00:00_logs.txt",
            "timestamp": "2023-01-01T14:00:00"
        }
        assert result == expected
        tmp_bucket.copy_object.assert_called_once_with(
            "iac-ci-tmp-test",
            "temp/run-123/logs/2023-01-01T12:00:00_logs.txt",
            "iac-ci-stateful-test",
            "artifacts/run-123/logs/2023-01-01T14:00:00_logs.txt"
        )
    
    def test_copy_to_stateful_with_custom_artifact_type(self):
        """Test copying temporary file to stateful bucket with custom artifact type."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        
        # Mock source file
        mock_temp_files = [
            {
                "object_key": "temp/run-123/cache/2023-01-01T12:00:00_cache.zip",
                "filename": "cache.zip",
                "run_id": "run-123",
                "file_type": "cache"
            }
        ]
        tmp_bucket.list_temp_files = Mock(return_value=mock_temp_files)
        tmp_bucket.copy_object = Mock()
        
        with patch('src.storage.tmp_bucket.datetime') as mock_datetime:
            mock_datetime.utcnow.return_value.isoformat.return_value = "2023-01-01T14:00:00"
            
            result = tmp_bucket.copy_to_stateful("run-123", "cache", "cache.zip", "iac-ci-stateful-test", artifact_type="build-cache")
        
        assert result["artifact_type"] == "build-cache"
        assert "build-cache" in result["destination_key"]
    
    def test_copy_to_stateful_file_not_found(self):
        """Test copying temporary file that doesn't exist."""
        tmp_bucket = TmpBucketDB(bucket_name="iac-ci-tmp-test")
        tmp_bucket.list_temp_files = Mock(return_value=[])
        
        with pytest.raises(ValueError, match="File logs.txt not found for run run-123 and type logs"):
            tmp_bucket.copy_to_stateful("run-123", "logs", "logs.txt", "iac-ci-stateful-test")
    
    def test_copy_to_stateful_no_bucket_name(self):
        """Test copying temporary file without bucket name raises error."""
        tmp_bucket = TmpBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            tmp_bucket.copy_to_stateful("run-123", "logs", "logs.txt", "iac-ci-stateful-test")
