"""Prepare the encrypted package and dispatch it to the execution engine."""
from __future__ import annotations

import base64
import boto3
from botocore.exceptions import ClientError
import json
import os
import tempfile

from src.core.errors import CredentialExpiredError
from src.core.models import FolderConfig
from src.domain.accounts.aliases import load_account_alias
from src.domain.accounts.budget import compute_ttl
from src.domain.cmd_builder.cmd_resolver import resolve_commands
from src.domain.cmd_builder.script_generator import ScriptParams, render
from src.domain.engine.execution_id import compose_execution_id
from src.domain.engine.payload import EnginePayload
from src.domain.engine.presign import effective_horizon, validate_presign_budget
from src.domain.engine.result import has_credential_expiry_signature
from src.domain.engine.prepare import prepare_and_submit
from src.platform.aws import engine, s3, sops, sts
from src.platform.git.package import build_package

_SAFE_ACTIONS = frozenset({"plan", "drift", "validate", "report"})
_INSTALLERS = (("tfsec", "1.28.10"), ("infracost", "0.10.39"))


def _assume_target_role(role_arn: str, execution_id: str, budget: int, max_ttl: int, external_id: str | None) -> dict[str, str]:
    try:
        return sts.assume_role(role_arn, session_name=execution_id, duration_seconds=compute_ttl(budget, max_ttl), external_id=external_id)
    except ClientError as error:
        if has_credential_expiry_signature(str(error)):
            raise CredentialExpiredError("target role credentials expired") from error
        raise



def _folder_config(event: dict) -> FolderConfig:
    config = event.get("folder_config", {})
    if not isinstance(config, dict):
        raise ValueError("folder_config must be an object")
    return FolderConfig(**config)


def handler(event: dict, _context: object) -> dict:
    action = event["action"]
    if action not in _SAFE_ACTIONS:
        raise ValueError(f"unsafe action: {action}")
    attempt, budget = int(event["attempt"]), int(event["budget"])
    credentials = boto3.Session().get_credentials()
    validate_presign_budget(budget, effective_horizon(credentials=credentials))
    config = _folder_config(event)
    resolved = resolve_commands(action, config)
    execution_id = compose_execution_id(event["run_id"], event["folder"], attempt)
    package_bucket, done_bucket, tmp_bucket = os.environ["PACKAGE_BUCKET_NAME"], os.environ["DONE_BUCKET_NAME"], os.environ["TMP_BUCKET_NAME"]
    key = f"{execution_id}.zip"
    alias = load_account_alias(config.account_alias)
    role_arn = f"arn:aws:iam::{alias.account_id}:role/{alias.role_name}"
    upstream_urls = event["upstream_urls"]
    if not isinstance(upstream_urls, dict):
        raise ValueError("upstream_urls must be an object")
    installers = ((config.binary, config.runtime_version), *_INSTALLERS)
    expiry = budget
    secrets = {"ARTIFACTS_DIR": "/tmp/artifacts"}
    for artifact in ("init.txt", "validate.txt", "plan.txt", "drift.json", "tfsec.json", "infracost.json"):
        name = artifact.upper().replace(".", "_")
        secrets[f"ARTIFACT_PUT_URL_{name}"] = s3.presign_put(tmp_bucket, f"{execution_id}/{artifact}", expiry)
    for binary, version in installers:
        upstream_url = upstream_urls.get(binary)
        if not isinstance(upstream_url, str) or not upstream_url:
            raise ValueError(f"upstream_urls missing URL for {binary}")
        name = binary.upper().replace("-", "_")
        cache_key = f"cache/{binary}/{version}"
        secrets[f"CACHE_GET_URL_{name}"] = s3.presign_get(package_bucket, cache_key, expiry)
        secrets[f"CACHE_PUT_URL_{name}"] = s3.presign_put(package_bucket, cache_key, expiry)
        secrets[f"UPSTREAM_URL_{name}"] = upstream_url
    secrets.update(_assume_target_role(role_arn, execution_id, budget, alias.max_ttl or 3600, alias.external_id))
    script = render(ScriptParams(resolved.verb, resolved.execution_target, config.binary, config.runtime_version, event["folder"], resolved.normalize_drift, resolved.extra_flags))
    payload = EnginePayload(execution_id, f"s3://{package_bucket}/{key}", "kms", None, base64.b64encode(json.dumps(resolved.cmds).encode()).decode(), f"s3://{done_bucket}/{execution_id}/done", resolved.execution_target)
    payload.validate()

    def package(encrypted: str) -> str:
        fd, destination = tempfile.mkstemp(suffix=".zip")
        os.close(fd)
        return build_package(event["folder"], destination, script, encrypted)

    try:
        prepare_and_submit(
            payload=payload.__dict__, secrets=secrets,
            encrypt=lambda plain: sops.encrypt_file(plain, os.environ["KMS_KEY_ARN"]),
            package=package,
            upload=lambda archive: s3.upload_file(archive, package_bucket, key),
            submit=lambda body: engine.invoke_init_job(os.environ["ENGINE_INIT_LAMBDA_NAME"], body),
        )
    except (ClientError, RuntimeError) as error:
        if has_credential_expiry_signature(str(error)):
            raise CredentialExpiredError("preparation credentials expired") from error
        raise
    return {"exec_id": execution_id, "attempt": attempt}
