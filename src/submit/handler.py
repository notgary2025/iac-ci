"""Lambda handler: iac-ci-submit-to-engine

POST the job payload to the engine's API Gateway using SigV4 signing.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlparse

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
import requests

from src.common.logging import get_logger
from src.common.serialization import b64_encode

logger = get_logger(__name__)


def _sigv4_signed_request(url: str, body: str, region: str) -> requests.Response:
    """Send a SigV4-signed POST request to an API Gateway endpoint."""
    session = boto3.Session()
    credentials = session.get_credentials().get_frozen_credentials()

    request = AWSRequest(
        method="POST",
        url=url,
        data=body,
        headers={"Content-Type": "application/json"},
    )
    SigV4Auth(credentials, "execute-api", region).add_auth(request)

    return requests.post(
        url,
        data=body,
        headers=dict(request.headers),
        timeout=30,
    )


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-submit-to-engine."""
    settings = event["settings"]
    job_payload = event["job_payload"]

    engine_api_url = settings["engine_api_url"]
    region = settings.get("aws_default_region", "us-east-1")

    # Base64 encode the payload
    payload_json = json.dumps(job_payload, separators=(",", ":"))
    payload_b64 = b64_encode(payload_json)

    url = engine_api_url.rstrip("/") + "/init"
    body = json.dumps({"job_parameters_b64": payload_b64})

    resp = _sigv4_signed_request(url, body, region)

    if resp.status_code != 200:
        logger.error("Engine submission failed", extra={
            "status_code": resp.status_code,
            "body": resp.text[:500],
        })
        return {
            **event,
            "submit_error": f"Engine returned {resp.status_code}: {resp.text[:200]}",
        }

    result = resp.json()

    logger.info("Job submitted to engine", extra={
        "run_id": result.get("run_id"),
        "trace_id": result.get("trace_id"),
    })

    done_endpt = result.get("done_endpt", "")
    if done_endpt.startswith("s3://"):
        parts = done_endpt[5:].split("/", 1)
        done_bucket = parts[0]
        done_key = parts[1] if len(parts) > 1 else ""
    else:
        done_bucket = ""
        done_key = ""

    return {
        **event,
        "run_id": result.get("run_id"),
        "trace_id": result.get("trace_id"),
        "done_bucket": done_bucket,
        "done_key": done_key,
    }
