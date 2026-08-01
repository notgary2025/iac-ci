"""Resolve pinned repository configuration into the outer workflow contract."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from src.core.errors import ConfigResolutionError, ConfigValidationError
from src.domain.command.grammar import ParseError, parse_command
from src.domain.config.folder_config import parse_folder_config
from src.domain.config.global_config import parse_global_config

_CONFIG_PATH = Path(".iac_ci/config.yaml")
_SHARED_INSTALLERS = frozenset({"tfsec", "infracost"})


def resolve_outer_state(clone_dir: str, command_text: str, upstream_urls: object) -> dict[str, Any]:
    """Return validated safe-lane inputs for a command against a pinned clone.

    Only paths rooted in the cloned repository are accepted.  The root config is
    global settings; folder configs live beneath a folder's ``.iac_ci`` directory.
    """
    try:
        command = parse_command(command_text)
    except ParseError as error:
        raise ConfigResolutionError(str(error)) from error
    if command.action not in {"plan", "drift", "validate", "report"}:
        return {}

    root = Path(clone_dir).resolve()
    global_settings = _global_settings(root)
    folders = _discover_folders(root) if command.all_flag else command.folders
    if not folders:
        raise ConfigResolutionError("no configured folders found")

    configs = {
        folder: _read_folder_config(root, folder, global_settings)
        for folder in folders
    }
    return {
        "folder_configs": configs,
        "upstream_urls": _validated_upstream_urls(upstream_urls, configs),
    }


def _global_settings(root: Path):
    path = root / _CONFIG_PATH
    if not path.is_file():
        return None
    try:
        return parse_global_config(path.read_text()).settings
    except (OSError, ConfigValidationError) as error:
        raise ConfigResolutionError("repository global configuration is invalid") from error


def _discover_folders(root: Path) -> list[str]:
    folders = []
    for path in root.rglob(str(_CONFIG_PATH)):
        folder_path = path.parent.parent
        if folder_path == root:
            continue
        folders.append(folder_path.relative_to(root).as_posix())
    return sorted(folders)


def _read_folder_config(root: Path, folder: str, global_settings: object) -> dict[str, Any]:
    candidate = (root / folder).resolve()
    if root not in candidate.parents or candidate == root:
        raise ConfigResolutionError(f"unknown folder: {folder}")
    if not candidate.is_dir():
        raise ConfigResolutionError(f"unknown folder: {folder}")
    path = candidate / _CONFIG_PATH
    if not path.is_file():
        raise ConfigResolutionError(f"missing configuration for folder: {folder}")
    try:
        config = parse_folder_config(path.read_text(), global_settings)
    except (OSError, ConfigValidationError) as error:
        raise ConfigResolutionError(f"invalid configuration for folder: {folder}") from error
    return asdict(config)


def _validated_upstream_urls(raw_urls: object, configs: dict[str, dict[str, Any]]) -> dict[str, str]:
    if not isinstance(raw_urls, dict):
        raise ConfigResolutionError("upstream_urls settings must be an object")
    required = _SHARED_INSTALLERS | {str(config["tf_runtime"]).split(":", 1)[0] for config in configs.values()}
    urls: dict[str, str] = {}
    for binary in sorted(required):
        url = raw_urls.get(binary)
        if not isinstance(url, str) or not url.startswith("https://"):
            raise ConfigResolutionError(f"upstream_urls missing a valid URL for {binary}")
        urls[binary] = url
    return urls
