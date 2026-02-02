#!/usr/bin/env python

"""
AWS Secrets Manager integration helper.

This module provides functionality to retrieve and manage secrets
from AWS Secrets Manager for the iac-ci platform.
"""

import json
import boto3
from typing import Dict, Any, List, Optional
from botocore.exceptions import ClientError


class SecretsManagerHelper:
    """
    Helper class for AWS Secrets Manager operations.
    
    Provides methods to retrieve, parse, and combine secrets
    from AWS Secrets Manager for job pre-load processing.
    """
    
    def __init__(self, aws_access_key_id: str = None, aws_secret_access_key: str = None,
                 aws_region: str = None, aws_session_token: str = None):
        """
        Initialize SecretsManagerHelper with AWS credentials.
        
        Args:
            aws_access_key_id (str): AWS access key ID
            aws_secret_access_key (str): AWS secret access key
            aws_region (str): AWS region
            aws_session_token (str): AWS session token
        """
        # Credential precedence: class args > env vars > boto3 defaults
        self.aws_access_key_id = aws_access_key_id or boto3.client('sts').get_caller_identity()['UserId']
        self.aws_secret_access_key = aws_secret_access_key
        self.aws_session_token = aws_session_token
        self.aws_region = aws_region or "us-east-1"
        
        # Initialize Secrets Manager client
        if self.aws_access_key_id and self.aws_secret_access_key:
            self.secrets_client = boto3.client(
                'secretsmanager',
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
        else:
            self.secrets_client = boto3.client('secretsmanager', region_name=self.aws_region)
    
    def get_secret(self, secret_name: str) -> Dict[str, Any]:
        """
        Get and parse a secret from AWS Secrets Manager.
        
        Args:
            secret_name (str): Name or ARN of the secret to retrieve
            
        Returns:
            Dict[str, Any]: Parsed secret data as dictionary
            
        Raises:
            ClientError: If secret retrieval fails
            ValueError: If secret is not valid JSON
        """
        try:
            response = self.secrets_client.get_secret_value(SecretId=secret_name)
            secret_string = response.get('SecretString')
            
            if not secret_string:
                raise ValueError(f"Secret {secret_name} does not contain SecretString")
            
            # Parse JSON secret
            try:
                secret_data = json.loads(secret_string)
                if not isinstance(secret_data, dict):
                    raise ValueError(f"Secret {secret_name} is not a valid JSON object")
                return secret_data
            except json.JSONDecodeError as e:
                raise ValueError(f"Secret {secret_name} contains invalid JSON: {e}")
                
        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'ResourceNotFoundException':
                raise ClientError(f"Secret {secret_name} not found")
            elif error_code == 'InvalidRequestException':
                raise ClientError(f"Invalid request for secret {secret_name}: {e}")
            elif error_code == 'InvalidParameterException':
                raise ClientError(f"Invalid parameter for secret {secret_name}: {e}")
            elif error_code == 'DecryptionFailureException':
                raise ClientError(f"Failed to decrypt secret {secret_name}: {e}")
            elif error_code == 'InternalServiceErrorException':
                raise ClientError(f"Internal service error for secret {secret_name}: {e}")
            else:
                raise ClientError(f"Unexpected error retrieving secret {secret_name}: {e}")
    
    def get_secret_binary(self, secret_name: str) -> bytes:
        """
        Get a binary secret from AWS Secrets Manager.
        
        Args:
            secret_name (str): Name or ARN of the secret to retrieve
            
        Returns:
            bytes: Raw secret binary data
            
        Raises:
            ClientError: If secret retrieval fails
        """
        try:
            response = self.secrets_client.get_secret_value(SecretId=secret_name)
            secret_binary = response.get('SecretBinary')
            
            if not secret_binary:
                raise ValueError(f"Secret {secret_name} does not contain SecretBinary")
                
            return secret_binary
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'ResourceNotFoundException':
                raise ClientError(f"Secret {secret_name} not found")
            else:
                raise ClientError(f"Error retrieving binary secret {secret_name}: {e}")
    
    def combine_secrets(self, secret_names: List[str]) -> Dict[str, Any]:
        """
        Combine multiple secrets into a single dictionary.
        
        Args:
            secret_names (List[str]): List of secret names to retrieve and combine
            
        Returns:
            Dict[str, Any]: Combined secret data from all specified secrets
            
        Raises:
            ClientError: If any secret retrieval fails
        """
        combined_data = {}
        
        for secret_name in secret_names:
            try:
                secret_data = self.get_secret(secret_name)
                # Merge dictionaries, with later secrets overriding earlier ones
                combined_data.update(secret_data)
            except Exception as e:
                raise ClientError(f"Failed to retrieve or process secret {secret_name}: {e}")
        
        return combined_data
    
    def list_secrets_by_prefix(self, name_prefix: str) -> List[str]:
        """
        List all secrets that start with a given prefix.
        
        Args:
            name_prefix (str): Prefix to filter secret names
            
        Returns:
            List[str]: List of secret names matching the prefix
        """
        try:
            response = self.secrets_client.list_secrets(
                Filters=[
                    {
                        'Key': 'name',
                        'Values': [name_prefix]
                    }
                ]
            )
            
            return [secret['Name'] for secret in response['SecretList']]
            
        except ClientError as e:
            raise ClientError(f"Failed to list secrets with prefix {name_prefix}: {e}")
    
    def secret_exists(self, secret_name: str) -> bool:
        """
        Check if a secret exists in AWS Secrets Manager.
        
        Args:
            secret_name (str): Name or ARN of the secret to check
            
        Returns:
            bool: True if secret exists, False otherwise
        """
        try:
            self.secrets_client.describe_secret(SecretId=secret_name)
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceNotFoundException':
                return False
            else:
                raise ClientError(f"Error checking secret existence for {secret_name}: {e}")
    
    def get_secret_version(self, secret_name: str, version_stage: str = 'AWSCURRENT') -> Dict[str, Any]:
        """
        Get a specific version of a secret.
        
        Args:
            secret_name (str): Name or ARN of the secret
            version_stage (str): Version stage (e.g., 'AWSCURRENT', 'AWSPENDING')
            
        Returns:
            Dict[str, Any]: Secret data for the specified version
        """
        try:
            response = self.secrets_client.get_secret_value(
                SecretId=secret_name,
                VersionStage=version_stage
            )
            
            secret_string = response.get('SecretString')
            if secret_string:
                return json.loads(secret_string)
            else:
                raise ValueError(f"Secret {secret_name} version {version_stage} has no SecretString")
                
        except ClientError as e:
            raise ClientError(f"Failed to get secret {secret_name} version {version_stage}: {e}")
