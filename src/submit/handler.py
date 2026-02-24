"""Lambda handler: iac-ci-submit-to-engine

Invoke the engine's init_job Lambda directly.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

import boto3

from src.common.logging import get_logger
from src.common.serialization import b64_encode

logger = get_logger(__name__)

ENGINE_INIT_LAMBDA_NAME = os.environ.get("ENGINE_INIT_LAMBDA_NAME", "")


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-submit-to-engine."""
    settings = event["settings"]
    job_payload = event["job_payload"]

    lambda_name = ENGINE_INIT_LAMBDA_NAME

    payload_json = json.dumps(job_payload, separators=(",", ":"))
    payload_b64 = b64_encode(payload_json)

    # --- Cross-account credential injection ---
    assume_role_arn = settings.get("assume_role_arn", "")
    credentials_token = ""
    if assume_role_arn:
        from src.common.sts import assume_role
        from src.common.jwt_creds import create_credentials_token
        from src.common.ssm import get_parameter

        temp_creds = assume_role(
            role_arn=assume_role_arn,
            session_name=f"iac-ci-{job_payload.get('flow_label', 'exec')}",
        )

        jwt_secret = get_parameter(settings.get("jwt_secret_ssm_path", ""))

        # Extract target account from role ARN: arn:aws:iam::<account>:role/...
        parts = assume_role_arn.split(":")
        target_account_id = parts[4] if len(parts) > 4 else ""

        claims = {
            **temp_creds,
            "target_account_id": target_account_id,
            "assumed_role_arn": assume_role_arn,
            "session_name": f"iac-ci-{job_payload.get('flow_label', 'exec')}",
            "exp": int(time.time()) + 3600,
        }
        credentials_token = create_credentials_token(claims, jwt_secret)
        logger.info("Created credentials token", extra={
            "role_arn": assume_role_arn,
            "target_account": target_account_id,
        })

    invoke_data: dict[str, Any] = {"job_parameters_b64": payload_b64}
    if credentials_token:
        invoke_data["credentials_token"] = credentials_token
    invoke_payload = json.dumps(invoke_data)

    client = boto3.client("lambda")
    resp = client.invoke(
        FunctionName=lambda_name,
        InvocationType="RequestResponse",
        Payload=invoke_payload,
    )

    result = json.loads(resp["Payload"].read())

    if resp.get("FunctionError"):
        logger.error("Engine invocation failed", extra={"result": result})
        return {**event, "submit_error": result.get("errorMessage", "Lambda invocation error")}

    if result.get("status") != "ok":
        logger.error("Engine returned non-ok status", extra={"result": result})
        return {**event, "submit_error": result.get("error", "Unknown engine error")}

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
