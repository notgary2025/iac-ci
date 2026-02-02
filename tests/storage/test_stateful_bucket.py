#!/usr/bin/env python

"""
Unit tests for StatefulBucketDB storage implementation.
"""

import pytest
from unittest.mock import Mock, patch

from src.storage.stateful_bucket import StatefulBucketDB


class TestStatefulBucketDB:
    """Test cases for StatefulBucketDB class."""
    
    def test_init_with_bucket_name(self):
        """Test initialization with bucket name."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-abc123")
        
        assert stateful_bucket.bucket_name == "iac-ci-stateful-abc123"
    
    def test_init_without_bucket_name(self):
        """Test initialization without bucket name."""
        stateful_bucket = StatefulBucketDB()
        
        assert stateful_bucket.bucket_name is None
    
    def test_set_bucket_name(self):
        """Test setting bucket name."""
        stateful_bucket = StatefulBucketDB()
        stateful_bucket.set_bucket_name("iac-ci-stateful-xyz789")
        
        assert stateful_bucket.bucket_name == "iac-ci-stateful-xyz789"
    
    def test_create_stateful_bucket_default(self):
        """Test creating stateful bucket with default settings."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        stateful_bucket.create_bucket = Mock(return_value={"name": "iac-ci-stateful-test", "status": "created"})
        
        result = stateful_bucket.create_stateful_bucket()
        
        assert result["name"] == "iac-ci-stateful-test"
        assert result["status"] == "created"
        stateful_bucket.create_bucket.assert_called_once_with(
            "iac-ci-stateful-test",
            encryption=True,
            expire_days=None
        )
    
    def test_create_stateful_bucket_with_prefix(self):
        """Test creating stateful bucket with custom prefix."""
        stateful_bucket = StatefulBucketDB()
        stateful_bucket.create_bucket = Mock(return_value={"name": "custom-prefix", "status": "created"})
        
        result = stateful_bucket.create_stateful_bucket(bucket_prefix="custom-prefix")
        
        assert result["name"] == "custom-prefix"
        assert result["status"] == "created"
        stateful_bucket.create_bucket.assert_called_once_with(
            "custom-prefix",
            encryption=True,
            expire_days=None
        )
    
    def test_create_stateful_bucket_no_bucket_name(self):
        """Test creating stateful bucket without bucket name raises error."""
        stateful_bucket = StatefulBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be provided"):
            stateful_bucket.create_stateful_bucket()
    
    def test_store_terraform_state(self):
        """Test storing Terraform state."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        stateful_bucket.put_object = Mock(return_value=True)
        
        result = stateful_bucket.store_terraform_state("prod", "/path/to/terraform.tfstate")
        
        expected = {
            "workspace": "prod",
            "object_key": "terraform/prod/terraform.tfstate",
            "bucket": "iac-ci-stateful-test",
            "success": True,
            "url": "s3://iac-ci-stateful-test/terraform/prod/terraform.tfstate"
        }
        assert result == expected
        stateful_bucket.put_object.assert_called_once_with(
            "iac-ci-stateful-test",
            "terraform/prod/terraform.tfstate",
            "/path/to/terraform.tfstate",
            verify=True
        )
    
    def test_store_terraform_state_no_bucket_name(self):
        """Test storing Terraform state without bucket name raises error."""
        stateful_bucket = StatefulBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            stateful_bucket.store_terraform_state("prod", "/path/to/terraform.tfstate")
    
    def test_retrieve_terraform_state(self):
        """Test retrieving Terraform state."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        stateful_bucket.get_object = Mock()
        
        result = stateful_bucket.retrieve_terraform_state("prod", "/path/to/local.tfstate")
        
        expected = {
            "workspace": "prod",
            "object_key": "terraform/prod/terraform.tfstate",
            "bucket": "iac-ci-stateful-test",
            "dst_file": "/path/to/local.tfstate",
            "url": "s3://iac-ci-stateful-test/terraform/prod/terraform.tfstate"
        }
        assert result == expected
        stateful_bucket.get_object.assert_called_once_with(
            "iac-ci-stateful-test",
            "terraform/prod/terraform.tfstate",
            dstfile="/path/to/local.tfstate"
        )
    
    def test_retrieve_terraform_state_no_bucket_name(self):
        """Test retrieving Terraform state without bucket name raises error."""
        stateful_bucket = StatefulBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            stateful_bucket.retrieve_terraform_state("prod", "/path/to/local.tfstate")
    
    def test_store_artifact(self):
        """Test storing an artifact."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        stateful_bucket.put_object = Mock(return_value=True)
        
        with patch('src.storage.stateful_bucket.datetime') as mock_datetime:
            mock_datetime.utcnow.return_value.isoformat.return_value = "2023-01-01T12:00:00"
            
            result = stateful_bucket.store_artifact("run-123", "logs", "/path/to/logs.txt")
        
        expected = {
            "run_id": "run-123",
            "artifact_type": "logs",
            "object_key": "artifacts/run-123/logs/2023-01-01T12:00:00_logs.txt",
            "bucket": "iac-ci-stateful-test",
            "filename": "logs.txt",
            "timestamp": "2023-01-01T12:00:00",
            "success": True,
            "url": "s3://iac-ci-stateful-test/artifacts/run-123/logs/2023-01-01T12:00:00_logs.txt"
        }
        assert result == expected
        stateful_bucket.put_object.assert_called_once_with(
            "iac-ci-stateful-test",
            "artifacts/run-123/logs/2023-01-01T12:00:00_logs.txt",
            "/path/to/logs.txt",
            verify=True
        )
    
    def test_store_artifact_no_bucket_name(self):
        """Test storing artifact without bucket name raises error."""
        stateful_bucket = StatefulBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            stateful_bucket.store_artifact("run-123", "logs", "/path/to/logs.txt")
    
    def test_list_artifacts_all(self):
        """Test listing all artifacts."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        
        # Mock objects list
        mock_objects = [
            {"key": "artifacts/run-123/logs/2023-01-01T12:00:00_logs.txt", "size": 1024, "last_modified": "2023-01-01", "storage_class": "STANDARD"},
            {"key": "artifacts/run-123/reports/2023-01-01T13:00:00_report.pdf", "size": 2048, "last_modified": "2023-01-01", "storage_class": "STANDARD"},
            {"key": "artifacts/run-456/logs/2023-01-02T12:00:00_logs.txt", "size": 1536, "last_modified": "2023-01-02", "storage_class": "STANDARD"}
        ]
        stateful_bucket.list_objects = Mock(return_value=mock_objects)
        
        result = stateful_bucket.list_artifacts()
        
        assert len(result) == 3
        
        # Check first artifact
        artifact1 = result[0]
        assert artifact1["run_id"] == "run-123"
        assert artifact1["artifact_type"] == "logs"
        assert artifact1["filename"] == "logs.txt"
        assert artifact1["timestamp"] == "2023-01-01T12:00:00"
    
    def test_list_artifacts_filtered_by_run_id(self):
        """Test listing artifacts filtered by run ID."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        stateful_bucket.list_objects = Mock(return_value=[])
        
        stateful_bucket.list_artifacts(run_id="run-123")
        
        stateful_bucket.list_objects.assert_called_once_with("iac-ci-stateful-test", "artifacts/run-123")
    
    def test_list_artifacts_filtered_by_type(self):
        """Test listing artifacts filtered by artifact type."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        stateful_bucket.list_objects = Mock(return_value=[])
        
        stateful_bucket.list_artifacts(artifact_type="logs")
        
        stateful_bucket.list_objects.assert_called_once_with("iac-ci-stateful-test", "artifacts/logs")
    
    def test_list_artifacts_filtered_by_both(self):
        """Test listing artifacts filtered by run ID and type."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        stateful_bucket.list_objects = Mock(return_value=[])
        
        stateful_bucket.list_artifacts(run_id="run-123", artifact_type="logs")
        
        stateful_bucket.list_objects.assert_called_once_with("iac-ci-stateful-test", "artifacts/run-123/logs")
    
    def test_list_artifacts_no_bucket_name(self):
        """Test listing artifacts without bucket name raises error."""
        stateful_bucket = StatefulBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            stateful_bucket.list_artifacts()
    
    def test_list_workspaces(self):
        """Test listing Terraform workspaces."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        
        # Mock objects list
        mock_objects = [
            {"key": "terraform/prod/terraform.tfstate", "size": 1024, "last_modified": "2023-01-01", "storage_class": "STANDARD"},
            {"key": "terraform/dev/terraform.tfstate", "size": 2048, "last_modified": "2023-01-02", "storage_class": "STANDARD"},
            {"key": "terraform/staging/terraform.tfstate", "size": 1536, "last_modified": "2023-01-03", "storage_class": "STANDARD"}
        ]
        stateful_bucket.list_objects = Mock(return_value=mock_objects)
        
        result = stateful_bucket.list_workspaces()
        
        expected = ["dev", "prod", "staging"]  # Sorted alphabetically
        assert result == expected
        stateful_bucket.list_objects.assert_called_once_with("iac-ci-stateful-test", "terraform/")
    
    def test_list_workspaces_no_bucket_name(self):
        """Test listing workspaces without bucket name raises error."""
        stateful_bucket = StatefulBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            stateful_bucket.list_workspaces()
    
    def test_delete_workspace_state_exists(self):
        """Test deleting workspace state when it exists."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        stateful_bucket.object_exists = Mock(return_value=True)
        stateful_bucket.delete_object = Mock()
        
        result = stateful_bucket.delete_workspace_state("prod")
        
        expected = {
            "workspace": "prod",
            "object_key": "terraform/prod/terraform.tfstate",
            "deleted": True,
            "bucket": "iac-ci-stateful-test"
        }
        assert result == expected
        stateful_bucket.object_exists.assert_called_once_with("iac-ci-stateful-test", "terraform/prod/terraform.tfstate")
        stateful_bucket.delete_object.assert_called_once_with("iac-ci-stateful-test", "terraform/prod/terraform.tfstate")
    
    def test_delete_workspace_state_not_exists(self):
        """Test deleting workspace state when it doesn't exist."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        stateful_bucket.object_exists = Mock(return_value=False)
        stateful_bucket.delete_object = Mock()
        
        result = stateful_bucket.delete_workspace_state("prod")
        
        expected = {
            "workspace": "prod",
            "object_key": "terraform/prod/terraform.tfstate",
            "deleted": False,
            "bucket": "iac-ci-stateful-test"
        }
        assert result == expected
        stateful_bucket.object_exists.assert_called_once_with("iac-ci-stateful-test", "terraform/prod/terraform.tfstate")
        stateful_bucket.delete_object.assert_not_called()
    
    def test_delete_workspace_state_no_bucket_name(self):
        """Test deleting workspace state without bucket name raises error."""
        stateful_bucket = StatefulBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            stateful_bucket.delete_workspace_state("prod")
    
    def test_delete_artifacts_all(self):
        """Test deleting all artifacts."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        
        # Mock artifacts list
        mock_artifacts = [
            {"object_key": "artifacts/run-123/logs/2023-01-01T12:00:00_logs.txt"},
            {"object_key": "artifacts/run-123/reports/2023-01-01T13:00:00_report.pdf"}
        ]
        stateful_bucket.list_artifacts = Mock(return_value=mock_artifacts)
        stateful_bucket.delete_object = Mock()
        
        result = stateful_bucket.delete_artifacts()
        
        expected = {
            "run_id": None,
            "artifact_type": None,
            "deleted_objects": ["artifacts/run-123/logs/2023-01-01T12:00:00_logs.txt", "artifacts/run-123/reports/2023-01-01T13:00:00_report.pdf"],
            "deleted_count": 2,
            "bucket": "iac-ci-stateful-test"
        }
        assert result == expected
        assert stateful_bucket.delete_object.call_count == 2
    
    def test_delete_artifacts_filtered(self):
        """Test deleting artifacts filtered by run ID."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        stateful_bucket.list_artifacts = Mock(return_value=[])
        stateful_bucket.delete_object = Mock()
        
        result = stateful_bucket.delete_artifacts(run_id="run-123")
        
        expected = {
            "run_id": "run-123",
            "artifact_type": None,
            "deleted_objects": [],
            "deleted_count": 0,
            "bucket": "iac-ci-stateful-test"
        }
        assert result == expected
        stateful_bucket.list_artifacts.assert_called_once_with("run-123", None)
    
    def test_delete_artifacts_no_bucket_name(self):
        """Test deleting artifacts without bucket name raises error."""
        stateful_bucket = StatefulBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            stateful_bucket.delete_artifacts()
    
    def test_get_bucket_stats(self):
        """Test getting bucket statistics."""
        stateful_bucket = StatefulBucketDB(bucket_name="iac-ci-stateful-test")
        
        # Mock objects and workspaces
        mock_objects = [
            {"key": "terraform/prod/terraform.tfstate", "size": 1024, "last_modified": "2023-01-01", "storage_class": "STANDARD"},
            {"key": "terraform/dev/terraform.tfstate", "size": 2048, "last_modified": "2023-01-02", "storage_class": "STANDARD"},
            {"key": "artifacts/run-123/logs/2023-01-01T12:00:00_logs.txt", "size": 1536, "last_modified": "2023-01-03", "storage_class": "STANDARD"}
        ]
        stateful_bucket.list_objects = Mock(return_value=mock_objects)
        stateful_bucket.list_workspaces = Mock(return_value=["dev", "prod"])
        
        result = stateful_bucket.get_bucket_stats()
        
        expected = {
            "bucket": "iac-ci-stateful-test",
            "total_objects": 3,
            "total_size": 4608,  # 1024 + 2048 + 1536
            "terraform_objects": 2,
            "artifact_objects": 1,
            "workspaces_count": 2,
            "workspaces": ["dev", "prod"]
        }
        assert result == expected
    
    def test_get_bucket_stats_no_bucket_name(self):
        """Test getting bucket stats without bucket name raises error."""
        stateful_bucket = StatefulBucketDB()
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            stateful_bucket.get_bucket_stats()
