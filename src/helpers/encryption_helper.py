#!/usr/bin/env python

"""
Encryption helper for SOPS + AWS KMS integration.

This module provides functionality to encrypt and decrypt data using
SOPS (Secrets OPerationS) with AWS KMS for the iac-ci platform.
"""

import json
import base64
import boto3
import subprocess
import tempfile
import os
from typing import Dict, Any, Optional
from botocore.exceptions import ClientError


class EncryptionHelper:
    """
    Helper class for SOPS + KMS encryption operations.
    
    Provides methods to encrypt and decrypt data using SOPS with AWS KMS
    for secure job package preparation and handling.
    """
    
    def __init__(self, kms_key_id: str, aws_access_key_id: str = None, 
                 aws_secret_access_key: str = None, aws_region: str = None,
                 aws_session_token: str = None):
        """
        Initialize EncryptionHelper with KMS key and AWS credentials.
        
        Args:
            kms_key_id (str): AWS KMS key ID or ARN for encryption
            aws_access_key_id (str): AWS access key ID
            aws_secret_access_key (str): AWS secret access key
            aws_region (str): AWS region
            aws_session_token (str): AWS session token
        """
        self.kms_key_id = kms_key_id
        
        # Credential precedence: class args > env vars > boto3 defaults
        self.aws_access_key_id = aws_access_key_id
        self.aws_secret_access_key = aws_secret_access_key
        self.aws_session_token = aws_session_token
        self.aws_region = aws_region or "us-east-1"
        
        # Initialize KMS client
        if self.aws_access_key_id and self.aws_secret_access_key:
            self.kms_client = boto3.client(
                'kms',
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                aws_session_token=self.aws_session_token,
                region_name=self.aws_region
            )
        else:
            self.kms_client = boto3.client('kms', region_name=self.aws_region)
    
    def encrypt_data_with_kms(self, data: str) -> str:
        """
        Encrypt data using AWS KMS directly.
        
        Args:
            data (str): Plain text data to encrypt
            
        Returns:
            str: Base64 encoded encrypted data
            
        Raises:
            ClientError: If encryption fails
        """
        try:
            response = self.kms_client.encrypt(
                KeyId=self.kms_key_id,
                Plaintext=data.encode('utf-8')
            )
            
            encrypted_data = response['CiphertextBlob']
            return base64.b64encode(encrypted_data).decode('utf-8')
            
        except ClientError as e:
            raise ClientError(f"Failed to encrypt data with KMS: {e}")
    
    def decrypt_data_with_kms(self, encrypted_data: str) -> str:
        """
        Decrypt KMS encrypted data.
        
        Args:
            encrypted_data (str): Base64 encoded encrypted data
            
        Returns:
            str: Decrypted plain text data
            
        Raises:
            ClientError: If decryption fails
        """
        try:
            ciphertext_blob = base64.b64decode(encrypted_data.encode('utf-8'))
            
            response = self.kms_client.decrypt(
                CiphertextBlob=ciphertext_blob
            )
            
            return response['Plaintext'].decode('utf-8')
            
        except ClientError as e:
            raise ClientError(f"Failed to decrypt data with KMS: {e}")
    
    def encrypt_json_with_sops(self, data: Dict[str, Any]) -> str:
        """
        Encrypt JSON data using SOPS with KMS.
        
        Args:
            data (Dict[str, Any]): JSON data to encrypt
            
        Returns:
            str: SOPS encrypted content
            
        Raises:
            RuntimeError: If SOPS encryption fails
        """
        try:
            # Create temporary files for SOPS operation
            with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as input_file:
                json.dump(data, input_file, indent=2)
                input_file_path = input_file.name
            
            output_file_path = input_file_path + '.encrypted'
            
            try:
                # Build SOPS command with KMS key
                sops_cmd = [
                    'sops',
                    '--encrypt',
                    '--kms', self.kms_key_id,
                    '--input-type', 'json',
                    '--output-type', 'json',
                    input_file_path
                ]
                
                # Run SOPS encryption
                with open(output_file_path, 'w') as output_file:
                    result = subprocess.run(
                        sops_cmd,
                        stdout=output_file,
                        stderr=subprocess.PIPE,
                        text=True
                    )
                
                if result.returncode != 0:
                    raise RuntimeError(f"SOPS encryption failed: {result.stderr}")
                
                # Read encrypted content
                with open(output_file_path, 'r') as encrypted_file:
                    encrypted_content = encrypted_file.read()
                
                return encrypted_content
                
            finally:
                # Clean up temporary files
                for path in [input_file_path, output_file_path]:
                    if os.path.exists(path):
                        os.unlink(path)
                        
        except Exception as e:
            raise RuntimeError(f"Failed to encrypt JSON with SOPS: {e}")
    
    def decrypt_json_with_sops(self, encrypted_content: str) -> Dict[str, Any]:
        """
        Decrypt SOPS encrypted JSON content.
        
        Args:
            encrypted_content (str): SOPS encrypted JSON content
            
        Returns:
            Dict[str, Any]: Decrypted JSON data
            
        Raises:
            RuntimeError: If SOPS decryption fails
        """
        try:
            # Create temporary files for SOPS operation
            with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as input_file:
                input_file.write(encrypted_content)
                input_file_path = input_file.name
            
            output_file_path = input_file_path + '.decrypted'
            
            try:
                # Build SOPS decryption command
                sops_cmd = [
                    'sops',
                    '--decrypt',
                    '--input-type', 'json',
                    '--output-type', 'json',
                    input_file_path
                ]
                
                # Run SOPS decryption
                with open(output_file_path, 'w') as output_file:
                    result = subprocess.run(
                        sops_cmd,
                        stdout=output_file,
                        stderr=subprocess.PIPE,
                        text=True
                    )
                
                if result.returncode != 0:
                    raise RuntimeError(f"SOPS decryption failed: {result.stderr}")
                
                # Read decrypted JSON
                with open(output_file_path, 'r') as decrypted_file:
                    decrypted_data = json.load(decrypted_file)
                
                return decrypted_data
                
            finally:
                # Clean up temporary files
                for path in [input_file_path, output_file_path]:
                    if os.path.exists(path):
                        os.unlink(path)
                        
        except Exception as e:
            raise RuntimeError(f"Failed to decrypt JSON with SOPS: {e}")
    
    def create_encrypted_package(self, ssm_data: Dict[str, Any], 
                               secrets_data: Dict[str, Any]) -> str:
        """
        Combine SSM and secrets data, then encrypt with SOPS + KMS.
        
        Args:
            ssm_data (Dict[str, Any]): Data from SSM Parameter Store
            secrets_data (Dict[str, Any]): Data from Secrets Manager
            
        Returns:
            str: SOPS encrypted package content
            
        Raises:
            RuntimeError: If package creation or encryption fails
        """
        try:
            # Combine data into single package
            combined_data = {
                'ssm_parameters': ssm_data,
                'secrets_manager_data': secrets_data,
                'created_at': self._get_current_timestamp(),
                'kms_key_id': self.kms_key_id
            }
            
            # Encrypt with SOPS
            encrypted_package = self.encrypt_json_with_sops(combined_data)
            
            return encrypted_package
            
        except Exception as e:
            raise RuntimeError(f"Failed to create encrypted package: {e}")
    
    def decrypt_package(self, encrypted_package: str) -> Dict[str, Any]:
        """
        Decrypt an encrypted package created by create_encrypted_package.
        
        Args:
            encrypted_package (str): SOPS encrypted package content
            
        Returns:
            Dict[str, Any]: Decrypted package data with ssm_parameters and secrets_manager_data
            
        Raises:
            RuntimeError: If package decryption fails
        """
        try:
            decrypted_data = self.decrypt_json_with_sops(encrypted_package)
            
            # Validate package structure
            if not isinstance(decrypted_data, dict):
                raise RuntimeError("Decrypted package is not a valid dictionary")
            
            if 'ssm_parameters' not in decrypted_data:
                raise RuntimeError("Package missing ssm_parameters")
            
            if 'secrets_manager_data' not in decrypted_data:
                raise RuntimeError("Package missing secrets_manager_data")
            
            return decrypted_data
            
        except Exception as e:
            raise RuntimeError(f"Failed to decrypt package: {e}")
    
    def validate_kms_key(self) -> bool:
        """
        Validate that the KMS key exists and is accessible.
        
        Returns:
            bool: True if key is valid and accessible
            
        Raises:
            ClientError: If key validation fails
        """
        try:
            response = self.kms_client.describe_key(KeyId=self.kms_key_id)
            
            # Check if key is enabled
            key_metadata = response['KeyMetadata']
            return key_metadata.get('KeyState') == 'Enabled'
            
        except ClientError as e:
            raise ClientError(f"Failed to validate KMS key {self.kms_key_id}: {e}")
    
    def generate_data_key(self) -> Dict[str, str]:
        """
        Generate a data key using KMS for envelope encryption.
        
        Returns:
            Dict[str, str]: Contains plaintext and encrypted data keys
            
        Raises:
            ClientError: If data key generation fails
        """
        try:
            response = self.kms_client.generate_data_key(
                KeyId=self.kms_key_id,
                KeySpec='AES_256'
            )
            
            return {
                'plaintext_key': base64.b64encode(response['Plaintext']).decode('utf-8'),
                'encrypted_key': base64.b64encode(response['CiphertextBlob']).decode('utf-8')
            }
            
        except ClientError as e:
            raise ClientError(f"Failed to generate data key: {e}")
    
    def _get_current_timestamp(self) -> str:
        """
        Get current timestamp in ISO format.
        
        Returns:
            str: Current timestamp in ISO 8601 format
        """
        from datetime import datetime
        return datetime.utcnow().isoformat() + 'Z'
    
    def encrypt_with_data_key(self, data: str, encrypted_key: str) -> str:
        """
        Encrypt data using a generated data key (envelope encryption).
        
        Args:
            data (str): Data to encrypt
            encrypted_key (str): Base64 encoded encrypted data key
            
        Returns:
            str: Base64 encoded encrypted data
            
        Raises:
            RuntimeError: If encryption fails
        """
        try:
            # This would require implementing AES encryption
            # For now, fall back to direct KMS encryption
            return self.encrypt_data_with_kms(data)
            
        except Exception as e:
            raise RuntimeError(f"Failed to encrypt with data key: {e}")
