#!/usr/bin/env python

"""
Abstract base class for database implementations.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional


class DatabaseBase(ABC):
    """
    Abstract base class that defines the interface for all database implementations.
    
    This class provides a consistent interface for different database backends,
    allowing for easy swapping between implementations while maintaining
    the same API surface.
    """
    
    @abstractmethod
    def get(self, key: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Retrieve a single item from the database by key.
        
        Args:
            key: Dictionary containing the primary key of the item to retrieve
            
        Returns:
            The item data if found, None otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        pass
    
    @abstractmethod  
    def put(self, key: Dict[str, Any], item: Dict[str, Any]) -> bool:
        """
        Insert or replace an item in the database.
        
        Args:
            key: Dictionary containing the primary key
            item: Dictionary containing the item data to store
            
        Returns:
            True if successful, False otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        pass
        
    @abstractmethod
    def update(self, key: Dict[str, Any], updates: Dict[str, Any]) -> bool:
        """
        Update an existing item in the database.
        
        Args:
            key: Dictionary containing the primary key of the item to update
            updates: Dictionary containing the fields to update and their new values
            
        Returns:
            True if successful, False otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        pass
        
    @abstractmethod
    def delete(self, key: Dict[str, Any]) -> bool:
        """
        Delete an item from the database by key.
        
        Args:
            key: Dictionary containing the primary key of the item to delete
            
        Returns:
            True if successful, False otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        pass
        
    @abstractmethod
    def query(self, key_condition: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Query the database for items matching a key condition.
        
        Args:
            key_condition: Dictionary describing the query conditions
            
        Returns:
            List of items matching the query conditions
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        pass
        
    @abstractmethod
    def scan(self, filter_expression: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Scan the database and return all items (optionally filtered).
        
        Args:
            filter_expression: Optional filter expression to limit results
            
        Returns:
            List of all items (or filtered items if filter_expression provided)
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        pass


class DatabaseError(Exception):
    """
    Base exception class for database-related errors.
    """
    pass
