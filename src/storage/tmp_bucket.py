#!/usr/bin/env python

"""
Temporary bucket implementation for S3 storage.
"""

import os
from datetime import datetime
from typing import Dict, Any, List
from .s3_base import S3Base


class TmpBucketDB(S3Base):
    """
    S3 bucket implementation for temporary storage.
    
    This class manages buckets with the pattern 'iac-ci-tmp-*' and provides
    specialized functionality for storing temporary files with automatic expiration.
    """
    
    def __init__(self, bucket_name: str = None, **kwargs):
        """
        Initialize Temporary bucket database.
        
        Args:
            bucket_name: Full bucket name (e.g., 'iac-ci-tmp-abc123')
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
    
    def create_tmp_bucket(self, bucket_prefix: str = None, **kwargs) -> Dict[str, Any]:
        """
        Create a temporary bucket with appropriate configuration.
        
        Args:
            bucket_prefix: Optional prefix override (defaults to 'iac-ci-tmp')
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
        
        # Temporary buckets should have encryption and 1-day expiration by default
        kwargs.setdefault("encryption", True)
        kwargs.setdefault("expire_days", 1)  # 1-day expiration for tmp buckets
        
        return self.create_bucket(bucket_name, **kwargs)
    
    def store_temp_file(self, 
                        run_id: str,
                        file_type: str,
                        temp_file: str,
                        **kwargs) -> Dict[str, Any]:
        """
        Store a temporary file in the bucket.
        
        Args:
            run_id: Unique run identifier
            file_type: Type of temporary file (e.g., 'logs', 'build', 'cache')
            temp_file: Path to the temporary file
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
        filename = os.path.basename(temp_file)
        object_key = f"temp/{run_id}/{file_type}/{timestamp}_{filename}"
        
        # Upload with verification
        kwargs.setdefault("verify", True)
        
        success = self.put_object(self.bucket_name, object_key, temp_file, **kwargs)
        
        return {
            "run_id": run_id,
            "file_type": file_type,
            "object_key": object_key,
            "bucket": self.bucket_name,
            "filename": filename,
            "timestamp": timestamp,
            "success": success,
            "url": self.get_object_url(self.bucket_name, object_key)
        }
    
    def retrieve_temp_file(self, 
                           run_id: str,
                           file_type: str,
                           filename: str,
                           dst_file: str,
                           **kwargs) -> Dict[str, Any]:
        """
        Retrieve a temporary file from the bucket.
        
        Args:
            run_id: Unique run identifier
            file_type: Type of temporary file
            filename: Name of the file to retrieve
            dst_file: Destination file path
            **kwargs: Additional download options
            
        Returns:
            Dictionary containing retrieval details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        # Find the most recent file matching the criteria
        temp_files = self.list_temp_files(run_id, file_type)
        
        target_file = None
        for temp_file_info in temp_files:
            if temp_file_info["filename"] == filename:
                target_file = temp_file_info
                break
        
        if not target_file:
            raise ValueError(f"File {filename} not found for run {run_id} and type {file_type}")
        
        kwargs["dstfile"] = dst_file
        self.get_object(self.bucket_name, target_file["object_key"], **kwargs)
        
        return {
            "run_id": run_id,
            "file_type": file_type,
            "filename": filename,
            "object_key": target_file["object_key"],
            "bucket": self.bucket_name,
            "dst_file": dst_file,
            "url": self.get_object_url(self.bucket_name, target_file["object_key"])
        }
    
    def list_temp_files(self, 
                       run_id: str = None,
                       file_type: str = None) -> List[Dict[str, Any]]:
        """
        List temporary files in the bucket.
        
        Args:
            run_id: Optional run ID to filter by
            file_type: Optional file type to filter by
            
        Returns:
            List of temporary file information
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        # Build prefix based on filters
        prefix_parts = ["temp"]
        if run_id:
            prefix_parts.append(run_id)
        if file_type:
            prefix_parts.append(file_type)
        
        prefix = "/".join(prefix_parts)
        objects = self.list_objects(self.bucket_name, prefix)
        
        temp_files = []
        for obj in objects:
            key_parts = obj["key"].split("/")
            
            # Parse key structure: temp/run_id/type/timestamp_filename
            if len(key_parts) >= 4:
                temp_file_info = {
                    "object_key": obj["key"],
                    "size": obj["size"],
                    "last_modified": obj["last_modified"],
                    "url": self.get_object_url(self.bucket_name, obj["key"])
                }
                
                if len(key_parts) >= 2:
                    temp_file_info["run_id"] = key_parts[1]
                if len(key_parts) >= 3:
                    temp_file_info["file_type"] = key_parts[2]
                if len(key_parts) >= 4:
                    timestamp_filename = key_parts[3]
                    if "_" in timestamp_filename:
                        timestamp, filename = timestamp_filename.split("_", 1)
                        temp_file_info["timestamp"] = timestamp
                        temp_file_info["filename"] = filename
                    else:
                        temp_file_info["filename"] = timestamp_filename
                
                temp_files.append(temp_file_info)
        
        # Sort by timestamp (newest first)
        temp_files.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
        
        return temp_files
    
    def cleanup_temp_files(self, 
                          run_id: str = None,
                          file_type: str = None,
                          older_than_hours: int = 24) -> Dict[str, Any]:
        """
        Clean up temporary files older than specified hours.
        
        Args:
            run_id: Optional run ID to filter by
            file_type: Optional file type to filter by
            older_than_hours: Delete files older than this many hours
            
        Returns:
            Dictionary containing cleanup details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        from datetime import datetime, timedelta
        
        # Get files to clean up
        temp_files = self.list_temp_files(run_id, file_type)
        
        cutoff_time = datetime.utcnow() - timedelta(hours=older_than_hours)
        deleted_objects = []
        
        for temp_file in temp_files:
            try:
                file_time = datetime.fromisoformat(temp_file.get("timestamp", "").replace("Z", "+00:00"))
                if file_time < cutoff_time:
                    self.delete_object(self.bucket_name, temp_file["object_key"])
                    deleted_objects.append(temp_file["object_key"])
            except (ValueError, TypeError):
                # If timestamp parsing fails, delete the file (it's likely old)
                self.delete_object(self.bucket_name, temp_file["object_key"])
                deleted_objects.append(temp_file["object_key"])
        
        return {
            "run_id": run_id,
            "file_type": file_type,
            "older_than_hours": older_than_hours,
            "deleted_objects": deleted_objects,
            "deleted_count": len(deleted_objects),
            "bucket": self.bucket_name
        }
    
    def delete_temp_files(self, 
                          run_id: str = None,
                          file_type: str = None) -> Dict[str, Any]:
        """
        Delete temporary files from the bucket.
        
        Args:
            run_id: Optional run ID to filter by
            file_type: Optional file type to filter by
            
        Returns:
            Dictionary containing deletion details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        temp_files = self.list_temp_files(run_id, file_type)
        deleted_objects = []
        
        for temp_file in temp_files:
            self.delete_object(self.bucket_name, temp_file["object_key"])
            deleted_objects.append(temp_file["object_key"])
        
        return {
            "run_id": run_id,
            "file_type": file_type,
            "deleted_objects": deleted_objects,
            "deleted_count": len(deleted_objects),
            "bucket": self.bucket_name
        }
    
    def get_bucket_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the temporary bucket.
        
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
        
        # Count by file type
        file_types = {}
        runs = set()
        
        for obj in objects:
            key_parts = obj["key"].split("/")
            if len(key_parts) >= 3 and key_parts[0] == "temp":
                run_id = key_parts[1]
                file_type = key_parts[2]
                
                runs.add(run_id)
                file_types[file_type] = file_types.get(file_type, 0) + 1
        
        return {
            "bucket": self.bucket_name,
            "total_objects": total_objects,
            "total_size": total_size,
            "unique_runs": len(runs),
            "file_types": file_types,
            "run_ids": sorted(list(runs))
        }
    
    def copy_to_stateful(self, 
                        run_id: str,
                        file_type: str,
                        filename: str,
                        stateful_bucket: str,
                        artifact_type: str = None,
                        **kwargs) -> Dict[str, Any]:
        """
        Copy a temporary file to a stateful bucket as an artifact.
        
        Args:
            run_id: Unique run identifier
            file_type: Type of temporary file
            filename: Name of the file to copy
            stateful_bucket: Destination stateful bucket name
            artifact_type: Type of artifact in stateful bucket
            **kwargs: Additional copy options
            
        Returns:
            Dictionary containing copy details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        # Find the source file
        temp_files = self.list_temp_files(run_id, file_type)
        source_file = None
        
        for temp_file in temp_files:
            if temp_file["filename"] == filename:
                source_file = temp_file
                break
        
        if not source_file:
            raise ValueError(f"File {filename} not found for run {run_id} and type {file_type}")
        
        # Create destination key
        if not artifact_type:
            artifact_type = file_type
        
        from datetime import datetime
        timestamp = datetime.utcnow().isoformat()
        dst_key = f"artifacts/{run_id}/{artifact_type}/{timestamp}_{filename}"
        
        # Copy the file
        self.copy_object(self.bucket_name, source_file["object_key"], stateful_bucket, dst_key)
        
        return {
            "run_id": run_id,
            "file_type": file_type,
            "artifact_type": artifact_type,
            "filename": filename,
            "source_bucket": self.bucket_name,
            "source_key": source_file["object_key"],
            "destination_bucket": stateful_bucket,
            "destination_key": dst_key,
            "timestamp": timestamp
        }
