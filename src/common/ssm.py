"""AWS SSM Parameter Store helpers."""

from __future__ import annotations

import boto3


def get_parameter(path: str, with_decryption: bool = True) -> str:
    """Fetch a single SSM parameter value."""
    client = boto3.client("ssm")
    resp = client.get_parameter(Name=path, WithDecryption=with_decryption)
    return resp["Parameter"]["Value"]


def get_github_token(ssm_path: str) -> str:
    """Fetch GitHub token from SSM. Convenience wrapper."""
    return get_parameter(ssm_path)
