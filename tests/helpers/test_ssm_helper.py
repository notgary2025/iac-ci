#!/usr/bin/env python

"""
Tests for SSMHelper class functionality.
"""

import pytest
from unittest.mock import Mock, patch, mock_open
import base64
import json
import os
from botocore.exceptions import ClientError

from src.helpers.ssm_helper import SSMHelper


class TestSSMHelper:
    """Test cases for SSMHelper class."""
    
    @pytest.fixture
    def ssm_helper(self):
        """Create an SSMHelper instance for testing."""
        env_vars = {}
        with patch('boto3.client'):
            return SSMHelper(
                env_vars=env_vars,
                aws_access_key_id="test_access_key",
                aws_secret_access_key="test_secret_key",
                aws_region="us-east-1"
            )
    
    def test_init_with_env_vars(self):
        """Test initialization with environment variables."""
        test_env_vars = {"EXISTING": "value"}
        with patch('boto3.client'):
            helper = SSMHelper(env_vars=test_env_vars)
            
            assert helper.env_vars == test_env_vars
    
    def test_init_without_env_vars(self):
        """Test initialization without environment variables."""
        with patch('boto3.client'):
            helper = SSMHelper()
            
            assert helper.env_vars == {}
    
    def test_get_and_parse_ssm_param_success(self, ssm_helper):
        """Test successful SSM parameter retrieval and parsing."""
        # Create test data
        test_data = {"KEY1": "value1", "KEY2": "value2"}
        encoded_data = base64.b64encode(json.dumps(test_data).encode()).decode()
        
        mock_response = {'Parameter': {'Value': encoded_data}}
        
        with patch.object(ssm_helper.ssm_client, 'get_parameter', return_value=mock_response):
            result = ssm_helper.get_and_parse_ssm_param("test-param")
            
            assert len(result) == 2
            assert "KEY1=value1" in result
            assert "KEY2=value2" in result
    
    def test_get_and_parse_ssm_param_with_insert(self, ssm_helper):
        """Test SSM parameter retrieval with insertion to env_vars."""
        test_data = {"KEY1": "value1", "KEY2": "value2"}
        encoded_data = base64.b64encode(json.dumps(test_data).encode()).decode()
        
        mock_response = {'Parameter': {'Value': encoded_data}}
        
        with patch.object(ssm_helper.ssm_client, 'get_parameter', return_value=mock_response):
            result = ssm_helper.get_and_parse_ssm_param("test-param", insert=True)
            
            assert len(result) == 2
            assert ssm_helper.env_vars["KEY1"] == "value1"
            assert ssm_helper.env_vars["KEY2"] == "value2"
    
    def test_get_and_parse_ssm_param_with_set_in_env(self, ssm_helper):
        """Test SSM parameter retrieval with setting in os.environ."""
        test_data = {"KEY1": "value1", "KEY2": "value2"}
        encoded_data = base64.b64encode(json.dumps(test_data).encode()).decode()
        
        mock_response = {'Parameter': {'Value': encoded_data}}
        
        with patch.object(ssm_helper.ssm_client, 'get_parameter', return_value=mock_response), \
             patch.dict(os.environ, {}, clear=True):
            
            ssm_helper.get_and_parse_ssm_param("test-param", set_in_env=True, insert=True)
            
            assert os.environ.get("KEY1") == "value1"
            assert os.environ.get("KEY2") == "value2"
    
    def test_get_and_parse_ssm_param_parameter_not_found(self, ssm_helper):
        """Test SSM parameter retrieval when parameter is not found."""
        error_response = {'Error': {'Code': 'ParameterNotFound'}}
        
        with patch.object(ssm_helper.ssm_client, 'get_parameter') as mock_get:
            mock_get.side_effect = ClientError(error_response, 'GetParameter')
            
            with pytest.raises(ClientError, match="not found"):
                ssm_helper.get_and_parse_ssm_param("nonexistent-param")
    
    def test_get_and_parse_ssm_param_invalid_name(self, ssm_helper):
        """Test SSM parameter retrieval with invalid parameter name."""
        error_response = {'Error': {'Code': 'InvalidParameterName'}}
        
        with patch.object(ssm_helper.ssm_client, 'get_parameter') as mock_get:
            mock_get.side_effect = ClientError(error_response, 'GetParameter')
            
            with pytest.raises(ClientError, match="Invalid parameter name"):
                ssm_helper.get_and_parse_ssm_param("invalid-param")
    
    def test_retrieve_ssm_parameters_success(self, ssm_helper):
        """Test successful retrieval of multiple SSM parameters."""
        test_data1 = {"KEY1": "value1"}
        test_data2 = {"KEY2": "value2"}
        encoded_data1 = base64.b64encode(json.dumps(test_data1).encode()).decode()
        encoded_data2 = base64.b64encode(json.dumps(test_data2).encode()).decode()
        
        mock_response1 = {'Parameter': {'Value': encoded_data1}}
        mock_response2 = {'Parameter': {'Value': encoded_data2}}
        
        with patch.object(ssm_helper.ssm_client, 'get_parameter') as mock_get:
            mock_get.side_effect = [mock_response1, mock_response2]
            
            ssm_helper.retrieve_ssm_parameters(["param1", "param2"])
            
            assert ssm_helper.env_vars["KEY1"] == "value1"
            assert ssm_helper.env_vars["KEY2"] == "value2"
            assert mock_get.call_count == 2
    
    def test_retrieve_ssm_parameters_failure(self, ssm_helper):
        """Test SSM parameters retrieval with failure."""
        with patch.object(ssm_helper, 'get_and_parse_ssm_param') as mock_get:
            mock_get.side_effect = Exception("Retrieval failed")
            
            with pytest.raises(ClientError, match="Error retrieving parameter"):
                ssm_helper.retrieve_ssm_parameters(["param1"])
    
    def test_get_parameter_value_success(self, ssm_helper):
        """Test successful raw parameter value retrieval."""
        mock_response = {'Parameter': {'Value': 'raw_value'}}
        
        with patch.object(ssm_helper.ssm_client, 'get_parameter', return_value=mock_response):
            result = ssm_helper.get_parameter_value("test-param")
            
            assert result == 'raw_value'
    
    def test_get_parameter_value_failure(self, ssm_helper):
        """Test parameter value retrieval with failure."""
        with patch.object(ssm_helper.ssm_client, 'get_parameter') as mock_get:
            mock_get.side_effect = ClientError({}, 'GetParameter')
            
            with pytest.raises(ClientError, match="Failed to get parameter"):
                ssm_helper.get_parameter_value("test-param")
    
    def test_get_decoded_parameter_dict_success(self, ssm_helper):
        """Test successful decoded parameter dictionary retrieval."""
        test_data = {"KEY1": "value1", "KEY2": "value2"}
        encoded_data = base64.b64encode(json.dumps(test_data).encode()).decode()
        
        with patch.object(ssm_helper, 'get_parameter_value', return_value=encoded_data):
            result = ssm_helper.get_decoded_parameter_dict("test-param")
            
            assert result == test_data
    
    def test_get_decoded_parameter_dict_with_comments(self, ssm_helper):
        """Test decoded parameter retrieval with comments and empty lines."""
        test_data = "# This is a comment\n\nKEY1=value1\n# Another comment\nKEY2=value2\n"
        encoded_data = base64.b64encode(test_data.encode()).decode()
        
        with patch.object(ssm_helper, 'get_parameter_value', return_value=encoded_data):
            result = ssm_helper.get_decoded_parameter_dict("test-param")
            
            assert result == {"KEY1": "value1", "KEY2": "value2"}
    
    def test_get_decoded_parameter_dict_failure(self, ssm_helper):
        """Test decoded parameter dictionary retrieval with failure."""
        with patch.object(ssm_helper, 'get_parameter_value') as mock_get:
            mock_get.side_effect = Exception("Get parameter failed")
            
            with pytest.raises(ClientError, match="Failed to decode parameter"):
                ssm_helper.get_decoded_parameter_dict("test-param")
    
    def test_parameter_exists_true(self, ssm_helper):
        """Test parameter existence check when parameter exists."""
        with patch.object(ssm_helper.ssm_client, 'get_parameter'):
            result = ssm_helper.parameter_exists("existing-param")
            assert result is True
    
    def test_parameter_exists_false(self, ssm_helper):
        """Test parameter existence check when parameter doesn't exist."""
        error_response = {'Error': {'Code': 'ParameterNotFound'}}
        
        with patch.object(ssm_helper.ssm_client, 'get_parameter') as mock_get:
            mock_get.side_effect = ClientError(error_response, 'GetParameter')
            
            result = ssm_helper.parameter_exists("nonexistent-param")
            assert result is False
    
    def test_parameter_exists_error(self, ssm_helper):
        """Test parameter existence check with other error."""
        with patch.object(ssm_helper.ssm_client, 'get_parameter') as mock_get:
            mock_get.side_effect = ClientError({}, 'GetParameter')
            
            with pytest.raises(ClientError, match="Error checking parameter existence"):
                ssm_helper.parameter_exists("test-param")
    
    def test_list_parameters_by_path_success(self, ssm_helper):
        """Test successful parameter listing by path."""
        mock_response = {
            'Parameters': [
                {'Name': '/test/param1', 'Value': 'value1'},
                {'Name': '/test/param2', 'Value': 'value2'}
            ]
        }
        
        with patch.object(ssm_helper.ssm_client, 'get_paginator') as mock_paginator:
            mock_page_iterator = [mock_response]
            mock_paginator.return_value.paginate.return_value = mock_page_iterator
            
            result = ssm_helper.list_parameters_by_path('/test')
            
            assert len(result) == 2
            assert result[0]['Name'] == '/test/param1'
            assert result[1]['Name'] == '/test/param2'
    
    def test_list_parameters_by_path_failure(self, ssm_helper):
        """Test parameter listing by path with failure."""
        with patch.object(ssm_helper.ssm_client, 'get_paginator') as mock_paginator:
            mock_paginator.side_effect = ClientError({}, 'GetParametersByPath')
            
            with pytest.raises(ClientError, match="Failed to list parameters"):
                ssm_helper.list_parameters_by_path('/test')
    
    def test_get_key_value_from_line_valid(self, ssm_helper):
        """Test key-value extraction from valid line."""
        result = ssm_helper.get_key_value_from_line("KEY=value")
        assert result == ("KEY", "value")
        
        result = ssm_helper.get_key_value_from_line("export KEY=value")
        assert result == ("KEY", "value")
        
        result = ssm_helper.get_key_value_from_line('KEY="quoted value"')
        assert result == ("KEY", "quoted value")
    
    def test_get_key_value_from_line_invalid(self, ssm_helper):
        """Test key-value extraction from invalid lines."""
        assert ssm_helper.get_key_value_from_line("") is None
        assert ssm_helper.get_key_value_from_line("# This is a comment") is None
        assert ssm_helper.get_key_value_from_line("   ") is None
        assert ssm_helper.get_key_value_from_line("invalid line") is None
        assert ssm_helper.get_key_value_from_line("KEY") is None
    
    def test_create_netrc_file_success(self, ssm_helper):
        """Test successful .netrc file creation."""
        with patch('builtins.open', mock_open()) as mock_file, \
             patch('os.chmod') as mock_chmod, \
             patch('os.path.exists', return_value=True), \
             patch('os.makedirs'), \
             patch('shutil.copy') as mock_copy:
            
            result = ssm_helper.create_netrc_file("test_token")
            
            assert result is not None
            mock_file.assert_called_with("/tmp/.netrc", "w")
            mock_chmod.assert_called_with("/tmp/.netrc", 0o600)
    
    def test_create_netrc_file_with_base64(self, ssm_helper):
        """Test .netrc file creation with base64 encoding."""
        with patch('builtins.open', mock_open(read_data="netrc content")) as mock_file, \
             patch('os.chmod'), \
             patch('base64.b64encode', return_value=b'bmV0cmMgY29udGVudA=='):
            
            result = ssm_helper.create_netrc_file("test_token", get_base_64=True)
            
            assert result == "bmV0cmMgY29udGVudA=="
    
    def test_create_netrc_file_failure(self, ssm_helper):
        """Test .netrc file creation with failure."""
        with patch('builtins.open', side_effect=IOError("File error")):
            result = ssm_helper.create_netrc_file("test_token")
            assert result is None
    
    def test_insert_env_var_lines_with_github_token(self, ssm_helper):
        """Test environment variable insertion with GitHub token."""
        env_var_lines = ["GITHUB_TOKEN=test_token", "OTHER_VAR=value"]
        
        with patch.dict(os.environ, {}, clear=True), \
             patch.object(ssm_helper, 'create_netrc_file') as mock_netrc:
            
            ssm_helper._insert_env_var_lines(env_var_lines, set_in_env=True)
            
            assert ssm_helper.env_vars["GITHUB_TOKEN"] == "test_token"
            assert os.environ.get("GITHUB_TOKEN") == "test_token"
            mock_netrc.assert_called_once_with("test_token")
