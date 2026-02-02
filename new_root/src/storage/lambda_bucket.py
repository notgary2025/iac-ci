#!/usr/bin/env python

"""
Lambda bucket implementation for S3 storage.
"""

from typing import Dict, Any, List
from .s3_base import S3Base


class LambdaBucketDB(S3Base):
    """
    S3 bucket implementation for lambda code storage.
    
    This class manages buckets with the pattern 'iac-ci-lambda-*' and provides
    specialized functionality for storing and managing lambda function code.
    """
    
    def __init__(self, bucket_name: str = None, **kwargs):
        """
        Initialize Lambda bucket database.
        
        Args:
            bucket_name: Full bucket name (e.g., 'iac-ci-lambda-abc123')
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
    
    def create_lambda_bucket(self, bucket_prefix: str = None, **kwargs) -> Dict[str, Any]:
        """
        Create a lambda bucket with appropriate configuration.
        
        Args:
            bucket_prefix: Optional prefix override (defaults to 'iac-ci-lambda')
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
        
        # Lambda buckets should have encryption enabled by default
        kwargs.setdefault("encryption", True)
        
        return self.create_bucket(bucket_name, **kwargs)
    
    def upload_lambda_code(self, 
                          function_name: str, 
                          code_file: str, 
                          version: str = None,
                          **kwargs) -> Dict[str, Any]:
        """
        Upload lambda function code to the bucket.
        
        Args:
            function_name: Name of the lambda function
            code_file: Path to the code file (zip or other)
            version: Optional version identifier
            **kwargs: Additional upload options
            
        Returns:
            Dictionary containing upload details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        # Create object key with version if provided
        if version:
            object_key = f"{function_name}/{version}/code.zip"
        else:
            object_key = f"{function_name}/code.zip"
        
        # Upload with verification
        kwargs.setdefault("verify", True)
        
        success = self.put_object(self.bucket_name, object_key, code_file, **kwargs)
        
        return {
            "function_name": function_name,
            "object_key": object_key,
            "bucket": self.bucket_name,
            "version": version,
            "success": success,
            "url": self.get_object_url(self.bucket_name, object_key)
        }
    
    def download_lambda_code(self, 
                            function_name: str, 
                            dst_file: str,
                            version: str = None,
                            **kwargs) -> Dict[str, Any]:
        """
        Download lambda function code from the bucket.
        
        Args:
            function_name: Name of the lambda function
            dst_file: Destination file path
            version: Optional version identifier
            **kwargs: Additional download options
            
        Returns:
            Dictionary containing download details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        # Create object key with version if provided
        if version:
            object_key = f"{function_name}/{version}/code.zip"
        else:
            object_key = f"{function_name}/code.zip"
        
        kwargs["dstfile"] = dst_file
        
        self.get_object(self.bucket_name, object_key, **kwargs)
        
        return {
            "function_name": function_name,
            "object_key": object_key,
            "bucket": self.bucket_name,
            "version": version,
            "dst_file": dst_file,
            "url": self.get_object_url(self.bucket_name, object_key)
        }
    
    def list_lambda_functions(self, prefix: str = None) -> List[Dict[str, Any]]:
        """
        List all lambda functions in the bucket.
        
        Args:
            prefix: Optional prefix to filter functions
            
        Returns:
            List of lambda function information
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        # List objects with function prefix
        list_prefix = prefix if prefix else ""
        objects = self.list_objects(self.bucket_name, list_prefix)
        
        # Group by function name
        functions = {}
        for obj in objects:
            key_parts = obj["key"].split("/")
            if len(key_parts) >= 2:
                function_name = key_parts[0]
                version = key_parts[1] if len(key_parts) > 2 and key_parts[1] != "code.zip" else "latest"
                
                if function_name not in functions:
                    functions[function_name] = {
                        "function_name": function_name,
                        "versions": [],
                        "latest_size": 0,
                        "latest_modified": None
                    }
                
                functions[function_name]["versions"].append({
                    "version": version,
                    "size": obj["size"],
                    "last_modified": obj["last_modified"],
                    "object_key": obj["key"],
                    "url": self.get_object_url(self.bucket_name, obj["key"])
                })
                
                # Update latest info
                if (functions[function_name]["latest_modified"] is None or 
                    obj["last_modified"] > functions[function_name]["latest_modified"]):
                    functions[function_name]["latest_size"] = obj["size"]
                    functions[function_name]["latest_modified"] = obj["last_modified"]
        
        return list(functions.values())
    
    def delete_lambda_function(self, function_name: str, version: str = None) -> Dict[str, Any]:
        """
        Delete lambda function code from the bucket.
        
        Args:
            function_name: Name of the lambda function
            version: Optional version identifier (if None, deletes all versions)
            
        Returns:
            Dictionary containing deletion details
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        deleted_objects = []
        
        if version:
            # Delete specific version
            object_key = f"{function_name}/{version}/code.zip"
            if self.object_exists(self.bucket_name, object_key):
                self.delete_object(self.bucket_name, object_key)
                deleted_objects.append(object_key)
        else:
            # Delete all versions
            objects = self.list_objects(self.bucket_name, f"{function_name}/")
            for obj in objects:
                self.delete_object(self.bucket_name, obj["key"])
                deleted_objects.append(obj["key"])
        
        return {
            "function_name": function_name,
            "version": version,
            "deleted_objects": deleted_objects,
            "bucket": self.bucket_name
        }
    
    def get_lambda_info(self, function_name: str) -> Dict[str, Any]:
        """
        Get information about a lambda function in the bucket.
        
        Args:
            function_name: Name of the lambda function
            
        Returns:
            Dictionary containing function information
        """
        if not self.bucket_name:
            raise ValueError("Bucket name must be set")
        
        functions = self.list_lambda_functions(function_name)
        
        for func in functions:
            if func["function_name"] == function_name:
                return func
        
        return {
            "function_name": function_name,
            "found": False,
            "message": "Function not found in bucket"
        }
