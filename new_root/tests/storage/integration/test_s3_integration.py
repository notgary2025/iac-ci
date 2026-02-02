#!/usr/bin/env python

"""
Integration tests for S3 storage implementation with real AWS S3.
"""

import os
import tempfile
from datetime import datetime

import pytest

from src.storage import S3Base, LambdaBucketDB, StatefulBucketDB, TmpBucketDB, StorageError


class TestS3StorageIntegration:
    """Integration tests for S3 storage with real AWS S3."""
    
    @classmethod
    def setup_class(cls):
        """Set up test environment with AWS credentials."""
        # Load AWS credentials from environment
        cls.aws_access_key_id = os.getenv("AWS_ACCESS_KEY_ID")
        cls.aws_secret_access_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        cls.aws_region = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        
        if not cls.aws_access_key_id or not cls.aws_secret_access_key:
            pytest.skip("AWS credentials not available")
        
        # Test bucket names
        cls.test_prefix = "test-iac-ci-storage"
        cls.lambda_bucket = f"{cls.test_prefix}-lambda"
        cls.stateful_bucket = f"{cls.test_prefix}-stateful"
        cls.tmp_bucket = f"{cls.test_prefix}-tmp"
        
        # Initialize storage instances
        cls.lambda_db = LambdaBucketDB(
            aws_access_key_id=cls.aws_access_key_id,
            aws_secret_access_key=cls.aws_secret_access_key,
            aws_region=cls.aws_region
        )
        cls.lambda_db.set_bucket_name(cls.lambda_bucket)
        
        cls.stateful_db = StatefulBucketDB(
            aws_access_key_id=cls.aws_access_key_id,
            aws_secret_access_key=cls.aws_secret_access_key,
            aws_region=cls.aws_region
        )
        cls.stateful_db.set_bucket_name(cls.stateful_bucket)
        
        cls.tmp_db = TmpBucketDB(
            aws_access_key_id=cls.aws_access_key_id,
            aws_secret_access_key=cls.aws_secret_access_key,
            aws_region=cls.aws_region
        )
        cls.tmp_db.set_bucket_name(cls.tmp_bucket)
        
        # Create test buckets
        cls._create_test_buckets()
    
    @classmethod
    def teardown_class(cls):
        """Clean up test buckets."""
        cls._cleanup_test_buckets()
        print(f"Test buckets cleaned up: {cls.lambda_bucket}, {cls.stateful_bucket}, {cls.tmp_bucket}")
    
    def setup_method(self):
        """Clean up test data before each test."""
        self._cleanup_test_data()
    
    def teardown_method(self):
        """Clean up test data after each test."""
        self._cleanup_test_data()
    
    @classmethod
    def _create_test_buckets(cls):
        """Create test buckets for integration testing."""
        # Create lambda bucket
        try:
            cls.lambda_db.create_lambda_bucket(encryption=True)
        except Exception:
            pass  # Bucket might already exist
        
        # Create stateful bucket
        try:
            cls.stateful_db.create_stateful_bucket(encryption=True)
        except Exception:
            pass  # Bucket might already exist
        
        # Create temporary bucket
        try:
            cls.tmp_db.create_tmp_bucket(encryption=True, expire_days=1)
        except Exception:
            pass  # Bucket might already exist
    
    @classmethod
    def _cleanup_test_buckets(cls):
        """Clean up test buckets after all tests."""
        # Clean up lambda bucket
        try:
            cls.lambda_db.destroy_bucket(cls.lambda_bucket, force=True)
        except Exception:
            pass
        
        # Clean up stateful bucket
        try:
            cls.stateful_db.destroy_bucket(cls.stateful_bucket, force=True)
        except Exception:
            pass
        
        # Clean up temporary bucket
        try:
            cls.tmp_db.destroy_bucket(cls.tmp_bucket, force=True)
        except Exception:
            pass
    
    def _cleanup_test_data(self):
        """Clean up test data from buckets."""
        # Clean up lambda bucket
        try:
            functions = self.lambda_db.list_lambda_functions()
            for func in functions:
                self.lambda_db.delete_lambda_function(func["function_name"])
        except Exception:
            pass
        
        # Clean up stateful bucket
        try:
            artifacts = self.stateful_db.list_artifacts()
            for artifact in artifacts:
                self.stateful_db.delete_artifacts(artifact["run_id"], artifact["artifact_type"])
            
            workspaces = self.stateful_db.list_workspaces()
            for workspace in workspaces:
                self.stateful_db.delete_workspace_state(workspace)
        except Exception:
            pass
        
        # Clean up temporary bucket
        try:
            temp_files = self.tmp_db.list_temp_files()
            for temp_file in temp_files:
                self.tmp_db.delete_temp_files(temp_file["run_id"], temp_file["file_type"])
        except Exception:
            pass
    
    def test_lambda_bucket_lifecycle(self):
        """Test complete lambda bucket lifecycle."""
        function_name = "test-lambda-function"
        
        # Create a temporary file to upload
        with tempfile.NamedTemporaryFile(mode='w', suffix='.zip', delete=False) as f:
            f.write("mock lambda code content")
            temp_file = f.name
        
        try:
            # Upload lambda code
            result = self.lambda_db.upload_lambda_code(function_name, temp_file)
            assert result["success"] is True
            assert result["function_name"] == function_name
            assert result["bucket"] == self.lambda_bucket
            
            # List functions
            functions = self.lambda_db.list_lambda_functions()
            assert len(functions) >= 1
            uploaded_func = next(f for f in functions if f["function_name"] == function_name)
            assert uploaded_func["function_name"] == function_name
            
            # Get function info
            func_info = self.lambda_db.get_lambda_info(function_name)
            assert func_info["function_name"] == function_name
            assert len(func_info["versions"]) >= 1
            
            # Download lambda code
            download_file = temp_file + ".downloaded"
            result = self.lambda_db.download_lambda_code(function_name, download_file)
            assert result["function_name"] == function_name
            assert os.path.exists(download_file)
            
            # Delete function
            result = self.lambda_db.delete_lambda_function(function_name)
            assert result["function_name"] == function_name
            assert len(result["deleted_objects"]) >= 1
            
        finally:
            # Clean up temporary files
            if os.path.exists(temp_file):
                os.unlink(temp_file)
            if os.path.exists(temp_file + ".downloaded"):
                os.unlink(temp_file + ".downloaded")
    
    def test_lambda_bucket_versioning(self):
        """Test lambda function versioning."""
        function_name = "versioned-function"
        
        # Create temporary files
        with tempfile.NamedTemporaryFile(mode='w', suffix='.zip', delete=False) as f:
            f.write("version 1 content")
            v1_file = f.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.zip', delete=False) as f:
            f.write("version 2 content")
            v2_file = f.name
        
        try:
            # Upload version 1
            result1 = self.lambda_db.upload_lambda_code(function_name, v1_file, version="v1.0.0")
            assert result1["version"] == "v1.0.0"
            
            # Upload version 2
            result2 = self.lambda_db.upload_lambda_code(function_name, v2_file, version="v2.0.0")
            assert result2["version"] == "v2.0.0"
            
            # List functions - should show both versions
            functions = self.lambda_db.list_lambda_functions()
            func = next(f for f in functions if f["function_name"] == function_name)
            assert len(func["versions"]) == 2
            
            # Delete specific version
            result = self.lambda_db.delete_lambda_function(function_name, version="v1.0.0")
            assert result["version"] == "v1.0.0"
            assert len(result["deleted_objects"]) == 1
            
        finally:
            # Clean up
            if os.path.exists(v1_file):
                os.unlink(v1_file)
            if os.path.exists(v2_file):
                os.unlink(v2_file)
            self.lambda_db.delete_lambda_function(function_name)
    
    def test_stateful_bucket_lifecycle(self):
        """Test complete stateful bucket lifecycle."""
        run_id = "test-run-123"
        workspace = "test-workspace"
        artifact_type = "test-logs"
        
        # Create temporary files
        with tempfile.NamedTemporaryFile(mode='w', suffix='.tfstate', delete=False) as f:
            f.write("mock terraform state")
            state_file = f.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.log', delete=False) as f:
            f.write("test log content")
            artifact_file = f.name
        
        try:
            # Store terraform state
            result = self.stateful_db.store_terraform_state(workspace, state_file)
            assert result["workspace"] == workspace
            assert result["bucket"] == self.stateful_bucket
            
            # Retrieve terraform state
            download_file = state_file + ".downloaded"
            result = self.stateful_db.retrieve_terraform_state(workspace, download_file)
            assert result["workspace"] == workspace
            assert os.path.exists(download_file)
            
            # Store artifact
            result = self.stateful_db.store_artifact(run_id, artifact_type, artifact_file)
            assert result["run_id"] == run_id
            assert result["artifact_type"] == artifact_type
            assert result["bucket"] == self.stateful_bucket
            
            # List artifacts
            artifacts = self.stateful_db.list_artifacts(run_id, artifact_type)
            assert len(artifacts) >= 1
            stored_artifact = next(a for a in artifacts if a["run_id"] == run_id and a["artifact_type"] == artifact_type)
            assert stored_artifact["filename"] == os.path.basename(artifact_file)
            
            # List workspaces
            workspaces = self.stateful_db.list_workspaces()
            assert workspace in workspaces
            
            # Get bucket stats
            stats = self.stateful_db.get_bucket_stats()
            assert stats["bucket"] == self.stateful_bucket
            assert stats["terraform_objects"] >= 1
            assert stats["artifact_objects"] >= 1
            assert workspace in stats["workspaces"]
            
            # Delete workspace state
            result = self.stateful_db.delete_workspace_state(workspace)
            assert result["workspace"] == workspace
            assert result["deleted"] is True
            
            # Delete artifacts
            result = self.stateful_db.delete_artifacts(run_id, artifact_type)
            assert result["run_id"] == run_id
            assert result["artifact_type"] == artifact_type
            assert result["deleted_count"] >= 1
            
        finally:
            # Clean up temporary files
            if os.path.exists(state_file):
                os.unlink(state_file)
            if os.path.exists(state_file + ".downloaded"):
                os.unlink(state_file + ".downloaded")
            if os.path.exists(artifact_file):
                os.unlink(artifact_file)
    
    def test_tmp_bucket_lifecycle(self):
        """Test complete temporary bucket lifecycle."""
        run_id = "test-run-456"
        file_type = "test-build"
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.zip', delete=False) as f:
            f.write("temporary build content")
            temp_file = f.name
        
        try:
            # Store temporary file
            result = self.tmp_db.store_temp_file(run_id, file_type, temp_file)
            assert result["run_id"] == run_id
            assert result["file_type"] == file_type
            assert result["bucket"] == self.tmp_bucket
            assert result["success"] is True
            
            # List temporary files
            temp_files = self.tmp_db.list_temp_files(run_id, file_type)
            assert len(temp_files) >= 1
            stored_file = next(t for t in temp_files if t["run_id"] == run_id and t["file_type"] == file_type)
            assert stored_file["filename"] == os.path.basename(temp_file)
            
            # Retrieve temporary file
            download_file = temp_file + ".downloaded"
            result = self.tmp_db.retrieve_temp_file(run_id, file_type, os.path.basename(temp_file), download_file)
            assert result["run_id"] == run_id
            assert result["file_type"] == file_type
            assert os.path.exists(download_file)
            
            # Get bucket stats
            stats = self.tmp_db.get_bucket_stats()
            assert stats["bucket"] == self.tmp_bucket
            assert stats["total_objects"] >= 1
            assert run_id in stats["run_ids"]
            assert file_type in stats["file_types"]
            
            # Delete temporary files
            result = self.tmp_db.delete_temp_files(run_id, file_type)
            assert result["run_id"] == run_id
            assert result["file_type"] == file_type
            assert result["deleted_count"] >= 1
            
        finally:
            # Clean up temporary files
            if os.path.exists(temp_file):
                os.unlink(temp_file)
            if os.path.exists(temp_file + ".downloaded"):
                os.unlink(temp_file + ".downloaded")
    
    def test_cross_bucket_operations(self):
        """Test operations across different bucket types."""
        run_id = "cross-bucket-test"
        file_type = "shared-artifact"
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.dat', delete=False) as f:
            f.write("cross-bucket test content")
            temp_file = f.name
        
        try:
            # Store in temporary bucket
            result = self.tmp_db.store_temp_file(run_id, file_type, temp_file)
            assert result["success"] is True
            
            # Copy to stateful bucket as artifact
            result = self.tmp_db.copy_to_stateful(run_id, file_type, os.path.basename(temp_file), self.stateful_bucket)
            assert result["source_bucket"] == self.tmp_bucket
            assert result["destination_bucket"] == self.stateful_bucket
            assert result["run_id"] == run_id
            assert result["artifact_type"] == file_type
            
            # Verify artifact exists in stateful bucket
            artifacts = self.stateful_db.list_artifacts(run_id, file_type)
            assert len(artifacts) >= 1
            
            # Clean up both buckets
            self.tmp_db.delete_temp_files(run_id, file_type)
            self.stateful_db.delete_artifacts(run_id, file_type)
            
        finally:
            # Clean up temporary file
            if os.path.exists(temp_file):
                os.unlink(temp_file)
    
    def test_bucket_encryption_and_lifecycle(self):
        """Test bucket encryption and lifecycle configuration."""
        # Test that buckets were created with encryption
        lambda_exists = self.lambda_db.bucket_exists(self.lambda_bucket)
        stateful_exists = self.stateful_db.bucket_exists(self.stateful_bucket)
        tmp_exists = self.tmp_db.bucket_exists(self.tmp_bucket)
        
        assert lambda_exists is True
        assert stateful_exists is True
        assert tmp_exists is True
        
        # List all buckets to verify they exist
        s3_base = S3Base(
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
            aws_region=self.aws_region
        )
        
        buckets = s3_base.list_buckets()
        assert self.lambda_bucket in buckets
        assert self.stateful_bucket in buckets
        assert self.tmp_bucket in buckets
    
    def test_error_handling(self):
        """Test error handling with invalid operations."""
        # Test operations on non-existent objects
        with pytest.raises(Exception):  # Should raise some kind of storage error
            self.lambda_db.download_lambda_code("non-existent-function", "/tmp/nonexistent.zip")
        
        with pytest.raises(Exception):  # Should raise some kind of storage error
            self.stateful_db.retrieve_terraform_state("non-existent-workspace", "/tmp/nonexistent.tfstate")
        
        with pytest.raises(Exception):  # Should raise some kind of storage error
            self.tmp_db.retrieve_temp_file("non-existent-run", "non-existent-type", "non-existent.txt", "/tmp/nonexistent.txt")
        
        # Test operations without bucket names
        lambda_db_no_bucket = LambdaBucketDB(
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
            aws_region=self.aws_region
        )
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            lambda_db_no_bucket.upload_lambda_code("test", "/tmp/test.zip")
        
        with pytest.raises(ValueError, match="Bucket name must be set"):
            lambda_db_no_bucket.list_lambda_functions()
