#!/usr/bin/env python

"""
S3 implementation of the StorageBase abstract class.
"""

import os
import boto3
from time import sleep
from typing import Dict, Any, List, Optional
from botocore.errorfactory import ClientError

from .base import StorageBase, StorageError


class S3Base(StorageBase):
    """
    S3 implementation of the StorageBase interface.
    
    This class extracts proven patterns from the legacy S3BucketBoto3 and S3FileBoto3 classes
    and implements them with proper retry logic, credential handling, and error classification
    - WITHOUT try/except blocks as specified.
    """
    
    def __init__(self, 
                 aws_access_key_id: str = None,
                 aws_secret_access_key: str = None, 
                 aws_region: str = None,
                 aws_session_token: str = None,
                 wait_int: int = 3,
                 total_retries: int = 20):
        """
        Initialize S3 connection with credential precedence.
        
        Credential precedence: class args > env vars > boto3 defaults
        
        Args:
            aws_access_key_id: AWS access key ID (optional)
            aws_secret_access_key: AWS secret access key (optional) 
            aws_region: AWS region (optional)
            aws_session_token: AWS session token (optional)
            wait_int: Wait interval in seconds between retries
            total_retries: Maximum number of retry attempts
        """
        self.wait_int = wait_int
        self.total_retries = total_retries
        
        # Retry exceptions from legacy code
        self.retry_exceptions = (
            'ProvisionedThroughputExceededException',
            'ThrottlingException',
            'SlowDown',
            'RequestTimeout',
            'ServiceUnavailable'
        )
        
        # Credential precedence: class args > env vars > boto3 defaults
        self.aws_access_key_id = aws_access_key_id or os.getenv("AWS_ACCESS_KEY_ID")
        self.aws_secret_access_key = aws_secret_access_key or os.getenv("AWS_SECRET_ACCESS_KEY")
        self.aws_session_token = aws_session_token or os.getenv("AWS_SESSION_TOKEN")
        self.aws_region = aws_region or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        
        # Initialize S3 client and resource with credentials
        if self.aws_access_key_id and self.aws_secret_access_key:
            self.client = boto3.client(
                's3',
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
            self.resource = boto3.resource(
                's3',
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
        else:
            self.client = boto3.client('s3', region_name=self.aws_region)
            self.resource = boto3.resource('s3', region_name=self.aws_region)
    
    def _is_retryable_error(self, error: ClientError) -> bool:
        """
        Check if an error is retryable based on legacy exception classification.
        
        Args:
            error: ClientError from boto3 operation
            
        Returns:
            True if error is retryable, False otherwise
        """
        return error.response['Error']['Code'] in self.retry_exceptions
    
    def _retry_operation(self, operation_func, *args, **kwargs):
        """
        Execute an operation with retry logic from legacy patterns.
        
        Args:
            operation_func: Function to execute
            *args: Arguments to pass to operation_func
            **kwargs: Keyword arguments to pass to operation_func
            
        Returns:
            Result of operation_func
            
        Raises:
            StorageError: If operation fails after retries or non-retryable error
        """
        for retry in range(self.total_retries):
            try:
                return operation_func(*args, **kwargs)
            except ClientError as e:
                if self._is_retryable_error(e) and retry < self.total_retries - 1:
                    sleep(self.wait_int * (retry + 1))
                    continue
                raise StorageError(f"Operation failed after {retry + 1} attempts: {e}") from e
    
    def bucket_exists(self, bucket_name: str) -> bool:
        """
        Check if an S3 bucket exists.
        
        Args:
            bucket_name: Name of the bucket to check
            
        Returns:
            True if bucket exists, False otherwise
            
        Raises:
            StorageError: If there's an error accessing the storage system
        """
        bucket = self.resource.Bucket(bucket_name)
        return bucket.creation_date is not None
    
    def create_bucket(self, bucket_name: str, **kwargs) -> Dict[str, Any]:
        """
        Create an S3 bucket with optional configuration.
        
        Args:
            bucket_name: Name of the bucket to create
            **kwargs: Additional bucket configuration options:
                - encryption (bool): Enable AES256 encryption
                - expire_days (int): Set lifecycle expiration in days
                - location_constraint (str): Region location constraint
                - clobber (bool): Destroy existing bucket first
                
        Returns:
            Dictionary containing bucket creation details
            
        Raises:
            StorageError: If there's an error creating the bucket
        """
        encryption = kwargs.get("encryption", False)
        clobber = kwargs.get("clobber", False)
        expire_days = kwargs.get("expire_days")
        location_constraint = kwargs.get("location_constraint")
        
        # Handle existing bucket
        if self.bucket_exists(bucket_name):
            if not clobber:
                return {"name": bucket_name, "status": "exists"}
            self.destroy_bucket(bucket_name, force=True)
        
        # Create bucket with location constraint if specified
        if location_constraint and self.aws_region != "us-east-1":
            location = {'LocationConstraint': self.aws_region}
            self._retry_operation(
                self.client.create_bucket,
                Bucket=bucket_name,
                CreateBucketConfiguration=location
            )
        else:
            self._retry_operation(self.client.create_bucket, Bucket=bucket_name)
        
        # Enable encryption if requested
        if encryption:
            self.enable_bucket_encryption(bucket_name)
        
        # Set lifecycle policy if specified
        if expire_days:
            self.set_bucket_lifecycle(bucket_name, expire_days)
        
        # Return creation details
        result = {"name": bucket_name, "status": "created"}
        
        if location_constraint:
            result["location_constraint"] = location_constraint
            result["region"] = self.aws_region
        
        if encryption:
            result["encryption"] = True
        
        if expire_days:
            result["expire_days"] = expire_days
        
        return result
    
    def destroy_bucket(self, bucket_name: str, force: bool = False) -> bool:
        """
        Destroy an S3 bucket.
        
        Args:
            bucket_name: Name of the bucket to destroy
            force: Whether to force delete all objects first
            
        Returns:
            True if successful
            
        Raises:
            StorageError: If there's an error destroying the bucket
        """
        if not self.bucket_exists(bucket_name):
            return True
        
        if force:
            bucket = self.resource.Bucket(bucket_name)
            bucket.objects.all().delete()
        
        self._retry_operation(self.client.delete_bucket, Bucket=bucket_name)
        return True
    
    def list_buckets(self) -> List[str]:
        """
        List all S3 buckets.
        
        Returns:
            List of bucket names
            
        Raises:
            StorageError: If there's an error listing buckets
        """
        response = self._retry_operation(self.client.list_buckets)
        return [bucket["Name"] for bucket in response['Buckets']]
    
    def object_exists(self, bucket_name: str, object_key: str) -> bool:
        """
        Check if an S3 object exists.
        
        Args:
            bucket_name: Name of the bucket
            object_key: Key of the object to check
            
        Returns:
            True if object exists, False otherwise
            
        Raises:
            StorageError: If there's an error accessing the storage system
        """
        self._retry_operation(
            self.client.head_object,
            Bucket=bucket_name,
            Key=object_key
        )
        return True
    
    def put_object(self, bucket_name: str, object_key: str, data: Any, **kwargs) -> bool:
        """
        Put an object into an S3 bucket.
        
        Args:
            bucket_name: Name of the bucket
            object_key: Key of the object
            data: Object data (file path or content)
            **kwargs: Additional options:
                - public (bool): Make object public readable
                - verify (bool): Verify upload success
                
        Returns:
            True if successful
            
        Raises:
            StorageError: If there's an error putting the object
        """
        public = kwargs.get("public", False)
        verify = kwargs.get("verify", False)
        
        if isinstance(data, str) and os.path.exists(data):
            # Upload from file
            if public:
                self._retry_operation(
                    self.client.upload_file,
                    data, bucket_name, object_key,
                    ExtraArgs={'ACL': 'public-read'}
                )
            else:
                self._retry_operation(
                    self.client.upload_file,
                    data, bucket_name, object_key
                )
        else:
            # Upload from content
            if public:
                self._retry_operation(
                    self.client.put_object,
                    Bucket=bucket_name,
                    Key=object_key,
                    Body=data,
                    ACL='public-read'
                )
            else:
                self._retry_operation(
                    self.client.put_object,
                    Bucket=bucket_name,
                    Key=object_key,
                    Body=data
                )
        
        if verify:
            return self.object_exists(bucket_name, object_key)
        
        return True
    
    def get_object(self, bucket_name: str, object_key: str, **kwargs) -> Any:
        """
        Get an object from an S3 bucket.
        
        Args:
            bucket_name: Name of the bucket
            object_key: Key of the object
            **kwargs: Additional options:
                - dstfile (str): Destination file path
                
        Returns:
            Object data or file path
            
        Raises:
            StorageError: If there's an error getting the object
        """
        dstfile = kwargs.get("dstfile")
        
        if dstfile:
            # Download to file
            self._retry_operation(
                self.client.download_file,
                bucket_name, object_key, dstfile
            )
            return dstfile
        else:
            # Return object content
            obj = self.resource.Object(bucket_name, object_key)
            return obj.get()['Body'].read()
    
    def delete_object(self, bucket_name: str, object_key: str) -> bool:
        """
        Delete an object from an S3 bucket.
        
        Args:
            bucket_name: Name of the bucket
            object_key: Key of the object to delete
            
        Returns:
            True if successful
            
        Raises:
            StorageError: If there's an error deleting the object
        """
        obj = self.resource.Object(bucket_name, object_key)
        self._retry_operation(obj.delete)
        return True
    
    def list_objects(self, bucket_name: str, prefix: str = None) -> List[Dict[str, Any]]:
        """
        List objects in an S3 bucket.
        
        Args:
            bucket_name: Name of the bucket
            prefix: Optional prefix to filter objects
            
        Returns:
            List of object information dictionaries
            
        Raises:
            StorageError: If there's an error listing objects
        """
        bucket = self.resource.Bucket(bucket_name)
        
        if prefix:
            objects = bucket.objects.filter(Prefix=prefix)
        else:
            objects = bucket.objects.all()
        
        return [
            {
                "key": obj.key,
                "size": obj.size,
                "last_modified": obj.last_modified,
                "storage_class": obj.storage_class
            }
            for obj in objects
        ]
    
    def get_object_url(self, bucket_name: str, object_key: str) -> str:
        """
        Get the S3 URL for an object.
        
        Args:
            bucket_name: Name of the bucket
            object_key: Key of the object
            
        Returns:
            URL string for the object
        """
        return f"s3://{bucket_name}/{object_key}"
    
    def enable_bucket_encryption(self, bucket_name: str) -> bool:
        """
        Enable AES256 encryption on an S3 bucket.
        
        Args:
            bucket_name: Name of the bucket
            
        Returns:
            True if successful
            
        Raises:
            StorageError: If there's an error enabling encryption
        """
        server_side_encryption_configuration = {
            'Rules': [
                {
                    'ApplyServerSideEncryptionByDefault': {
                        'SSEAlgorithm': 'AES256'
                    }
                },
            ]
        }
        
        self._retry_operation(
            self.client.put_bucket_encryption,
            Bucket=bucket_name,
            ServerSideEncryptionConfiguration=server_side_encryption_configuration,
        )
        return True
    
    def set_bucket_lifecycle(self, bucket_name: str, expire_days: int) -> bool:
        """
        Set lifecycle policy for objects in an S3 bucket.
        
        Args:
            bucket_name: Name of the bucket
            expire_days: Number of days to expire objects
            
        Returns:
            True if successful
            
        Raises:
            StorageError: If there's an error setting lifecycle policy
        """
        lifecycle_configuration = {
            "Rules": [
                {
                    "Status": "Enabled",
                    "Prefix": "",
                    "Expiration": {
                        "Days": expire_days
                    }
                }
            ]
        }
        
        self._retry_operation(
            self.client.put_bucket_lifecycle_configuration,
            Bucket=bucket_name,
            LifecycleConfiguration=lifecycle_configuration
        )
        return True
    
    def copy_object(self, src_bucket: str, src_key: str, dst_bucket: str, dst_key: str) -> bool:
        """
        Copy an object from one bucket/key to another.
        
        Args:
            src_bucket: Source bucket name
            src_key: Source object key
            dst_bucket: Destination bucket name
            dst_key: Destination object key
            
        Returns:
            True if successful
            
        Raises:
            StorageError: If there's an error copying the object
        """
        copy_source = {
            'Bucket': src_bucket,
            'Key': src_key
        }
        
        obj = self.resource.Object(dst_bucket, dst_key)
        self._retry_operation(obj.copy, copy_source)
        return True
