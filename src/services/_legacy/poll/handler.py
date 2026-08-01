"""Lambda handler: iac-ci-poll-done

Check if the engine job is done by looking for the S3 done marker.
"""

from __future__ import annotations

import time
from typing import Any

from src.core.logging import get_logger
from src.platform.aws.s3 import get_json, head_object

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-poll-done."""
    done_bucket = event.get("done_bucket", "")
    done_key = event.get("done_key", "")
    run_id = event.get("run_id", "")
    job_timeout = event.get("job_timeout", 1800)
    submit_time = event.get("submit_time")

    if not submit_time:
        # First poll — record start time
        submit_time = int(time.time())
        event["submit_time"] = submit_time

    # Check if done marker exists
    if done_bucket and done_key:
        done_data = get_json(done_bucket, done_key)
        if done_data:
            logger.info("Job done", extra={
                "run_id": run_id,
                "status": done_data.get("status"),
            })
            return {
                **event,
                "done": True,
                "timed_out": False,
                "done_status": done_data.get("status", "unknown"),
                "done_summary": done_data.get("summary", {}),
            }

    # Check timeout
    elapsed = int(time.time()) - submit_time
    if elapsed >= job_timeout:
        logger.warning("Job timed out", extra={
            "run_id": run_id,
            "elapsed": elapsed,
            "job_timeout": job_timeout,
        })
        return {
            **event,
            "done": False,
            "timed_out": True,
        }

    # Not done yet
    return {
        **event,
        "done": False,
        "timed_out": False,
    }
