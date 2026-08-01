"""S3 helpers for iac-ci."""

from __future__ import annotations

import json
from typing import Any, Optional

import boto3
from botocore.exceptions import ClientError


def head_object(bucket: str, key: str) -> Optional[dict[str, Any]]:
    """Check if an S3 object exists. Returns metadata dict or None."""
    client = boto3.client("s3")
    try:
        resp = client.head_object(Bucket=bucket, Key=key)
        return {
            "content_length": resp["ContentLength"],
            "last_modified": resp["LastModified"],
        }
    except ClientError as e:
        if e.response["Error"]["Code"] == "404":
            return None
        raise


def presign_get(bucket: str, key: str, expires_in: int) -> str:
    return boto3.client("s3").generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=expires_in)


def presign_put(bucket: str, key: str, expires_in: int) -> str:
    return boto3.client("s3").generate_presigned_url("put_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=expires_in)


def upload_file(path: str, bucket: str, key: str) -> None:
    boto3.client("s3").upload_file(path, bucket, key)


def get_json(bucket: str, key: str) -> Optional[dict[str, Any]]:
    """Download and parse a JSON object from S3. Returns None if not found."""
    client = boto3.client("s3")
    try:
        resp = client.get_object(Bucket=bucket, Key=key)
        return json.loads(resp["Body"].read().decode("utf-8"))
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchKey":
            return None
        raise
