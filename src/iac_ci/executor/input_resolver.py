"""
Input resolver for build execution.

Resolves all input sources (plain variables, SSM Parameter Store,
Secrets Manager, S3 source packages) into environment variables
before any build phase runs.  Uses boto3 exclusively — no aws cli
dependency for input resolution.
"""

import base64
import json
import os
import tempfile
import zipfile
from io import BytesIO
from typing import Dict, Optional

from iac_ci.executor.buildspec import BuildSpec, EnvSpec
from iac_ci.executor.logger import ExecutorLogger


class InputResolver:
    """Resolve buildspec env section into os.environ / env dict."""

    def __init__(
        self,
        logger: Optional[ExecutorLogger] = None,
        boto_session=None,
    ):
        self.logger = logger or ExecutorLogger()
        self._session = boto_session

    def _get_session(self):
        if self._session is None:
            import boto3
            self._session = boto3.Session()
        return self._session

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def resolve_all(self, spec: BuildSpec, env: Dict[str, str]) -> Dict[str, str]:
        """Resolve every input source and merge into *env*.

        Resolution order (later overrides earlier):
        1. env.variables
        2. env.parameter-store
        3. env.secrets-manager
        4. env.s3 (download + extract)
        5. Encrypted .env files inside the extracted zip
        """
        self.resolve_variables(spec.env, env)
        self.resolve_ssm_params(spec.env, env)
        self.resolve_secrets(spec.env, env)
        self.resolve_s3_source(spec.env, env)
        return env

    # ------------------------------------------------------------------
    # Individual resolvers
    # ------------------------------------------------------------------

    def resolve_variables(self, env_spec: EnvSpec, env: Dict[str, str]):
        """Set plain environment variables."""
        for key, value in env_spec.variables.items():
            env[key] = value
            os.environ[key] = value
            self.logger.debug(f"env.variables: {key}")

    def resolve_ssm_params(self, env_spec: EnvSpec, env: Dict[str, str]):
        """Fetch SSM Parameter Store values via boto3."""
        if not env_spec.parameter_store:
            return

        session = self._get_session()
        ssm = session.client("ssm")

        for env_name, ssm_path in env_spec.parameter_store.items():
            self.logger.debug(f"env.parameter-store: fetching {ssm_path}")
            try:
                resp = ssm.get_parameter(Name=ssm_path, WithDecryption=True)
                value = resp["Parameter"]["Value"]
                env[env_name] = value
                os.environ[env_name] = value
            except Exception as exc:
                self.logger.error(
                    f"Failed to resolve SSM param {ssm_path}: {exc}"
                )

    def resolve_secrets(self, env_spec: EnvSpec, env: Dict[str, str]):
        """Fetch Secrets Manager values via boto3."""
        if not env_spec.secrets_manager:
            return

        session = self._get_session()
        sm = session.client("secretsmanager")

        for env_name, secret_ref in env_spec.secrets_manager.items():
            self.logger.debug(f"env.secrets-manager: fetching {secret_ref}")
            try:
                resp = sm.get_secret_value(SecretId=secret_ref)
                value = resp.get("SecretString", "")
                env[env_name] = value
                os.environ[env_name] = value
            except Exception as exc:
                self.logger.error(
                    f"Failed to resolve secret {secret_ref}: {exc}"
                )

    def resolve_s3_source(self, env_spec: EnvSpec, env: Dict[str, str]):
        """Download and extract S3 zip source package."""
        s3_spec = env_spec.s3
        if not s3_spec:
            return

        bucket = s3_spec.get("bucket") or env.get("REMOTE_SRC_BUCKET", "")
        key = s3_spec.get("key") or env.get("REMOTE_SRC_BUCKET_KEY", "")
        raw_extract = s3_spec.get("extract_to", "/tmp/workspace")

        # expand env vars in extract_to
        extract_to = os.path.expandvars(raw_extract)

        if not bucket or not key:
            self.logger.warn("env.s3: bucket or key missing, skipping")
            return

        self.logger.debug(f"env.s3: downloading s3://{bucket}/{key}")
        session = self._get_session()
        s3 = session.client("s3")

        zip_buf = BytesIO()
        try:
            s3.download_fileobj(bucket, key, zip_buf)
        except Exception as exc:
            self.logger.error(f"S3 download failed: {exc}")
            return

        zip_buf.seek(0)
        os.makedirs(extract_to, exist_ok=True)

        try:
            with zipfile.ZipFile(zip_buf, "r") as zf:
                zf.extractall(extract_to)
            self.logger.debug(f"env.s3: extracted to {extract_to}")
        except Exception as exc:
            self.logger.error(f"Zip extraction failed: {exc}")

    # ------------------------------------------------------------------
    # Encrypted .env file helpers (used after S3 extraction)
    # ------------------------------------------------------------------

    def resolve_env_files(self, run_dir: str, env: Dict[str, str]):
        """Decode ``*.env.enc`` files found in *run_dir* and merge into *env*.

        The legacy format stores base64-encoded KEY=VALUE lines.
        """
        for filename in ("build_env_vars.env.enc", "ssm.env.enc"):
            filepath = os.path.join(run_dir, filename)
            if not os.path.exists(filepath):
                continue
            self.logger.debug(f"Loading env file: {filepath}")
            try:
                with open(filepath, "rb") as f:
                    encoded = f.read()
                decoded = base64.b64decode(encoded).decode("utf-8")
                for line in decoded.strip().splitlines():
                    if "=" in line:
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip()
                        env[k] = v
                        os.environ[k] = v
            except Exception as exc:
                self.logger.error(f"Failed to load env file {filepath}: {exc}")
