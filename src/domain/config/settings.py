"""Load repo settings from iac-ci-settings DynamoDB table."""

from __future__ import annotations

import os

from src.platform.aws.dynamo import get_repo_settings
from src.core.models import RepoSettings


def load_settings(trigger_id: str, table_name: str = os.environ.get("SETTINGS_TABLE_NAME", "iac-ci-settings")) -> RepoSettings:
    """Load repo settings by trigger_id. Raises ValueError if not found."""
    return get_repo_settings(trigger_id, table_name=table_name)
