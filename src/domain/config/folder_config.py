"""Strict per-folder configuration parsing."""
import re
from typing import Any
import yaml
from src.core.errors import ConfigValidationError
from src.core.models import FolderConfig, GlobalSettings

_RUNTIME = re.compile(r"^(tofu|terraform):\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
_TARGETS = {"lambda", "codebuild"}
def _validate(runtime: str, target: str, timeout: int, alias: str, extra_flags: object) -> tuple[str, ...]:
    if not _RUNTIME.fullmatch(runtime): raise ConfigValidationError("tf_runtime must use an allowlisted binary and SemVer")
    if target not in _TARGETS: raise ConfigValidationError("execution_target is not allowed")
    if not isinstance(timeout, int) or not 60 <= timeout <= 3600: raise ConfigValidationError("timeout must be between 60 and 3600")
    if not isinstance(alias, str) or not alias.strip(): raise ConfigValidationError("account_alias is required")
    if not isinstance(extra_flags, list) or not all(isinstance(flag, str) for flag in extra_flags): raise ConfigValidationError("extra_flags must be a list of strings")
    return tuple(extra_flags)
def parse_folder_config(yaml_content: str, global_settings: GlobalSettings | None = None) -> FolderConfig:
    data = yaml.safe_load(yaml_content) or {}
    if not isinstance(data, dict): raise ConfigValidationError("folder config must be a mapping")
    defaults = global_settings or GlobalSettings()
    runtime, timeout = data.get("tf_runtime", defaults.tf_runtime), data.get("timeout", defaults.default_timeout)
    target, alias, extra_flags = data.get("execution_target", "lambda"), data.get("account_alias"), data.get("extra_flags", [])
    return FolderConfig(version=data.get("version", 1), timeout=timeout, tf_runtime=runtime, account_alias=alias, execution_target=target, extra_flags=_validate(runtime, target, timeout, alias, extra_flags))
def load_folder_config(path: str, global_settings: GlobalSettings | None = None) -> FolderConfig:
    with open(path) as handle: return parse_folder_config(handle.read(), global_settings)
