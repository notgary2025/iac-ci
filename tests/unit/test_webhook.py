"""Tests for webhook handling."""

import hashlib
import hmac
import json
import pytest

from src.webhook.validate import verify_signature
from src.webhook.parse_event import parse_github_event


class TestVerifySignature:
    def test_valid_signature(self):
        body = b'{"test": "payload"}'
        secret = "test-secret"
        sig = "sha256=" + hmac.new(
            secret.encode(), body, hashlib.sha256
        ).hexdigest()
        assert verify_signature(body, sig, secret) is True

    def test_invalid_signature(self):
        body = b'{"test": "payload"}'
        assert verify_signature(body, "sha256=bad", "test-secret") is False

    def test_missing_prefix(self):
        assert verify_signature(b"body", "nope", "secret") is False

    def test_empty_signature(self):
        assert verify_signature(b"body", "", "secret") is False


class TestParseGitHubEvent:
    def test_ping_ignored(self):
        result = parse_github_event("ping", {}, "trigger1")
        assert result is None

    def test_issue_comment_plan(self):
        payload = {
            "action": "created",
            "comment": {
                "body": "plan iac-ci terraform/vpc",
                "user": {"login": "gear"},
            },
            "issue": {
                "number": 42,
                "pull_request": {"url": "..."},
            },
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issue_comment", payload, "trigger1")
        assert result is not None
        assert result.event_type == "issue_comment"
        assert result.pr_number == 42
        assert result.comment_body == "plan iac-ci terraform/vpc"
        assert result.username == "gear"
        assert result.trigger_id == "trigger1"

    def test_issue_comment_non_command(self):
        payload = {
            "action": "created",
            "comment": {"body": "LGTM!", "user": {"login": "gear"}},
            "issue": {"number": 42, "pull_request": {"url": "..."}},
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issue_comment", payload, "trigger1")
        assert result is None

    def test_issue_comment_not_created(self):
        payload = {
            "action": "edited",
            "comment": {"body": "plan iac-ci terraform/vpc", "user": {"login": "gear"}},
            "issue": {"number": 42, "pull_request": {"url": "..."}},
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issue_comment", payload, "trigger1")
        assert result is None

    def test_pull_request_opened(self):
        payload = {
            "action": "opened",
            "pull_request": {
                "number": 42,
                "user": {"login": "gear"},
                "head": {"sha": "abc123"},
            },
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("pull_request", payload, "trigger1")
        assert result is not None
        assert result.event_type == "pull_request"
        assert result.pr_number == 42
        assert result.commit_hash == "abc123"

    def test_pull_request_closed_ignored(self):
        payload = {
            "action": "closed",
            "pull_request": {"number": 42, "user": {"login": "gear"}, "head": {"sha": "abc"}},
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("pull_request", payload, "trigger1")
        assert result is None

    def test_issue_opened_with_command(self):
        payload = {
            "action": "opened",
            "issue": {
                "number": 10,
                "body": "report iac-ci -all",
                "user": {"login": "gear"},
            },
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issues", payload, "trigger1")
        assert result is not None
        assert result.event_type == "issues"
        assert result.issue_number == 10
        assert result.comment_body == "report iac-ci -all"

    def test_issue_opened_no_command(self):
        payload = {
            "action": "opened",
            "issue": {
                "number": 10,
                "body": "This is a regular issue",
                "user": {"login": "gear"},
            },
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issues", payload, "trigger1")
        assert result is None

    def test_issue_comment_on_issue(self):
        """Issue comments on issues (not PRs) should set issue_number."""
        payload = {
            "action": "created",
            "comment": {
                "body": "report iac-ci -all",
                "user": {"login": "gear"},
            },
            "issue": {"number": 10},  # no pull_request key
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issue_comment", payload, "trigger1")
        assert result is not None
        assert result.pr_number is None
        assert result.issue_number == 10

    def test_unknown_event_type(self):
        result = parse_github_event("push", {}, "trigger1")
        assert result is None
