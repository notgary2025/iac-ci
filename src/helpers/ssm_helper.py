#!/usr/bin/env python

"""
AWS Systems Manager Parameter Store integration helper.

This module provides functionality to retrieve and manage parameters
from AWS Systems Manager Parameter Store for the iac-ci platform.
"""

import base64
import os
import boto3
from typing import Dict, Any, List, Optional
from botocore.exceptions import ClientError


class SSMHelper:
    """
    Helper class for AWS Systems Manager Parameter Store operations.
    
    Provides methods to retrieve, parse, and manage SSM parameters
    for job pre-load processing, extracted from legacy S3UnzipEnvVar.
    """
    
    def __init__(self, env_vars: Optional[Dict[str, str]] = None,
                 aws_access_key_id: str = None, aws_secret_access_key: str = None,
                 aws_region: str = None, aws_session_token: str = None):
        """
        Initialize SSMHelper with environment variables and AWS credentials.
        
        Args:
            env_vars (Dict[str, str]): Dictionary to store retrieved environment variables
            aws_access_key_id (str): AWS access key ID
            aws_secret_access_key (str): AWS secret access key
            aws_region (str): AWS region
            aws_session_token (str): AWS session token
        """
        self.env_vars = env_vars or {}
        
        # Credential precedence: class args > env vars > boto3 defaults
        self.aws_access_key_id = aws_access_key_id
        self.aws_secret_access_key = aws_secret_access_key
        self.aws_session_token = aws_session_token
        self.aws_region = aws_region or "us-east-1"
        
        # Initialize SSM client
        if self.aws_access_key_id and self.aws_secret_access_key:
            self.ssm_client = boto3.client(
                'ssm',
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
        else:
            self.ssm_client = boto3.client('ssm', region_name=self.aws_region)
    
    def get_and_parse_ssm_param(self, name: str, set_in_env: Optional[bool] = None, 
                               insert: Optional[bool] = None) -> List[str]:
        """
        Retrieve and parse a single SSM parameter.
        
        Args:
            name (str): Name of the SSM parameter to retrieve
            set_in_env (bool, optional): Whether to set variables in os.environ
            insert (bool, optional): Whether to insert into env_vars dictionary
            
        Returns:
            List[str]: List of environment variable lines from the parameter
            
        Raises:
            ClientError: If parameter retrieval fails
        """
        try:
            response = self.ssm_client.get_parameter(Name=name, WithDecryption=True)
            
            # Decode the base64 encoded value
            decoded_value = base64.b64decode(response['Parameter']['Value'])
            
            # Convert bytes to string and split into lines
            env_var_lines = decoded_value.decode('utf-8').strip().splitlines()
            
            # Add to env_vars dictionary if requested
            if insert:
                self._insert_env_var_lines(env_var_lines, set_in_env)
            
            return env_var_lines
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'ParameterNotFound':
                raise ClientError(f"SSM parameter {name} not found")
            elif error_code == 'InvalidParameterName':
                raise ClientError(f"Invalid parameter name: {name}")
            elif error_code == 'ParameterVersionNotFound':
                raise ClientError(f"Parameter version not found for: {name}")
            else:
                raise ClientError(f"Error retrieving SSM parameter {name}: {e}")
    
    def retrieve_ssm_parameters(self, parameter_names: List[str], 
                               set_in_env: Optional[bool] = None):
        """
        Retrieve multiple SSM parameters.
        
        Args:
            parameter_names (List[str]): List of SSM parameter names to retrieve
            set_in_env (bool, optional): Whether to set variables in os.environ
        """
        for name in parameter_names:
            try:
                self.get_and_parse_ssm_param(name, set_in_env, insert=True)
            except Exception as e:
                raise ClientError(f"Error retrieving parameter {name}: {e}")
    
    def get_parameter_value(self, name: str, with_decryption: bool = True) -> str:
        """
        Get the raw value of an SSM parameter.
        
        Args:
            name (str): Name of the SSM parameter
            with_decryption (bool): Whether to decrypt SecureString parameters
            
        Returns:
            str: Raw parameter value
            
        Raises:
            ClientError: If parameter retrieval fails
        """
        try:
            response = self.ssm_client.get_parameter(
                Name=name, 
                WithDecryption=with_decryption
            )
            return response['Parameter']['Value']
        except ClientError as e:
            raise ClientError(f"Failed to get parameter {name}: {e}")
    
    def get_decoded_parameter_dict(self, name: str) -> Dict[str, str]:
        """
        Get a base64-encoded parameter and decode it to a dictionary.
        
        Args:
            name (str): Name of the SSM parameter
            
        Returns:
            Dict[str, str]: Decoded parameter as dictionary
            
        Raises:
            ClientError: If parameter retrieval or decoding fails
        """
        try:
            raw_value = self.get_parameter_value(name, with_decryption=True)
            
            # Decode base64
            decoded_bytes = base64.b64decode(raw_value)
            decoded_str = decoded_bytes.decode('utf-8')
            
            # Parse into dictionary
            env_dict = {}
            for line in decoded_str.strip().split('\n'):
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    env_dict[key.strip()] = value.strip()
            
            return env_dict
            
        except Exception as e:
            raise ClientError(f"Failed to decode parameter {name} to dict: {e}")
    
    def parameter_exists(self, name: str) -> bool:
        """
        Check if an SSM parameter exists.
        
        Args:
            name (str): Name of the SSM parameter to check
            
        Returns:
            bool: True if parameter exists, False otherwise
        """
        try:
            self.ssm_client.get_parameter(Name=name)
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == 'ParameterNotFound':
                return False
            else:
                raise ClientError(f"Error checking parameter existence for {name}: {e}")
    
    def list_parameters_by_path(self, path: str, recursive: bool = False, 
                               with_decryption: bool = True) -> List[Dict[str, Any]]:
        """
        List all parameters under a specific path.
        
        Args:
            path (str): Parameter hierarchy path
            recursive (bool): Whether to retrieve all parameters under the path
            with_decryption (bool): Whether to decrypt SecureString parameters
            
        Returns:
            List[Dict[str, Any]]: List of parameter information
        """
        try:
            paginator = self.ssm_client.get_paginator('get_parameters_by_path')
            
            page_iterator = paginator.paginate(
                Path=path,
                Recursive=recursive,
                WithDecryption=with_decryption
            )
            
            parameters = []
            for page in page_iterator:
                parameters.extend(page.get('Parameters', []))
            
            return parameters
            
        except ClientError as e:
            raise ClientError(f"Failed to list parameters by path {path}: {e}")
    
    def get_key_value_from_line(self, line: str) -> Optional[tuple]:
        """
        Extract key-value pair from an environment variable line.
        
        Args:
            line (str): Environment variable line in format KEY=VALUE
            
        Returns:
            Optional[tuple]: (key, value) tuple if valid, None otherwise
        """
        # Strip whitespace and ignore empty lines or comments
        line = line.strip()
        if not line or line.startswith('#'):
            return None
        
        # Remove 'export ' if it exists
        if line.startswith('export '):
            line = line[len('export '):]
        
        # Ensure the line contains an '=' character
        if '=' not in line:
            return None
        
        try:
            key_value = line.split('=', 1)
            key = key_value[0].strip()
            value = key_value[1].strip().strip('\"')  # Remove quotes if present
            return key, value
        except Exception:
            return None
    
    def _insert_env_var_lines(self, env_var_lines: List[str], 
                            set_in_env: Optional[bool] = None):
        """
        Process and insert environment variable lines into env_vars dictionary.
        
        Args:
            env_var_lines (List[str]): List of environment variable lines to process
            set_in_env (bool, optional): Whether to set variables in os.environ
        """
        for line in env_var_lines:
            key_values = self.get_key_value_from_line(line)
            if not key_values:
                continue
            
            key, value = key_values
            self.env_vars[key] = value
            
            if set_in_env:
                os.environ[key] = f"{value}"
                # Auto-set GitHub token into .netrc if present
                if key == "GITHUB_TOKEN":
                    self.create_netrc_file(value)
    
    @staticmethod
    def create_netrc_file(github_token: str, get_base_64: Optional[bool] = None) -> Optional[str]:
        """
        Creates a .netrc file with GitHub credentials for HTTPS authentication.
        
        Args:
            github_token (str): The GitHub Personal Access Token (PAT)
            get_base_64 (bool, optional): If True, return base64 encoded content
            
        Returns:
            Optional[str]: File path or base64 string if successful, None otherwise
        """
        import shutil
        
        file_path = "/tmp/.netrc"
        
        try:
            with open(file_path, "w") as netrc_file:
                netrc_file.write("machine github.com\n")
                netrc_file.write(f"login {github_token}\n")
                netrc_file.write("password x-oauth-basic\n")
            
            # Set secure file permissions
            os.chmod(file_path, 0o600)
            
            # Handle base64 encoding if requested
            if get_base_64:
                with open(file_path, "rb") as f:
                    encoded_content = base64.b64encode(f.read()).decode("utf-8")
                return encoded_content
            
            # Copy to multiple target paths
            target_paths = ["/tmp/.netrc", os.path.expanduser("~/.netrc"), "/tmp/lambda/.netrc"]
            for target_path in target_paths:
                target_dir = os.path.dirname(os.path.expanduser(target_path))
                if not os.path.exists(target_dir):
                    os.makedirs(target_dir)
                try:
                    shutil.copy(file_path, os.path.expanduser(target_path))
                except Exception:
                    continue
            
            return os.path.expanduser("~/.netrc")
            
        except Exception:
            return None
