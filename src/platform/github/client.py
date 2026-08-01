"""GitHub API client for PR comment operations."""

from __future__ import annotations

import hashlib
import hmac
from typing import Optional

import requests

GITHUB_API = "https://api.github.com"


class GitHubClient:
    """Minimal GitHub REST API client for PR comments."""

    def __init__(self, token: str):
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
        })

    def create_comment(self, repo: str, pr_number: int, body: str) -> int:
        """Create a PR comment. Returns comment_id."""
        url = f"{GITHUB_API}/repos/{repo}/issues/{pr_number}/comments"
        resp = self.session.post(url, json={"body": body})
        resp.raise_for_status()
        return resp.json()["id"]

    def update_comment(self, repo: str, comment_id: int, body: str) -> None:
        """Update an existing PR comment."""
        url = f"{GITHUB_API}/repos/{repo}/issues/comments/{comment_id}"
        resp = self.session.patch(url, json={"body": body})
        resp.raise_for_status()

    def delete_comment(self, repo: str, comment_id: int) -> None:
        """Delete a PR comment."""
        url = f"{GITHUB_API}/repos/{repo}/issues/comments/{comment_id}"
        resp = self.session.delete(url)
        resp.raise_for_status()

    def find_comment_by_tag(
        self, repo: str, pr_number: int, tag: str
    ) -> Optional[int]:
        """Search PR comments for one containing the search tag. Returns comment_id or None."""
        url = f"{GITHUB_API}/repos/{repo}/issues/{pr_number}/comments"
        page = 1
        while True:
            resp = self.session.get(url, params={"page": page, "per_page": 100})
            resp.raise_for_status()
            comments = resp.json()
            if not comments:
                break
            for comment in comments:
                if tag in comment.get("body", ""):
                    return comment["id"]
            page += 1
        return None

    def find_comments_by_tag(
        self, repo: str, pr_number: int, tag: str
    ) -> list[int]:
        """Find all PR comments containing the search tag."""
        url = f"{GITHUB_API}/repos/{repo}/issues/{pr_number}/comments"
        matches = []
        page = 1
        while True:
            resp = self.session.get(url, params={"page": page, "per_page": 100})
            resp.raise_for_status()
            comments = resp.json()
            if not comments:
                break
            for comment in comments:
                if tag in comment.get("body", ""):
                    matches.append(comment["id"])
            page += 1
        return matches

    def upsert_comment(
        self, repo: str, pr_number: int, body: str, tag: str
    ) -> int:
        """Find existing comment by tag and update, or create new. Returns comment_id."""
        existing = self.find_comment_by_tag(repo, pr_number, tag)
        if existing:
            self.update_comment(repo, existing, body)
            return existing
        return self.create_comment(repo, pr_number, body)

    def delete_and_repost(
        self, repo: str, pr_number: int, body: str, tag: str
    ) -> int:
        """Delete existing comment by tag, then post new one at bottom of thread."""
        existing = self.find_comment_by_tag(repo, pr_number, tag)
        if existing:
            self.delete_comment(repo, existing)
        return self.create_comment(repo, pr_number, body)

    def cleanup_comments(
        self, repo: str, pr_number: int, tags: list[str]
    ) -> int:
        """Delete all comments matching any of the given tags. Returns count deleted."""
        deleted = 0
        for tag in tags:
            comment_ids = self.find_comments_by_tag(repo, pr_number, tag)
            for cid in comment_ids:
                self.delete_comment(repo, cid)
                deleted += 1
        return deleted

    def get_pr_changed_files(self, repo: str, pr_number: int) -> list[dict]:
        """Fetch all changed files for a PR (paginated).

        Returns list of file dicts with 'filename', 'status', etc.
        """
        url = f"{GITHUB_API}/repos/{repo}/pulls/{pr_number}/files"
        files = []
        page = 1
        while True:
            resp = self.session.get(url, params={"page": page, "per_page": 100})
            resp.raise_for_status()
            batch = resp.json()
            if not batch:
                break
            files.extend(batch)
            page += 1
        return files

    def get_pr_head_sha(self, repo: str, pr_number: int) -> str:
        """Get the HEAD commit SHA for a PR."""
        url = f"{GITHUB_API}/repos/{repo}/pulls/{pr_number}"
        resp = self.session.get(url)
        resp.raise_for_status()
        return resp.json()["head"]["sha"]


def get_pr_head_sha(pr_api_url: str, token: str) -> str:
    """Fetch the head SHA for a pull request via GitHub API.

    Args:
        pr_api_url: Full GitHub API URL (e.g. https://api.github.com/repos/org/repo/pulls/123)
        token: GitHub token for authentication
    """
    resp = requests.get(
        pr_api_url,
        headers={
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["head"]["sha"]

def get_pull_request(pr_api_url: str, token: str) -> dict:
    """Fetch one PR document for immutable SHA and fork checks."""
    response = requests.get(pr_api_url, headers={"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}, timeout=10)
    response.raise_for_status()
    return response.json()

def get_collaborator_permission(repo: str, username: str, token: str) -> str:
    """Return GitHub's raw permission level; callers own the policy."""
    response = requests.get(f"{GITHUB_API}/repos/{repo}/collaborators/{username}/permission", headers={"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}, timeout=10)
    if response.status_code == 404: return "none"
    response.raise_for_status()
    return str(response.json().get("permission", "none"))


def generate_search_tag(repo_name: str, pr_number: int, suffix: str = "") -> str:
    """Generate a deterministic search tag for PR comment tracking.

    Format: iac-ci:::tag::{md5_hash}
    """
    raw = f"{repo_name}{pr_number}{suffix}"
    md5 = hashlib.md5(raw.encode()).hexdigest()
    return f"iac-ci:::tag::{md5}"


def verify_webhook_signature(
    payload_body: bytes, signature: str, secret: str
) -> bool:
    """Verify GitHub webhook HMAC-SHA256 signature."""
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"), payload_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
