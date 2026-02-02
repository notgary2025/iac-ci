#!/usr/bin/env python

"""
Tests for DynamoDBBase implementation.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from botocore.errorfactory import ClientError

from src.database.dynamo_base import DynamoDBBase, DatabaseError


class TestDynamoDBBase:
    """Test cases for DynamoDBBase class."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.table_name = "test-table"
        self.aws_access_key_id = "test_access_key"
        self.aws_secret_access_key = "test_secret_key"
        self.aws_region = "us-east-1"
        
    @patch('src.database.dynamo_base.boto3.resource')
    def test_init_with_credentials(self, mock_boto3_resource):
        """Test initialization with provided credentials."""
        mock_resource = Mock()
        mock_boto3_resource.return_value = mock_resource
        mock_table = Mock()
        mock_resource.Table.return_value = mock_table
        
        db = DynamoDBBase(
            table_name=self.table_name,
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
            aws_region=self.aws_region
        )
        
        mock_boto3_resource.assert_called_once_with(
            'dynamodb',
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
            aws_session_token=None,
            region_name=self.aws_region
        )
        
        assert db.table_name == self.table_name
        assert db.aws_access_key_id == self.aws_access_key_id
        assert db.aws_secret_access_key == self.aws_secret_access_key
        assert db.aws_region == self.aws_region
        assert db.wait_int == 3
        assert db.total_retries == 20
    
    @patch('src.database.dynamo_base.boto3.resource')
    @patch.dict('os.environ', {
        'AWS_ACCESS_KEY_ID': 'env_access_key',
        'AWS_SECRET_ACCESS_KEY': 'env_secret_key',
        'AWS_DEFAULT_REGION': 'us-west-2'
    })
    def test_init_with_env_credentials(self, mock_boto3_resource):
        """Test initialization with environment credentials."""
        mock_resource = Mock()
        mock_boto3_resource.return_value = mock_resource
        mock_table = Mock()
        mock_resource.Table.return_value = mock_table
        
        db = DynamoDBBase(table_name=self.table_name)
        
        mock_boto3_resource.assert_called_once_with(
            'dynamodb',
            aws_access_key_id='env_access_key',
            aws_secret_access_key='env_secret_key',
            aws_session_token=None,
            region_name='us-west-2'
        )
        
        assert db.aws_access_key_id == 'env_access_key'
        assert db.aws_secret_access_key == 'env_secret_key'
        assert db.aws_region == 'us-west-2'
    
    @patch('src.database.dynamo_base.boto3.resource')
    def test_init_with_default_region(self, mock_boto3_resource):
        """Test initialization with default region."""
        mock_resource = Mock()
        mock_boto3_resource.return_value = mock_resource
        mock_table = Mock()
        mock_resource.Table.return_value = mock_table
        
        db = DynamoDBBase(table_name=self.table_name)
        
        mock_boto3_resource.assert_called_once_with(
            'dynamodb',
            aws_access_key_id=None,
            aws_secret_access_key=None,
            aws_session_token=None,
            region_name='us-east-1'
        )
        
        assert db.aws_region == 'us-east-1'
    
    def test_is_retryable_error(self):
        """Test retryable error classification."""
        db = DynamoDBBase(table_name=self.table_name)
        
        # Test retryable errors
        retryable_errors = [
            'ProvisionedThroughputExceededException',
            'ThrottlingException'
        ]
        
        for error_code in retryable_errors:
            error = Mock()
            error.response = {'Error': {'Code': error_code}}
            assert db._is_retryable_error(error) is True
        
        # Test non-retryable error
        error = Mock()
        error.response = {'Error': {'Code': 'ValidationException'}}
        assert db._is_retryable_error(error) is False
    
    @patch('src.database.dynamo_base.sleep')
    def test_retry_operation_success(self, mock_sleep):
        """Test successful retry operation."""
        db = DynamoDBBase(table_name=self.table_name)
        
        mock_func = Mock(return_value="success")
        
        result = db._retry_operation(mock_func, "arg1", kwarg1="value1")
        
        assert result == "success"
        mock_func.assert_called_once_with("arg1", kwarg1="value1")
        mock_sleep.assert_not_called()
    
    @patch('src.database.dynamo_base.sleep')
    def test_retry_operation_with_retry(self, mock_sleep):
        """Test retry operation with retryable error."""
        db = DynamoDBBase(table_name=self.table_name, total_retries=2)
        
        # Create retryable error
        error = Mock()
        error.response = {'Error': {'Code': 'ProvisionedThroughputExceededException'}}
        
        mock_func = Mock(side_effect=[error, "success"])
        
        result = db._retry_operation(mock_func)
        
        assert result == "success"
        assert mock_func.call_count == 2
        mock_sleep.assert_called_once_with(3)
    
    @patch('src.database.dynamo_base.sleep')
    def test_retry_operation_max_retries(self, mock_sleep):
        """Test retry operation exceeding max retries."""
        db = DynamoDBBase(table_name=self.table_name, total_retries=2)
        
        # Create retryable error
        error = Mock()
        error.response = {'Error': {'Code': 'ProvisionedThroughputExceededException'}}
        
        mock_func = Mock(side_effect=error)
        
        with pytest.raises(DatabaseError, match="FAILED mock_func after 2 retries"):
            db._retry_operation(mock_func)
        
        assert mock_func.call_count == 3  # Initial + 2 retries
        assert mock_sleep.call_count == 2
    
    def test_retry_operation_non_retryable_error(self):
        """Test retry operation with non-retryable error."""
        db = DynamoDBBase(table_name=self.table_name)
        
        # Create non-retryable error
        error = Mock()
        error.response = {'Error': {'Code': 'ValidationException'}}
        
        mock_func = Mock(side_effect=error)
        
        with pytest.raises(DatabaseError, match="Non-retryable error"):
            db._retry_operation(mock_func)
        
        mock_func.assert_called_once()
    
    def test_get_success(self):
        """Test successful get operation."""
        db = DynamoDBBase(table_name=self.table_name)
        db._retry_operation = Mock(return_value={'Item': {'_id': 'test', 'data': 'value'}})
        
        key = {'_id': 'test'}
        result = db.get(key)
        
        assert result == {'_id': 'test', 'data': 'value'}
        db._retry_operation.assert_called_once_with(db.table.get_item, Key=key)
    
    def test_get_item_not_found(self):
        """Test get operation when item not found."""
        db = DynamoDBBase(table_name=self.table_name)
        db._retry_operation = Mock(return_value={})
        
        key = {'_id': 'test'}
        result = db.get(key)
        
        assert result is None
    
    def test_get_client_error_not_found(self):
        """Test get operation with ResourceNotFoundException."""
        db = DynamoDBBase(table_name=self.table_name)
        
        error = Mock()
        error.response = {'Error': {'Code': 'ResourceNotFoundException'}}
        db._retry_operation = Mock(side_effect=error)
        
        key = {'_id': 'test'}
        result = db.get(key)
        
        assert result is None
    
    def test_get_client_error_other(self):
        """Test get operation with other ClientError."""
        db = DynamoDBBase(table_name=self.table_name)
        
        error = Mock()
        error.response = {'Error': {'Code': 'ValidationException', 'Message': 'Invalid key'}}
        db._retry_operation = Mock(side_effect=error)
        
        key = {'_id': 'test'}
        
        with pytest.raises(DatabaseError, match="Error getting item"):
            db.get(key)
    
    def test_put_success(self):
        """Test successful put operation."""
        db = DynamoDBBase(table_name=self.table_name)
        db._retry_operation = Mock()
        
        key = {'_id': 'test'}
        item = {'data': 'value'}
        
        result = db.put(key, item)
        
        assert result is True
        db._retry_operation.assert_called_once_with(db.table.put_item, Item={'_id': 'test', 'data': 'value'})
    
    def test_put_client_error(self):
        """Test put operation with ClientError."""
        db = DynamoDBBase(table_name=self.table_name)
        
        error = Mock()
        error.response = {'Error': {'Code': 'ValidationException', 'Message': 'Invalid item'}}
        db._retry_operation = Mock(side_effect=error)
        
        key = {'_id': 'test'}
        item = {'data': 'value'}
        
        with pytest.raises(DatabaseError, match="Error putting item"):
            db.put(key, item)
    
    def test_update_success(self):
        """Test successful update operation."""
        db = DynamoDBBase(table_name=self.table_name)
        db._retry_operation = Mock()
        
        key = {'_id': 'test'}
        updates = {'field1': 'value1', 'field2': 'value2'}
        
        result = db.update(key, updates)
        
        assert result is True
        db._retry_operation.assert_called_once()
        
        # Check the call arguments
        call_args = db._retry_operation.call_args
        assert call_args[0][0] == db.table.update_item
        assert call_args[1]['Key'] == key
        assert 'SET field1 = :val0, field2 = :val1' in call_args[1]['UpdateExpression']
        assert call_args[1]['ExpressionAttributeValues'] == {':val0': 'value1', ':val1': 'value2'}
    
    def test_update_empty_updates(self):
        """Test update operation with empty updates."""
        db = DynamoDBBase(table_name=self.table_name)
        db._retry_operation = Mock()
        
        key = {'_id': 'test'}
        updates = {}
        
        result = db.update(key, updates)
        
        assert result is True
        db._retry_operation.assert_not_called()
    
    def test_update_client_error(self):
        """Test update operation with ClientError."""
        db = DynamoDBBase(table_name=self.table_name)
        
        error = Mock()
        error.response = {'Error': {'Code': 'ValidationException', 'Message': 'Invalid update'}}
        db._retry_operation = Mock(side_effect=error)
        
        key = {'_id': 'test'}
        updates = {'field1': 'value1'}
        
        with pytest.raises(DatabaseError, match="Error updating item"):
            db.update(key, updates)
    
    def test_delete_success(self):
        """Test successful delete operation."""
        db = DynamoDBBase(table_name=self.table_name)
        db._retry_operation = Mock()
        
        key = {'_id': 'test'}
        
        result = db.delete(key)
        
        assert result is True
        db._retry_operation.assert_called_once_with(db.table.delete_item, Key=key)
    
    def test_delete_client_error(self):
        """Test delete operation with ClientError."""
        db = DynamoDBBase(table_name=self.table_name)
        
        error = Mock()
        error.response = {'Error': {'Code': 'ValidationException', 'Message': 'Invalid key'}}
        db._retry_operation = Mock(side_effect=error)
        
        key = {'_id': 'test'}
        
        with pytest.raises(DatabaseError, match="Error deleting item"):
            db.delete(key)
    
    def test_query_success(self):
        """Test successful query operation."""
        db = DynamoDBBase(table_name=self.table_name)
        db._retry_operation = Mock(return_value={'Items': [{'_id': 'test1'}, {'_id': 'test2'}]})
        
        key_condition = {'field1': 'value1'}
        
        with patch('src.database.dynamo_base.Key') as mock_key:
            mock_key.return_value.eq.return_value = Mock()
            
            result = db.query(key_condition)
            
            assert result == [{'_id': 'test1'}, {'_id': 'test2'}]
            db._retry_operation.assert_called_once()
            mock_key.assert_called()
    
    def test_query_empty_condition(self):
        """Test query operation with empty condition."""
        db = DynamoDBBase(table_name=self.table_name)
        
        result = db.query({})
        
        assert result == []
    
    def test_query_client_error(self):
        """Test query operation with ClientError."""
        db = DynamoDBBase(table_name=self.table_name)
        
        error = Mock()
        error.response = {'Error': {'Code': 'ValidationException', 'Message': 'Invalid query'}}
        db._retry_operation = Mock(side_effect=error)
        
        key_condition = {'field1': 'value1'}
        
        with patch('src.database.dynamo_base.Key'):
            with pytest.raises(DatabaseError, match="Error querying"):
                db.query(key_condition)
    
    def test_scan_success(self):
        """Test successful scan operation."""
        db = DynamoDBBase(table_name=self.table_name)
        db._retry_operation = Mock(return_value={'Items': [{'_id': 'test1'}, {'_id': 'test2'}]})
        
        result = db.scan()
        
        assert result == [{'_id': 'test1'}, {'_id': 'test2'}]
        db._retry_operation.assert_called_once_with(db.table.scan)
    
    def test_scan_with_filter(self):
        """Test scan operation with filter."""
        db = DynamoDBBase(table_name=self.table_name)
        db._retry_operation = Mock(return_value={'Items': []})
        
        filter_expression = Mock()
        
        result = db.scan(filter_expression=filter_expression)
        
        assert result == []
        db._retry_operation.assert_called_once_with(db.table.scan, FilterExpression=filter_expression)
    
    def test_scan_client_error(self):
        """Test scan operation with ClientError."""
        db = DynamoDBBase(table_name=self.table_name)
        
        error = Mock()
        error.response = {'Error': {'Code': 'ValidationException', 'Message': 'Invalid scan'}}
        db._retry_operation = Mock(side_effect=error)
        
        with pytest.raises(DatabaseError, match="Error scanning"):
            db.scan()
