"""Parse per-folder .iac_ci/config.yaml into FolderConfig."""

from __future__ import annotations

from typing import Any

import yaml

from src.common.models import FolderConfig, GlobalSettings


def parse_folder_config(
    yaml_content: str, global_settings: GlobalSettings | None = None
) -> FolderConfig:
    """Parse raw YAML string into a FolderConfig.

    Global settings provide defaults for timeout and tf_runtime.
    """
    data = yaml.safe_load(yaml_content)
    if not data:
        data = {}
    return _build_folder_config(data, global_settings)


def load_folder_config(
    path: str, global_settings: GlobalSettings | None = None
) -> FolderConfig:
    """Load FolderConfig from a file path."""
    with open(path, "r") as f:
        return parse_folder_config(f.read(), global_settings)


def _build_folder_config(
    data: dict[str, Any], global_settings: GlobalSettings | None
) -> FolderConfig:
    defaults = global_settings or GlobalSettings()
    return FolderConfig(
        version=data.get("version", 1),
        apply=data.get("apply", True),
        destroy=data.get("destroy", False),
        timeout=data.get("timeout", defaults.default_timeout),
        tf_runtime=data.get("tf_runtime", defaults.tf_runtime),
    )
