"""Resolve action + folder config into concrete shell commands for the engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.common.models import FolderConfig, GlobalSettings


@dataclass
class ResolvedOrder:
    """Result of command resolution for a single folder."""

    cmds: list[str]
    timeout: int
    execution_target: str


def resolve_plan(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve plan action into concrete commands."""
    b = folder_config.binary
    return ResolvedOrder(
        cmds=[
            f"{b} init -no-color",
            f"{b} fmt -check -no-color",
            f"{b} validate -no-color",
            f"{b} plan -out=plan.out -no-color",
            f"{b} show -json plan.out > plan.json",
            "tfsec . --format json --out tfsec.json --no-color || true",
            "infracost breakdown --path . --format json --out-file infracost.json || true",
        ],
        timeout=folder_config.timeout,
        execution_target="lambda",
    )


def resolve_apply(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve apply action into concrete commands."""
    b = folder_config.binary
    return ResolvedOrder(
        cmds=[
            f"{b} init -no-color",
            f"{b} apply -auto-approve -no-color",
        ],
        timeout=folder_config.timeout,
        execution_target="codebuild",  # CodeBuild for mutating operations
    )


def resolve_destroy(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve destroy action into concrete commands."""
    b = folder_config.binary
    return ResolvedOrder(
        cmds=[
            f"{b} init -no-color",
            f"{b} destroy -auto-approve -no-color",
        ],
        timeout=folder_config.timeout,
        execution_target="codebuild",
    )


def resolve_drift(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve drift action into concrete commands."""
    b = folder_config.binary
    return ResolvedOrder(
        cmds=[
            f"{b} init -no-color",
            f"{b} plan -detailed-exitcode -no-color",
            # exit code 2 = changes detected = drift = failure
        ],
        timeout=folder_config.timeout,
        execution_target="lambda",
    )


def resolve_report(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve report action — same as plan (full analysis)."""
    return resolve_plan(folder_config)


RESOLVERS = {
    "plan": resolve_plan,
    "apply": resolve_apply,
    "destroy": resolve_destroy,
    "drift": resolve_drift,
    "report": resolve_report,
}


def resolve_commands(
    action: str, folder_config: FolderConfig
) -> ResolvedOrder:
    """Resolve an action into concrete commands for a folder.

    Raises KeyError if action is not supported.
    """
    resolver = RESOLVERS.get(action)
    if not resolver:
        raise KeyError(f"No resolver for action: {action!r}")
    return resolver(folder_config)
