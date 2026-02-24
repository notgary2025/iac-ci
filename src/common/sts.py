"""STS AssumeRole helper."""

import boto3
from typing import Dict


def assume_role(
    role_arn: str,
    session_name: str = "iac-ci",
    duration_seconds: int = 3600,
) -> Dict[str, str]:
    """Assume an IAM role. Returns temp creds as env var dict."""
    client = boto3.client("sts")
    resp = client.assume_role(
        RoleArn=role_arn,
        RoleSessionName=session_name,
        DurationSeconds=duration_seconds,
    )
    creds = resp["Credentials"]
    return {
        "AWS_ACCESS_KEY_ID": creds["AccessKeyId"],
        "AWS_SECRET_ACCESS_KEY": creds["SecretAccessKey"],
        "AWS_SESSION_TOKEN": creds["SessionToken"],
    }
