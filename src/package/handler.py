"""Lambda handler: iac-ci-validate-and-build

Shallow clones repo, reads configs, validates, resolves commands,
and builds the engine job payload.
"""

from __future__ import annotations

import os
from typing import Any

from src.common.github import GitHubClient
from src.common.logging import get_logger
from src.common.ssm import get_github_token
from src.command.validator import ValidationError, validate_command
from src.command.grammar import parse_command
from src.common.models import Command, FolderConfig, GlobalConfig
from src.config.global_config import parse_global_config
from src.config.folder_config import parse_folder_config
from src.package.git_clone import (
    cleanup_clone,
    read_file_from_clone,
    shallow_clone,
)
from src.package.job_builder import (
    build_cost_payload,
    build_job_payload,
    build_pipeline_payload,
)

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-validate-and-build."""
    webhook_info = event["webhook_info"]
    settings = event["settings"]
    action = event["action"]
    folders = event.get("folders", [])
    all_flag = event.get("all_flag", False)
    pipeline_name = event.get("pipeline_name")
    report_name = event.get("report_name")

    repo_name = webhook_info["repo_name"]
    pr_number = webhook_info.get("pr_number")
    issue_number = webhook_info.get("issue_number")
    commit_hash = webhook_info.get("commit_hash")
    username = webhook_info.get("username", "")

    git_url = settings["git_url"]
    git_token_ssm = settings["ssm_iac_ci_github_token"]

    # Get token for clone
    token = get_github_token(git_token_ssm)
    git_token_location = f"aws:::ssm:{git_token_ssm}"

    # Shallow clone to read configs
    clone_dir = None
    try:
        clone_dir = shallow_clone(git_url, commit_hash=commit_hash, token=token)

        # Load global config
        global_yaml = read_file_from_clone(clone_dir, ".iac_ci/config.yaml")
        global_config = parse_global_config(global_yaml or "")

        # Handle costs action (no folder configs needed)
        if action == "costs":
            payload = build_cost_payload(
                report_name=report_name,
                global_config=global_config,
                repo_name=repo_name,
                pr_number=pr_number,
                issue_number=issue_number,
                git_token_location=git_token_location,
                username=username,
                commit_hash=commit_hash,
            )
            return {**event, "job_payload": payload.to_dict()}

        # Resolve pipeline folders
        if action == "pipeline":
            folders = global_config.pipelines.get(pipeline_name, [])

        # Resolve -all flag: list folders with .iac_ci/config.yaml
        if all_flag:
            if event.get("auto_plan"):
                # Auto-plan on PR push: only plan folders with changed files
                folders = _discover_changed_folders(
                    clone_dir, repo_name, pr_number, token
                )
            else:
                # Explicit -all flag: plan every folder
                folders = _discover_all_folders(clone_dir)
            all_flag = False  # resolved to concrete folders

        # Load per-folder configs
        folder_configs: dict[str, FolderConfig] = {}
        for folder in folders:
            folder_yaml = read_file_from_clone(
                clone_dir, os.path.join(folder, ".iac_ci/config.yaml")
            )
            if folder_yaml:
                folder_configs[folder] = parse_folder_config(
                    folder_yaml, global_config.settings
                )

        # Validate
        cmd = Command(
            action=action,
            folders=folders,
            all_flag=all_flag,
            pipeline_name=pipeline_name,
            report_name=report_name,
        )
        validate_command(cmd, global_config, folder_configs)

        # Build payload
        if action == "pipeline":
            payload = build_pipeline_payload(
                pipeline_name=pipeline_name,
                global_config=global_config,
                folder_configs=folder_configs,
                repo_name=repo_name,
                pr_number=pr_number,
                issue_number=issue_number,
                git_token_location=git_token_location,
                username=username,
                commit_hash=commit_hash,
            )
        else:
            ssm_paths = []
            if settings.get("ssm_infracost_api_key"):
                ssm_paths.append(settings["ssm_infracost_api_key"])

            payload = build_job_payload(
                action=action,
                folders=folders,
                folder_configs=folder_configs,
                global_config=global_config,
                repo_name=repo_name,
                pr_number=pr_number,
                issue_number=issue_number,
                git_token_location=git_token_location,
                username=username,
                ssm_paths=ssm_paths or None,
                commit_hash=commit_hash,
            )

        logger.info("Job payload built", extra={
            "action": action,
            "repo": repo_name,
            "order_count": len(payload.orders),
        })

        return {
            **event,
            "job_payload": payload.to_dict(),
            "poll_interval": global_config.settings.poll_interval,
            "job_timeout": global_config.settings.job_timeout,
        }

    except ValidationError as e:
        logger.warning("Validation failed", extra={
            "error": str(e),
            "repo": repo_name,
        })
        return {**event, "validation_error": str(e)}

    finally:
        if clone_dir:
            cleanup_clone(clone_dir)


def _discover_changed_folders(
    clone_dir: str, repo_name: str, pr_number: int, token: str
) -> list[str]:
    """Find folders with .iac_ci/config.yaml that contain changed files in the PR."""
    all_config_folders = set(_discover_all_folders(clone_dir))

    gh = GitHubClient(token)
    changed_files = gh.get_pr_changed_files(repo_name, pr_number)

    # Extract directories from changed files, normalize .iac_ci paths
    changed_dirs = set()
    for f in changed_files:
        path = f["filename"]
        if "/" in path:
            dir_path = "/".join(path.split("/")[:-1])
            # Strip /.iac_ci suffix if present
            if "/.iac_ci" in dir_path:
                dir_path = dir_path.split("/.iac_ci")[0]
            changed_dirs.add(dir_path)

    # Match: find config folders that contain changed directories
    affected = set()
    for d in changed_dirs:
        for folder in all_config_folders:
            if d == folder or d.startswith(folder + "/"):
                affected.add(folder)

    return sorted(affected)


def _discover_all_folders(clone_dir: str) -> list[str]:
    """Find all folders in the repo that have .iac_ci/config.yaml."""
    folders = []
    for root, dirs, files in os.walk(clone_dir):
        # Skip .git and hidden directories
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        iac_ci_dir = os.path.join(root, ".iac_ci")
        if os.path.isdir(iac_ci_dir) and os.path.isfile(
            os.path.join(iac_ci_dir, "config.yaml")
        ):
            rel_path = os.path.relpath(root, clone_dir)
            if rel_path != ".":
                folders.append(rel_path)
    return sorted(folders)
