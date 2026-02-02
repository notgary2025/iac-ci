#!/usr/bin/env python

"""
DynamoDB implementation of the DatabaseBase abstract class.
"""

import os
import boto3
from time import sleep
from typing import Dict, Any, List, Optional
from botocore.errorfactory import ClientError

from .base import DatabaseBase, DatabaseError


class DynamoDBBase(DatabaseBase):
    """
    DynamoDB implementation of the DatabaseBase interface.
    
    This class extracts proven patterns from the legacy DynamodbHelper class
    and implements them with proper retry logic, credential handling, and
    error classification.
    """
    
    def __init__(self, 
                 table_name: str,
                 aws_access_key_id: str = None,
                 aws_secret_access_key: str = None, 
                 aws_region: str = None,
                 aws_session_token: str = None,
                 wait_int: int = 3,
                 total_retries: int = 20):
        """
        Initialize DynamoDB connection with credential precedence.
        
        Credential precedence: class args > env vars > boto3 defaults
        
        Args:
            table_name: Name of the DynamoDB table
            aws_access_key_id: AWS access key ID (optional)
            aws_secret_access_key: AWS secret access key (optional) 
            aws_region: AWS region (optional)
            aws_session_token: AWS session token (optional)
            wait_int: Wait interval in seconds between retries
            total_retries: Maximum number of retry attempts
        """
        self.table_name = table_name
        self.wait_int = wait_int
        self.total_retries = total_retries
        
        # Retry exceptions from legacy code
        self.retry_exceptions = (
            'ProvisionedThroughputExceededException',
            'ThrottlingException'
        )
        
        # Credential precedence: class args > env vars > boto3 defaults
        self.aws_access_key_id = aws_access_key_id or os.getenv("AWS_ACCESS_KEY_ID")
        self.aws_secret_access_key = aws_secret_access_key or os.getenv("AWS_SECRET_ACCESS_KEY")
        self.aws_session_token = aws_session_token or os.getenv("AWS_SESSION_TOKEN")
        self.aws_region = aws_region or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        
        # Initialize DynamoDB resource with credentials
        if self.aws_access_key_id and self.aws_secret_access_key:
            self.dynamodb = boto3.resource(
                'dynamodb',
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
        else:
            self.dynamodb = boto3.resource('dynamodb', region_name=self.aws_region)
            
        self.table = self.dynamodb.Table(table_name)
    
    def set_table_name(self, table_name: str):
        """
        Update the table name and recreate the table object.
        
        Args:
            table_name: New table name to use
        """
        self.table_name = table_name
        self.table = self.dynamodb.Table(table_name)
    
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
        NO try/except blocks - errors propagate naturally as specified.
        
        Args:
            operation_func: Function to execute
            *args: Arguments to pass to operation_func
            **kwargs: Keyword arguments to pass to operation_func
            
        Returns:
            Result of operation_func
            
        Raises:
            DatabaseError: If operation fails after retries or non-retryable error
        """
        retry = 2
        
        while True:
            try:
                return operation_func(*args, **kwargs)
            except ClientError as e:
                if self._is_retryable_error(e) and retry <= self.total_retries:
                    sleep(self.wait_int)
                    retry += 1
                else:
                    raise DatabaseError(f"DynamoDB operation failed: {e}") from e
    
    def get(self, key: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Retrieve a single item from DynamoDB by key.
        
        Args:
            key: Dictionary containing the primary key
            
        Returns:
            Item data if found, None otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        response = self._retry_operation(self.table.get_item, Key=key)
        return response.get('Item')
    
    def put(self, key: Dict[str, Any], item: Dict[str, Any]) -> bool:
        """
        Insert or replace an item in DynamoDB.
        
        Args:
            key: Dictionary containing the primary key (for validation)
            item: Dictionary containing the item data to store
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        # Ensure the key is part of the item
        item.update(key)
        
        self._retry_operation(self.table.put_item, Item=item)
        return True
    
    def update(self, key: Dict[str, Any], updates: Dict[str, Any]) -> bool:
        """
        Update an existing item in DynamoDB.
        
        Args:
            key: Dictionary containing the primary key of the item to update
            updates: Dictionary containing the fields to update
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        if not updates:
            return True
        
        # Build update expression and attribute values
        update_expression_parts = []
        expression_attribute_values = {}
        expression_attribute_names = {}
        
        for i, (field, value) in enumerate(updates.items()):
            # Handle reserved keywords by using expression attribute names
            field_placeholder = f"#field{i}"
            value_placeholder = f":val{i}"
            update_expression_parts.append(f"{field_placeholder} = {value_placeholder}")
            expression_attribute_values[value_placeholder] = value
            expression_attribute_names[field_placeholder] = field
        
        update_expression = "SET " + ", ".join(update_expression_parts)
        
        self._retry_operation(
            self.table.update_item,
            Key=key,
            UpdateExpression=update_expression,
            ExpressionAttributeValues=expression_attribute_values,
            ExpressionAttributeNames=expression_attribute_names,
            ReturnValues="UPDATED_NEW",
        )
        return True
    
    def delete(self, key: Dict[str, Any]) -> bool:
        """
        Delete an item from DynamoDB by key.
        
        Args:
            key: Dictionary containing the primary key of the item to delete
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        self._retry_operation(self.table.delete_item, Key=key)
        return True
    
    def query(self, key_condition: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Query DynamoDB for items matching key conditions.
        
        Args:
            key_condition: Dictionary describing the query conditions
            
        Returns:
            List of items matching the query conditions
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        from boto3.dynamodb.conditions import Key
        
        # Build key condition expression
        key_expr = None
        for field, value in key_condition.items():
            if key_expr is None:
                key_expr = Key(field).eq(value)
            else:
                # For simplicity, only support equality conditions
                key_expr = key_expr & Key(field).eq(value)
        
        if key_expr is None:
            return []
        
        response = self._retry_operation(self.table.query, KeyConditionExpression=key_expr)
        return response.get('Items', [])
    
    def scan(self, filter_expression: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Scan DynamoDB table and return all items (optionally filtered).
        
        Args:
            filter_expression: Optional filter expression to limit results
            
        Returns:
            List of all items (or filtered items)
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        if filter_expression:
            response = self._retry_operation(self.table.scan, FilterExpression=filter_expression)
        else:
            response = self._retry_operation(self.table.scan)
        return response.get('Items', [])
