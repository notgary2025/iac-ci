"""Fail-closed GitHub webhook entrypoint."""
import base64, json, os
from typing import Any
import boto3
from src.core.logging import get_logger
from src.platform.aws.dynamo import get_repo_settings
from src.platform.github.client import get_collaborator_permission, get_pull_request
from src.domain.authorization import can_trigger
from src.services.webhook.validate import verify_signature
from src.services.webhook.parse_event import extract_normalized_event, parse_github_event
logger = get_logger(__name__); STEP_FUNCTION_ARN = os.environ.get("STEP_FUNCTION_ARN", "")
def _fetch_github_token(path: str) -> str:
    return boto3.client("ssm").get_parameter(Name=path, WithDecryption=True)["Parameter"]["Value"]
def _response(status: int, body: dict) -> dict[str, Any]:
    return {"statusCode": status, "headers": {"Content-Type": "application/json"}, "body": json.dumps(body)}
def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    norm = extract_normalized_event(event)
    if not norm.trigger_id: return _response(400, {"error": "Missing trigger_id"})
    body = base64.b64decode(norm.body) if norm.is_base64 else (norm.body.encode() if isinstance(norm.body, str) else norm.body)
    try: settings = get_repo_settings(norm.trigger_id)
    except ValueError: return _response(404, {"error": "Unknown trigger_id"})
    if norm.source == "api_gateway" and not verify_signature(body, norm.headers.get("x-hub-signature-256", ""), settings.secret): return _response(401, {"error": "Invalid signature"})
    try: payload = json.loads(body)
    except (TypeError, ValueError): return _response(400, {"error": "Invalid JSON"})
    info = parse_github_event(norm.headers.get("x-github-event", ""), payload, norm.trigger_id)
    if not info: return _response(200, {"message": "Event ignored"})
    if info.repo_name.casefold() != settings.repo_name.casefold(): return _response(403, {"error": "Repository mismatch"})
    try:
        token = _fetch_github_token(settings.ssm_iac_ci_github_token)
        if info.pr_api_url and (not info.commit_hash or not info.head_repo_name):
            pr = get_pull_request(info.pr_api_url, token)
            info.commit_hash = pr.get("head", {}).get("sha")
            info.head_repo_name = pr.get("head", {}).get("repo", {}).get("full_name")
            info.base_repo_name = pr.get("base", {}).get("repo", {}).get("full_name")
    except Exception: return _response(502, {"error": "Unable to pin pull request head"})
    if info.pr_number and (not info.commit_hash or not info.head_repo_name or not info.base_repo_name): return _response(422, {"error": "Missing pull request head"})
    if info.pr_number and info.head_repo_name.casefold() != info.base_repo_name.casefold(): return _response(403, {"error": "Fork pull requests are refused"})
    try: permission = get_collaborator_permission(settings.repo_name, info.username, token)
    except Exception: return _response(403, {"error": "Actor permission denied"})
    if not can_trigger(permission): return _response(403, {"error": "Actor permission denied"})
    sfn_input = {"webhook_info": {"event_type": info.event_type, "action": info.action, "repo_name": info.repo_name, "pr_number": info.pr_number, "issue_number": info.issue_number, "comment_body": info.comment_body, "username": info.username, "commit_hash": info.commit_hash, "trigger_id": info.trigger_id}, "settings": {"trigger_id": settings.trigger_id, "repo_name": settings.repo_name, "git_url": settings.git_url, "ssm_iac_ci_github_token": settings.ssm_iac_ci_github_token, "s3_bucket_tmp": settings.s3_bucket_tmp, "engine_api_url": settings.engine_api_url, "engine_webhook_secret": settings.engine_webhook_secret, "aws_default_region": settings.aws_default_region, "assume_role_arn": settings.assume_role_arn, "ssm_infracost_api_key": settings.ssm_infracost_api_key}}
    boto3.client("stepfunctions").start_execution(stateMachineArn=STEP_FUNCTION_ARN, input=json.dumps(sfn_input))
    return _response(200, {"message": "Accepted"})
