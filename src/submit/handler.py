"""Lambda handler: iac-ci-submit-to-engine

POST the job payload to the engine's API Gateway.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

import requests

from src.common.logging import get_logger
from src.common.serialization import b64_encode

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-submit-to-engine."""
    settings = event["settings"]
    job_payload = event["job_payload"]

    engine_api_url = settings["engine_api_url"]
    engine_secret = settings["engine_webhook_secret"]

    # Base64 encode the payload
    payload_json = json.dumps(job_payload, separators=(",", ":"))
    payload_b64 = b64_encode(payload_json)

    # Compute HMAC-SHA256 signature
    signature = "sha256=" + hmac.new(
        engine_secret.encode("utf-8"),
        payload_b64.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    # POST to engine
    resp = requests.post(
        engine_api_url.rstrip("/") + "/init",
        json={"job_parameters_b64": payload_b64},
        headers={
            "X-Hub-Signature-256": signature,
            "Content-Type": "application/json",
        },
        timeout=30,
    )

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
