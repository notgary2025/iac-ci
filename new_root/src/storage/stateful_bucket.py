#!/usr/bin/env python

"""
Stateful bucket implementation for S3 storage.
"""

import os
from datetime import datetime
from typing import Dict, Any, List
from .s3_base import S3Base


class StatefulBucketDB(S3Base):
    """
    S3 bucket implementation for stateful storage (Terraform state, artifacts).
    
    This class manages buckets with the pattern 'iac-ci-stateful-*' and provides
    specialized functionality for storing persistent state files and artifacts.
    """
    
    def __init__(self, bucket_name: str = None, **kwargs):
        """
        Initialize Stateful bucket database.
        
        Args:
            bucket_name: Full bucket name (e.g., 'iac-ci-stateful-abc123')
            **kwargs: Additional S3 configuration options
        """
        super().__init__(**kwargs)
        self.bucket_name = bucket_name
    
    def set_bucket_name(self, bucket_name: str):
        """
        Set the bucket name for operations.
        
        Args:
            bucket_name: Full bucket name
        """
        self.bucket_name = bucket_name
    
    def create_stateful_bucket(self, bucket_prefix: str = None, **kwargs) -> Dict[str, Any]:
        """
        Create a stateful bucket with appropriate configuration.
        
        Args:
            bucket_prefix: Optional prefix override (defaults to 'iac-ci-stateful')
            **kwargs: Additional bucket creation options
            
        Returns:
            Dictionary containing bucket creation details
        """
        if bucket_prefix:
            bucket_name = bucket_prefix
        else:
            bucket_name = self.bucket_name
        
        if not bucket_name:
            raise ValueError("Bucket name must be provided")
        
        # Stateful buckets should have encryption enabled and no expiration
        kwargs.setdefault("encryption", True)
        kwargs.setdefault("expire_days", None)  # No expiration for stateful data
        
        return self.create_bucket(bucket_name, **kwargs)
    
    def store_terraform_state(self, 
                              workspace: str, 
                              state_file: str,
                              **kwargs) -> Dict[str, Any]:
        """
        Store Terraform state file in the bucket.
        
        Args:
            workspace: Terraform workspace name
            state_file: Path to the state file
            **kwargs: Additional upload options
            
        Returns:
            Dictionary containing storage details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        object_key = f"terraform/{workspace}/terraform.tfstate"
        
        # Upload with verification
        kwargs.setdefault("verify", True)
        
        success = self.put_object(self.bucket_name, object_key, state_file, **kwargs)
        
        return {
            "workspace": workspace,
            "object_key": object_key,
            "bucket": self.bucket_name,
            "success": success,
            "url": self.get_object_url(self.bucket_name, object_key)
        }
    
    def retrieve_terraform_state(self, 
                                 workspace: str,
                                 dst_file: str,
                                 **kwargs) -> Dict[str, Any]:
        """
        Retrieve Terraform state file from the bucket.
        
        Args:
            workspace: Terraform workspace name
            dst_file: Destination file path
            **kwargs: Additional download options
            
        Returns:
            Dictionary containing retrieval details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        object_key = f"terraform/{workspace}/terraform.tfstate"
        kwargs["dstfile"] = dst_file
        
        self.get_object(self.bucket_name, object_key, **kwargs)
        
        return {
            "workspace": workspace,
            "object_key": object_key,
            "bucket": self.bucket_name,
            "dst_file": dst_file,
            "url": self.get_object_url(self.bucket_name, object_key)
        }
    
    def store_artifact(self, 
                       run_id: str,
                       artifact_type: str,
                       artifact_file: str,
                       **kwargs) -> Dict[str, Any]:
        """
        Store an artifact file in the bucket.
        
        Args:
            run_id: Unique run identifier
            artifact_type: Type of artifact (e.g., 'logs', 'outputs', 'reports')
            artifact_file: Path to the artifact file
            **kwargs: Additional upload options
            
        Returns:
            Dictionary containing storage details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        import os
        from datetime import datetime
        
        # Create object key with timestamp
        timestamp = datetime.utcnow().isoformat()
        filename = os.path.basename(artifact_file)
        object_key = f"artifacts/{run_id}/{artifact_type}/{timestamp}_{filename}"
        
        # Upload with verification
        kwargs.setdefault("verify", True)
        
        success = self.put_object(self.bucket_name, object_key, artifact_file, **kwargs)
        
        return {
            "run_id": run_id,
            "artifact_type": artifact_type,
            "object_key": object_key,
            "bucket": self.bucket_name,
            "filename": filename,
            "timestamp": timestamp,
            "success": success,
            "url": self.get_object_url(self.bucket_name, object_key)
        }
    
    def list_artifacts(self, 
                      run_id: str = None,
                      artifact_type: str = None) -> List[Dict[str, Any]]:
        """
        List artifacts in the bucket.
        
        Args:
            run_id: Optional run ID to filter by
            artifact_type: Optional artifact type to filter by
            
        Returns:
            List of artifact information
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        # Build prefix based on filters
        prefix_parts = ["artifacts"]
        if run_id:
            prefix_parts.append(run_id)
        if artifact_type:
            prefix_parts.append(artifact_type)
        
        prefix = "/".join(prefix_parts)
        objects = self.list_objects(self.bucket_name, prefix)
        
        artifacts = []
        for obj in objects:
            key_parts = obj["key"].split("/")
            
            # Parse key structure: artifacts/run_id/type/timestamp_filename
            if len(key_parts) >= 4:
                artifact_info = {
                    "object_key": obj["key"],
                    "size": obj["size"],
                    "last_modified": obj["last_modified"],
                    "url": self.get_object_url(self.bucket_name, obj["key"])
                }
                
                if len(key_parts) >= 2:
                    artifact_info["run_id"] = key_parts[1]
                if len(key_parts) >= 3:
                    artifact_info["artifact_type"] = key_parts[2]
                if len(key_parts) >= 4:
                    timestamp_filename = key_parts[3]
                    if "_" in timestamp_filename:
                        timestamp, filename = timestamp_filename.split("_", 1)
                        artifact_info["timestamp"] = timestamp
                        artifact_info["filename"] = filename
                    else:
                        artifact_info["filename"] = timestamp_filename
                
                artifacts.append(artifact_info)
        
        return artifacts
    
    def list_workspaces(self) -> List[str]:
        """
        List all Terraform workspaces in the bucket.
        
        Returns:
            List of workspace names
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        objects = self.list_objects(self.bucket_name, "terraform/")
        workspaces = set()
        
        for obj in objects:
            key_parts = obj["key"].split("/")
            if len(key_parts) >= 2 and key_parts[0] == "terraform":
                workspaces.add(key_parts[1])
        
        return sorted(list(workspaces))
    
    def delete_workspace_state(self, workspace: str) -> Dict[str, Any]:
        """
        Delete Terraform state for a workspace.
        
        Args:
            workspace: Terraform workspace name
            
        Returns:
            Dictionary containing deletion details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        object_key = f"terraform/{workspace}/terraform.tfstate"
        deleted = False
        
        if self.object_exists(self.bucket_name, object_key):
            self.delete_object(self.bucket_name, object_key)
            deleted = True
        
        return {
            "workspace": workspace,
            "object_key": object_key,
            "deleted": deleted,
            "bucket": self.bucket_name
        }
    
    def delete_artifacts(self, 
                        run_id: str = None,
                        artifact_type: str = None) -> Dict[str, Any]:
        """
        Delete artifacts from the bucket.
        
        Args:
            run_id: Optional run ID to filter by
            artifact_type: Optional artifact type to filter by
            
        Returns:
            Dictionary containing deletion details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        artifacts = self.list_artifacts(run_id, artifact_type)
        deleted_objects = []
        
        for artifact in artifacts:
            self.delete_object(self.bucket_name, artifact["object_key"])
            deleted_objects.append(artifact["object_key"])
        
        return {
            "run_id": run_id,
            "artifact_type": artifact_type,
            "deleted_objects": deleted_objects,
            "deleted_count": len(deleted_objects),
            "bucket": self.bucket_name
        }
    
    def get_bucket_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the stateful bucket.
        
        Returns:
            Dictionary containing bucket statistics
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        # Get all objects
        objects = self.list_objects(self.bucket_name)
        
        # Calculate statistics
        total_objects = len(objects)
        total_size = sum(obj["size"] for obj in objects)
        
        # Count by type
        terraform_objects = sum(1 for obj in objects if obj["key"].startswith("terraform/"))
        artifact_objects = sum(1 for obj in objects if obj["key"].startswith("artifacts/"))
        
        # Count workspaces
        workspaces = self.list_workspaces()
        
        return {
            "bucket": self.bucket_name,
            "total_objects": total_objects,
            "total_size": total_size,
            "terraform_objects": terraform_objects,
            "artifact_objects": artifact_objects,
            "workspaces_count": len(workspaces),
            "workspaces": workspaces
        }
