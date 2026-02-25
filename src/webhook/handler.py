"""Lambda handler: iac-ci-trigger-stepf

Receives webhook events from API Gateway, SNS, or direct invocation,
validates the payload, parses the webhook, and starts a Step Function.
"""

from __future__ import annotations

import base64
import json
import os
from typing import Any

import boto3

from src.common.logging import get_logger
from src.common.dynamo import get_repo_settings
from src.webhook.validate import verify_signature
from src.webhook.parse_event import (
    extract_normalized_event,
    parse_github_event,
)

logger = get_logger(__name__)

STEP_FUNCTION_ARN = os.environ.get("STEP_FUNCTION_ARN", "")


def _fetch_github_token(ssm_path: str) -> str:
    """Fetch GitHub token from SSM Parameter Store."""
    ssm = boto3.client("ssm")
    resp = ssm.get_parameter(Name=ssm_path, WithDecryption=True)
    return resp["Parameter"]["Value"]


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint — handles API Gateway, SNS, and direct invocation."""
    norm = extract_normalized_event(event)

    logger.info("Event received", extra={
        "source": norm.source,
        "trigger_id": norm.trigger_id,
    })

    if not norm.trigger_id:
        return _response(400, {"error": "Missing trigger_id"})

    # --- Decode body bytes ------------------------------------------------
    body_raw = norm.body
    if norm.is_base64:
        body_bytes = base64.b64decode(body_raw)
    else:
        body_bytes = (
            body_raw.encode("utf-8") if isinstance(body_raw, str) else body_raw
        )

    # --- Load repo settings -----------------------------------------------
    try:
        settings = get_repo_settings(norm.trigger_id)
    except ValueError:
        logger.warning("Unknown trigger_id", extra={"trigger_id": norm.trigger_id})
        return _response(404, {"error": "Unknown trigger_id"})

    # --- Validate HMAC (API Gateway only) ---------------------------------
    if norm.source == "api_gateway":
        signature = norm.headers.get("x-hub-signature-256", "")
        if not verify_signature(body_bytes, signature, settings.secret):
            logger.warning("Invalid HMAC signature", extra={
                "trigger_id": norm.trigger_id,
            })
            return _response(401, {"error": "Invalid signature"})

    # --- Parse the webhook event ------------------------------------------
    event_type = norm.headers.get("x-github-event", "")
    payload = json.loads(body_bytes)

    webhook_info = parse_github_event(event_type, payload, norm.trigger_id)
    if not webhook_info:
        logger.info("Non-actionable event", extra={
            "trigger_id": norm.trigger_id,
            "event_type": event_type,
        })
        return _response(200, {"message": "Event ignored"})

    # --- Fetch commit_hash for issue_comment events --------------------------
    if (
        webhook_info.event_type == "issue_comment"
        and webhook_info.pr_number
        and webhook_info.pr_api_url
        and not webhook_info.commit_hash
    ):
        try:
            from src.common.github import get_pr_head_sha
            github_token = _fetch_github_token(settings.ssm_iac_ci_github_token)
            commit_hash = get_pr_head_sha(
                webhook_info.pr_api_url, github_token
            )
            webhook_info.commit_hash = commit_hash
        except Exception:
            logger.warning("Failed to fetch commit_hash for issue_comment",
                          exc_info=True)

    # --- Start the Step Function ------------------------------------------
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
            "assume_role_arn": settings.assume_role_arn,
            "jwt_secret_ssm_path": settings.jwt_secret_ssm_path,
            "ssm_infracost_api_key": settings.ssm_infracost_api_key,
        },
    }

    sfn = boto3.client("stepfunctions")
    sfn.start_execution(
        stateMachineArn=STEP_FUNCTION_ARN,
        input=json.dumps(sfn_input),
    )

    logger.info("Step Function started", extra={
        "trigger_id": norm.trigger_id,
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
