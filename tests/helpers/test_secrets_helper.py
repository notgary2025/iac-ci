#!/usr/bin/env python

"""
Tests for SecretsManagerHelper class functionality.
"""

import pytest
from unittest.mock import Mock, patch
import json
from botocore.exceptions import ClientError

from src.helpers.secrets_helper import SecretsManagerHelper


class TestSecretsManagerHelper:
    """Test cases for SecretsManagerHelper class."""
    
    @pytest.fixture
    def secrets_helper(self):
        """Create a SecretsManagerHelper instance for testing."""
        with patch('boto3.client'):
            return SecretsManagerHelper(
                aws_access_key_id="test_access_key",
                aws_secret_access_key="test_secret_key",
                aws_region="us-east-1"
            )
    
    def test_init_with_credentials(self):
        """Test initialization with AWS credentials."""
        with patch('boto3.client') as mock_boto3:
            helper = SecretsManagerHelper(
                aws_access_key_id="test_key",
                aws_secret_access_key="test_secret",
                aws_region="us-west-2"
            )
            
            assert helper.aws_access_key_id == "test_key"
            assert helper.aws_secret_access_key == "test_secret"
            assert helper.aws_region == "us-west-2"
            mock_boto3.assert_called_once()
    
    def test_init_without_credentials(self):
        """Test initialization without AWS credentials."""
        with patch('boto3.client') as mock_boto3:
            helper = SecretsManagerHelper()
            
            assert helper.aws_region == "us-east-1"
            mock_boto3.assert_called_once_with('secretsmanager', region_name='us-east-1')
    
    def test_get_secret_success(self, secrets_helper):
        """Test successful secret retrieval."""
        mock_response = {
            'SecretString': '{"username": "testuser", "password": "testpass"}'
        }
        
        with patch.object(secrets_helper.secrets_client, 'get_secret_value', return_value=mock_response):
            result = secrets_helper.get_secret("test-secret")
            
            assert result == {"username": "testuser", "password": "testpass"}
    
    def test_get_secret_no_secret_string(self, secrets_helper):
        """Test secret retrieval when SecretString is missing."""
        mock_response = {'SecretBinary': b'binary_data'}
        
        with patch.object(secrets_helper.secrets_client, 'get_secret_value', return_value=mock_response):
            with pytest.raises(ValueError, match="does not contain SecretString"):
                secrets_helper.get_secret("test-secret")
    
    def test_get_secret_invalid_json(self, secrets_helper):
        """Test secret retrieval with invalid JSON."""
        mock_response = {
            'SecretString': 'invalid json content'
        }
        
        with patch.object(secrets_helper.secrets_client, 'get_secret_value', return_value=mock_response):
            with pytest.raises(ValueError, match="invalid JSON"):
                secrets_helper.get_secret("test-secret")
    
    def test_get_secret_not_json_object(self, secrets_helper):
        """Test secret retrieval when JSON is not an object."""
        mock_response = {
            'SecretString': '["array", "value"]'
        }
        
        with patch.object(secrets_helper.secrets_client, 'get_secret_value', return_value=mock_response):
            with pytest.raises(ValueError, match="not a valid JSON object"):
                secrets_helper.get_secret("test-secret")
    
    def test_get_secret_resource_not_found(self, secrets_helper):
        """Test secret retrieval when secret is not found."""
        error_response = {'Error': {'Code': 'ResourceNotFoundException'}}
        
        with patch.object(secrets_helper.secrets_client, 'get_secret_value') as mock_get:
            mock_get.side_effect = ClientError(error_response, 'GetSecretValue')
            
            with pytest.raises(ClientError, match="not found"):
                secrets_helper.get_secret("nonexistent-secret")
    
    def test_get_secret_invalid_request(self, secrets_helper):
        """Test secret retrieval with invalid request."""
        error_response = {'Error': {'Code': 'InvalidRequestException'}}
        
        with patch.object(secrets_helper.secrets_client, 'get_secret_value') as mock_get:
            mock_get.side_effect = ClientError(error_response, 'GetSecretValue')
            
            with pytest.raises(ClientError, match="Invalid request"):
                secrets_helper.get_secret("invalid-secret")
    
    def test_get_secret_binary_success(self, secrets_helper):
        """Test successful binary secret retrieval."""
        mock_response = {
            'SecretBinary': b'binary_secret_data'
        }
        
        with patch.object(secrets_helper.secrets_client, 'get_secret_value', return_value=mock_response):
            result = secrets_helper.get_secret_binary("test-binary-secret")
            
            assert result == b'binary_secret_data'
    
    def test_get_secret_binary_no_secret_binary(self, secrets_helper):
        """Test binary secret retrieval when SecretBinary is missing."""
        mock_response = {'SecretString': '{"key": "value"}'}
        
        with patch.object(secrets_helper.secrets_client, 'get_secret_value', return_value=mock_response):
            with pytest.raises(ValueError, match="does not contain SecretBinary"):
                secrets_helper.get_secret_binary("test-secret")
    
    def test_combine_secrets_success(self, secrets_helper):
        """Test successful combination of multiple secrets."""
        secret1_data = {"db_host": "localhost", "db_port": "5432"}
        secret2_data = {"db_user": "admin", "db_password": "secret"}
        
        with patch.object(secrets_helper, 'get_secret') as mock_get:
            mock_get.side_effect = [secret1_data, secret2_data]
            
            result = secrets_helper.combine_secrets(["secret1", "secret2"])
            
            assert result == {
                "db_host": "localhost",
                "db_port": "5432",
                "db_user": "admin",
                "db_password": "secret"
            }
            assert mock_get.call_count == 2
    
    def test_combine_secrets_override(self, secrets_helper):
        """Test secret combination with value overriding."""
        secret1_data = {"db_host": "old-host", "db_port": "5432"}
        secret2_data = {"db_host": "new-host", "db_user": "admin"}
        
        with patch.object(secrets_helper, 'get_secret') as mock_get:
            mock_get.side_effect = [secret1_data, secret2_data]
            
            result = secrets_helper.combine_secrets(["secret1", "secret2"])
            
            assert result == {
                "db_host": "new-host",  # Overridden by secret2
                "db_port": "5432",
                "db_user": "admin"
            }
    
    def test_combine_secrets_failure(self, secrets_helper):
        """Test secret combination with retrieval failure."""
        with patch.object(secrets_helper, 'get_secret') as mock_get:
            mock_get.side_effect = Exception("Secret retrieval failed")
            
            with pytest.raises(ClientError, match="Failed to retrieve or process secret"):
                secrets_helper.combine_secrets(["secret1"])
    
    def test_list_secrets_by_prefix_success(self, secrets_helper):
        """Test successful listing of secrets by prefix."""
        mock_response = {
            'SecretList': [
                {'Name': 'iac-ci/test/secret1'},
                {'Name': 'iac-ci/test/secret2'},
                {'Name': 'iac-ci/test/secret3'}
            ]
        }
        
        with patch.object(secrets_helper.secrets_client, 'list_secrets', return_value=mock_response):
            result = secrets_helper.list_secrets_by_prefix('iac-ci/test')
            
            assert result == ['iac-ci/test/secret1', 'iac-ci/test/secret2', 'iac-ci/test/secret3']
    
    def test_list_secrets_by_prefix_failure(self, secrets_helper):
        """Test listing secrets by prefix with failure."""
        with patch.object(secrets_helper.secrets_client, 'list_secrets') as mock_list:
            mock_list.side_effect = ClientError({}, 'ListSecrets')
            
            with pytest.raises(ClientError, match="Failed to list secrets"):
                secrets_helper.list_secrets_by_prefix('test-prefix')
    
    def test_secret_exists_true(self, secrets_helper):
        """Test secret existence check when secret exists."""
        with patch.object(secrets_helper.secrets_client, 'describe_secret'):
            result = secrets_helper.secret_exists("existing-secret")
            assert result is True
    
    def test_secret_exists_false(self, secrets_helper):
        """Test secret existence check when secret doesn't exist."""
        error_response = {'Error': {'Code': 'ResourceNotFoundException'}}
        
        with patch.object(secrets_helper.secrets_client, 'describe_secret') as mock_describe:
            mock_describe.side_effect = ClientError(error_response, 'DescribeSecret')
            
            result = secrets_helper.secret_exists("nonexistent-secret")
            assert result is False
    
    def test_secret_exists_error(self, secrets_helper):
        """Test secret existence check with other error."""
        with patch.object(secrets_helper.secrets_client, 'describe_secret') as mock_describe:
            mock_describe.side_effect = ClientError({}, 'DescribeSecret')
            
            with pytest.raises(ClientError, match="Error checking secret existence"):
                secrets_helper.secret_exists("test-secret")
    
    def test_get_secret_version_success(self, secrets_helper):
        """Test successful retrieval of specific secret version."""
        mock_response = {
            'SecretString': '{"version": "v2", "data": "new"}'
        }
        
        with patch.object(secrets_helper.secrets_client, 'get_secret_value', return_value=mock_response):
            result = secrets_helper.get_secret_version("test-secret", "AWSPENDING")
            
            assert result == {"version": "v2", "data": "new"}
    
    def test_get_secret_version_no_secret_string(self, secrets_helper):
        """Test secret version retrieval when SecretString is missing."""
        mock_response = {'SecretBinary': b'binary_data'}
        
        with patch.object(secrets_helper.secrets_client, 'get_secret_value', return_value=mock_response):
            with pytest.raises(ValueError, match="no SecretString"):
                secrets_helper.get_secret_version("test-secret")
    
    def test_get_secret_version_failure(self, secrets_helper):
        """Test secret version retrieval with failure."""
        with patch.object(secrets_helper.secrets_client, 'get_secret_value') as mock_get:
            mock_get.side_effect = ClientError({}, 'GetSecretValue')
            
            with pytest.raises(ClientError, match="Failed to get secret"):
                secrets_helper.get_secret_version("test-secret")
