"""
Lambda platform adapter.

Receives a Lambda event, deserializes the buildspec, runs
``BuildExecutor`` in-process, and writes results to S3.
Replaces the legacy ``main.py`` → ``main_tf.py`` → ``TF_Lambda`` chain.
"""

import glob
import json
import os
import shutil
import traceback
from time import time
from typing import Optional

import boto3

from iac_ci.executor.buildspec import BuildSpec
from iac_ci.executor.executor import BuildExecutor
from iac_ci.executor.logger import ExecutorLogger


class LambdaAdapter:
    """Thin adapter that bridges Lambda events to ``BuildExecutor``."""

    def __init__(self, event: dict, context=None):
        self.event = event
        self.context = context
        self.start_time = int(time())
        self.s3 = boto3.client("s3")

    def handle(self) -> dict:
        """Main entry point called from the Lambda handler."""
        execution_id = self.event.get("execution_id") or os.environ.get(
            "EXECUTION_ID"
        )
        logger = ExecutorLogger(execution_id=execution_id)

        if execution_id:
            os.environ["EXECUTION_ID"] = execution_id

        output_bucket = (
            self.event.get("output_bucket")
            or os.environ.get("OUTPUT_BUCKET")
        )

        # Clean /tmp from prior invocations
        self._cleanup_tmp(logger)
        self._setup_lambda_env()

        # Mark initiated
        if output_bucket and execution_id:
            self._s3_put(
                output_bucket,
                f"executions/{execution_id}/initiated",
                str(self.start_time),
            )

        try:
            result = self._execute(logger, execution_id, output_bucket)
        except Exception as exc:
            tb = traceback.format_exc()
            logger.error(f"Execution error: {exc}")
            result = {
                "statusCode": 500,
                "body": json.dumps(
                    {
                        "status": "error",
                        "error": str(exc),
                        "traceback": tb,
                    }
                ),
            }
            if output_bucket and execution_id:
                self._s3_put(
                    output_bucket,
                    f"executions/{execution_id}/result.json",
                    json.dumps(
                        {
                            "execution_id": execution_id,
                            "status": "error",
                            "error": str(exc),
                            "traceback": tb,
                            "start_time": self.start_time,
                            "done": True,
                            "end_time": int(time()),
                        }
                    ),
                    content_type="application/json",
                )

        # Done marker
        if output_bucket and execution_id:
            self._s3_put(
                output_bucket,
                f"executions/{execution_id}/done",
                str(int(time())),
            )

        logger.debug("Lambda execution complete")
        self._cleanup_tmp(logger)
        return result

    def _execute(
        self,
        logger: ExecutorLogger,
        execution_id: Optional[str],
        output_bucket: Optional[str],
    ) -> dict:
        """Deserialize buildspec and run BuildExecutor."""
        spec = self._parse_buildspec()

        env_overrides = self._extract_env_overrides()
        build_timeout = int(self.event.get("build_timeout", 800))

        executor = BuildExecutor(
            buildspec=spec,
            env_overrides=env_overrides,
            working_dir="/tmp",
            build_timeout=build_timeout,
            execution_id=execution_id,
        )

        exec_result = executor.run()
        result_dict = exec_result.to_dict()
        result_dict["execution_id"] = execution_id
        result_dict["start_time"] = self.start_time
        result_dict["end_time"] = int(time())
        result_dict["done"] = True

        if output_bucket and execution_id:
            self._s3_put(
                output_bucket,
                f"executions/{execution_id}/result.json",
                json.dumps(result_dict),
                content_type="application/json",
            )

        status_code = 200 if exec_result.status else 400
        return {
            "statusCode": status_code,
            "body": json.dumps(result_dict),
        }

    def _parse_buildspec(self) -> BuildSpec:
        """Extract buildspec from the Lambda event.

        Supports:
        - ``event["buildspec"]`` — dict
        - Legacy format with ``event["cmds_b64"]`` / ``event["env_vars_b64"]``
        """
        if "buildspec" in self.event:
            raw = self.event["buildspec"]
            return BuildSpec.from_dict(raw)

        # Legacy: reconstruct from cmds_b64 + env_vars_b64
        import base64

        cmds_raw = {}
        if self.event.get("cmds_b64"):
            decoded = base64.b64decode(self.event["cmds_b64"]).decode("utf-8")
            cmds_raw = json.loads(decoded)

        env_vars = {}
        if self.event.get("env_vars_b64"):
            decoded = base64.b64decode(self.event["env_vars_b64"]).decode(
                "utf-8"
            )
            env_vars = json.loads(decoded)

        cmds_raw["env_vars"] = env_vars
        return BuildSpec.from_dict(cmds_raw)

    def _extract_env_overrides(self) -> dict:
        """Pull env var overrides from the event."""
        import base64

        env = {}
        if self.event.get("env_vars_b64"):
            decoded = base64.b64decode(self.event["env_vars_b64"]).decode(
                "utf-8"
            )
            env = json.loads(decoded)
        if self.event.get("build_env_vars"):
            env.update(self.event["build_env_vars"])
        return env

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _cleanup_tmp(logger: Optional[ExecutorLogger] = None):
        """Remove all files/dirs in /tmp from prior runs."""
        try:
            for f in glob.glob("/tmp/*"):
                if os.path.isfile(f):
                    os.remove(f)
                elif os.path.isdir(f):
                    shutil.rmtree(f, ignore_errors=True)
        except Exception as exc:
            if logger:
                logger.debug(f"Cleanup error: {exc}")

    @staticmethod
    def _setup_lambda_env():
        """Set HOME and create directories needed in Lambda."""
        os.makedirs("/tmp/lambda", exist_ok=True)
        os.environ["HOME"] = "/tmp/lambda"

    def _s3_put(self, bucket, key, body, content_type="text/plain"):
        try:
            self.s3.put_object(
                Bucket=bucket,
                Key=key,
                Body=body,
                ContentType=content_type,
            )
        except Exception:
            pass
