"""Lambda handler: iac-ci-trigger-stepf

Receives API Gateway event, validates HMAC, parses webhook, starts Step Function.
"""

from __future__ import annotations

import json
import os
from typing import Any

import boto3

from src.common.logging import get_logger
from src.common.dynamo import get_repo_settings
from src.common.serialization import json_b64_encode
from src.webhook.validate import verify_signature
from src.webhook.parse_event import parse_github_event

logger = get_logger(__name__)

STEP_FUNCTION_ARN = os.environ.get("STEP_FUNCTION_ARN", "")


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for API Gateway webhook."""
    # Extract path parameter (trigger_id)
    trigger_id = event.get("pathParameters", {}).get("trigger_id", "")
    if not trigger_id:
        return _response(400, {"error": "Missing trigger_id"})

    # Get raw body and headers
    body = event.get("body", "")
    is_base64 = event.get("isBase64Encoded", False)
    if is_base64:
        import base64
        body_bytes = base64.b64decode(body)
    else:
        body_bytes = body.encode("utf-8") if isinstance(body, str) else body

    headers = {k.lower(): v for k, v in event.get("headers", {}).items()}

    # Load repo settings
    try:
        settings = get_repo_settings(trigger_id)
    except ValueError:
        logger.warning("Unknown trigger_id", extra={"trigger_id": trigger_id})
        return _response(404, {"error": "Unknown trigger_id"})

    # Validate HMAC signature
    signature = headers.get("x-hub-signature-256", "")
    if not verify_signature(body_bytes, signature, settings.secret):
        logger.warning("Invalid HMAC signature", extra={"trigger_id": trigger_id})
        return _response(401, {"error": "Invalid signature"})

    # Parse the webhook event
    event_type = headers.get("x-github-event", "")
    payload = json.loads(body_bytes)

    webhook_info = parse_github_event(event_type, payload, trigger_id)
    if not webhook_info:
        logger.info("Non-actionable event", extra={
            "trigger_id": trigger_id,
            "event_type": event_type,
        })
        return _response(200, {"message": "Event ignored"})

    # Start the Step Function
    sfn_input = {
        "webhook_info": {
            "event_type": webhook_info.event_type,
            "action": webhook_info.action,
            "repo_name": webhook_info.repo_name,
            "pr_number": webhook_info.pr_number,
            "issue_number": webhook_info.issue_number,
            "comment_body": webhook_info.comment_body,
            "username": webhook_info.username,
            "commit_hash": webhook_info.commit_hash,
            "trigger_id": webhook_info.trigger_id,
        },
        "settings": {
            "trigger_id": settings.trigger_id,
            "repo_name": settings.repo_name,
            "git_url": settings.git_url,
            "ssm_iac_ci_github_token": settings.ssm_iac_ci_github_token,
            "s3_bucket_tmp": settings.s3_bucket_tmp,
            "engine_api_url": settings.engine_api_url,
            "engine_webhook_secret": settings.engine_webhook_secret,
            "aws_default_region": settings.aws_default_region,
        },
    }

    sfn = boto3.client("stepfunctions")
    sfn.start_execution(
        stateMachineArn=STEP_FUNCTION_ARN,
        input=json.dumps(sfn_input),
    )

    logger.info("Step Function started", extra={
        "trigger_id": trigger_id,
        "repo": webhook_info.repo_name,
        "action": webhook_info.event_type,
    })

    return _response(200, {"message": "Accepted"})


def _response(status_code: int, body: dict) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }
