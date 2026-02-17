"""Validate a parsed Command against folder configs and safety rules."""

from __future__ import annotations

from src.common.models import Command, FolderConfig, GlobalConfig


class ValidationError(Exception):
    """Raised when a command fails validation."""


def validate_command(
    command: Command,
    global_config: GlobalConfig,
    folder_configs: dict[str, FolderConfig] | None = None,
) -> None:
    """Validate a command. Raises ValidationError on failure.

    Args:
        command: The parsed command.
        global_config: The repo-root global config.
        folder_configs: Map of folder path -> FolderConfig (for folder-based commands).
    """
    folder_configs = folder_configs or {}

    if command.action == "confirm":
        # Confirm commands don't need folder validation
        return

    if command.action == "pipeline":
        _validate_pipeline(command, global_config)
        return

    if command.action == "costs":
        _validate_costs(command, global_config)
        return

    # Folder-based commands: plan, apply, destroy, report, drift
    if command.all_flag:
        # -all is only valid for report and drift
        if command.action not in ("report", "drift"):
            raise ValidationError(f"-all is not allowed for {command.action}")
        return

    if not command.folders:
        raise ValidationError(f"{command.action} requires at least one folder")

    for folder in command.folders:
        _validate_folder(command.action, folder, folder_configs)


def _validate_folder(
    action: str, folder: str, folder_configs: dict[str, FolderConfig]
) -> None:
    """Validate a single folder for the given action."""
    if folder not in folder_configs:
        raise ValidationError(
            f"Folder {folder!r} has no .iac_ci/config.yaml"
        )

    config = folder_configs[folder]

    if action == "apply" and not config.apply:
        raise ValidationError(
            f"apply is disabled for folder {folder!r} (apply: false in config)"
        )

    if action == "destroy" and not config.destroy:
        raise ValidationError(
            f"destroy is disabled for folder {folder!r} (destroy: false in config)"
        )


def _validate_pipeline(command: Command, global_config: GlobalConfig) -> None:
    """Validate a pipeline command."""
    if not command.pipeline_name:
        raise ValidationError("Pipeline name is required")

    if command.pipeline_name not in global_config.pipelines:
        available = ", ".join(global_config.pipelines.keys()) or "(none)"
        raise ValidationError(
            f"Pipeline {command.pipeline_name!r} not found. "
            f"Available: {available}"
        )


def _validate_costs(command: Command, global_config: GlobalConfig) -> None:
    """Validate a costs command."""
    if not command.report_name:
        raise ValidationError("Report name is required for costs")

    costs_reports = global_config.reports.get("costs", {})
    if command.report_name not in costs_reports:
        available = ", ".join(costs_reports.keys()) or "(none)"
        raise ValidationError(
            f"Cost report {command.report_name!r} not found. "
            f"Available: {available}"
        )
