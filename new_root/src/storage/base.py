#!/usr/bin/env python

"""
Abstract base class for storage implementations.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional


class StorageError(Exception):
    """
    Custom exception for storage operations.
    
    This exception is raised when there's an error accessing storage systems,
    providing a consistent error interface across different storage backends.
    """
    pass


class StorageBase(ABC):
    """
    Abstract base class that defines the interface for all storage implementations.
    
    This class provides a consistent interface for different storage backends,
    allowing for easy swapping between implementations while maintaining
    the same API surface.
    """
    
    @abstractmethod
    def bucket_exists(self, bucket_name: str) -> bool:
        """
        Check if a storage bucket exists.
        
        Args:
            bucket_name: Name of the bucket to check
            
        Returns:
            True if bucket exists, False otherwise
            
        Raises:
            StorageError: If there's an error accessing the storage system
        """
        pass
    
    @abstractmethod
    def create_bucket(self, bucket_name: str, **kwargs) -> Dict[str, Any]:
        """
        Create a new storage bucket.
        
        Args:
            bucket_name: Name of the bucket to create
            **kwargs: Additional bucket configuration options
            
        Returns:
            Dictionary containing bucket creation details
            
        Raises:
            StorageError: If there's an error creating the bucket
        """
        pass
    
    @abstractmethod
    def destroy_bucket(self, bucket_name: str, force: bool = False) -> bool:
        """
        Destroy a storage bucket.
        
        Args:
            bucket_name: Name of the bucket to destroy
            force: Whether to force delete all objects first
            
        Returns:
            True if successful
            
        Raises:
            StorageError: If there's an error destroying the bucket
        """
        pass
    
    @abstractmethod
    def list_buckets(self) -> List[str]:
        """
        List all storage buckets.
        
        Returns:
            List of bucket names
            
        Raises:
            StorageError: If there's an error listing buckets
        """
        pass
    
    @abstractmethod
    def object_exists(self, bucket_name: str, object_key: str) -> bool:
        """
        Check if an object exists in a bucket.
        
        Args:
            bucket_name: Name of the bucket
            object_key: Key of the object to check
            
        Returns:
            True if object exists, False otherwise
            
        Raises:
            StorageError: If there's an error accessing the storage system
        """
        pass
    
    @abstractmethod
    def put_object(self, bucket_name: str, object_key: str, data: Any, **kwargs) -> bool:
        """
        Put an object into a bucket.
        
        Args:
            bucket_name: Name of the bucket
            object_key: Key of the object
            data: Object data (file path or content)
            **kwargs: Additional options
            
        Returns:
            True if successful
            
        Raises:
            StorageError: If there's an error putting the object
        """
        pass
    
    @abstractmethod
    def get_object(self, bucket_name: str, object_key: str, **kwargs) -> Any:
        """
        Get an object from a bucket.
        
        Args:
            bucket_name: Name of the bucket
            object_key: Key of the object
            **kwargs: Additional options
            
        Returns:
            Object data or file path
            
        Raises:
            StorageError: If there's an error getting the object
        """
        pass
    
    @abstractmethod
    def delete_object(self, bucket_name: str, object_key: str) -> bool:
        """
        Delete an object from a bucket.
        
        Args:
            bucket_name: Name of the bucket
            object_key: Key of the object to delete
            
        Returns:
            True if successful
            
        Raises:
            StorageError: If there's an error deleting the object
        """
        pass
    
    @abstractmethod
    def list_objects(self, bucket_name: str, prefix: str = None) -> List[Dict[str, Any]]:
        """
        List objects in a bucket.
        
        Args:
            bucket_name: Name of the bucket
            prefix: Optional prefix to filter objects
            
        Returns:
            List of object information dictionaries
            
        Raises:
            StorageError: If there's an error listing objects
        """
        pass
    
    @abstractmethod
    def get_object_url(self, bucket_name: str, object_key: str) -> str:
        """
        Get the URL for an object.
        
        Args:
            bucket_name: Name of the bucket
            object_key: Key of the object
            
        Returns:
            URL string for the object
        """
        pass
