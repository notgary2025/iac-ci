"""Shallow clone a repo to read .iac_ci configs."""

from __future__ import annotations

import os
import subprocess
import tempfile
from typing import Optional

from src.core.logging import get_logger

logger = get_logger(__name__)


def shallow_clone(
    git_url: str,
    commit_hash: Optional[str] = None,
    branch: Optional[str] = None,
    token: Optional[str] = None,
) -> str:
    """Shallow clone a repo to a temp directory. Returns the clone path.

    The clone is depth=1 — just enough to read config files.
    """
    clone_dir = tempfile.mkdtemp(prefix="iac-ci-clone-")

    # Insert token into HTTPS URL if provided
    if token and git_url.startswith("https://"):
        # https://github.com/org/repo -> https://<token>@github.com/org/repo
        authed_url = git_url.replace("https://", f"https://x-access-token:{token}@")
    else:
        authed_url = git_url

    cmd = ["git", "clone", "--depth", "1"]
    if branch:
        cmd.extend(["--branch", branch])
    cmd.extend([authed_url, clone_dir])

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        logger.error("Git clone failed")
        raise RuntimeError("git clone failed")

    # If commit_hash specified and no branch, fetch that specific commit
    if commit_hash and not branch:
        fetch_cmd = ["git", "-C", clone_dir, "fetch", "origin", commit_hash]
        fetch_result = subprocess.run(fetch_cmd, capture_output=True, text=True, timeout=60)
        if fetch_result.returncode != 0:
            raise RuntimeError("git fetch of pinned commit failed")
        checkout_cmd = ["git", "-C", clone_dir, "checkout", commit_hash]
        checkout_result = subprocess.run(checkout_cmd, capture_output=True, text=True, timeout=60)
        if checkout_result.returncode != 0:
            raise RuntimeError("git checkout of pinned commit failed")

    return clone_dir


def read_file_from_clone(clone_dir: str, relative_path: str) -> Optional[str]:
    """Read a file from the cloned repo. Returns None if not found."""
    full_path = os.path.join(clone_dir, relative_path)
    if not os.path.isfile(full_path):
        return None
    with open(full_path, "r") as f:
        return f.read()


def cleanup_clone(clone_dir: str) -> None:
    """Remove the temporary clone directory."""
    import shutil
    if os.path.isdir(clone_dir):
        shutil.rmtree(clone_dir, ignore_errors=True)
