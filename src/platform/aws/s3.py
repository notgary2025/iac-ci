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


def list_text_prefix(bucket: str, prefix: str, max_bytes: int, allowed_content_types: frozenset[str]) -> dict[str, str]:
    """Read approved, bounded text artifacts beneath one execution prefix.

    The caller receives a bounded rejection marker rather than an untrusted body.
    """
    client = boto3.client("s3")
    response = client.list_objects_v2(Bucket=bucket, Prefix=prefix)
    artifacts: dict[str, str] = {}
    for item in response.get("Contents", []):
        key, size = item["Key"], item["Size"]
        name = key.removeprefix(prefix)
        if size > max_bytes:
            artifacts[name] = "[artifact rejected: exceeds size limit]"
            continue
        response = client.get_object(Bucket=bucket, Key=key)
        content_type = response.get("ContentType", "application/octet-stream").split(";", 1)[0]
        if content_type not in allowed_content_types:
            artifacts[name] = "[artifact rejected: unsupported content type]"
            continue
        body = response["Body"].read(max_bytes + 1)
        if len(body) > max_bytes:
            artifacts[name] = "[artifact rejected: exceeds size limit]"
            continue
        artifacts[name] = body.decode("utf-8", errors="replace")
    return artifacts
