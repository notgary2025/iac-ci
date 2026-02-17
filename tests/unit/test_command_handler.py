"""Tests for the parse-command Lambda handler."""

import pytest

from src.command.handler import handler


def _event(comment_body=None, event_type="issue_comment", pr_number=42, issue_number=None):
    return {
        "webhook_info": {
            "event_type": event_type,
            "action": "created",
            "repo_name": "org/repo",
            "pr_number": pr_number,
            "issue_number": issue_number,
            "comment_body": comment_body,
            "username": "gear",
            "trigger_id": "t1",
        },
        "settings": {"trigger_id": "t1"},
    }


class TestCommandHandler:
    def test_plan_command(self):
        result = handler(_event("plan iac-ci terraform/vpc"), None)
        assert result["action"] == "plan"
        assert result["folders"] == ["terraform/vpc"]

    def test_confirm_command(self):
        result = handler(_event("confirm apply abc123"), None)
        assert result["action"] == "confirm"
        assert result["confirm_action"] == "apply"
        assert result["confirmation_id"] == "abc123"

    def test_pipeline_command(self):
        result = handler(_event("exec iac-ci pipeline my_pipe"), None)
        assert result["action"] == "pipeline"
        assert result["pipeline_name"] == "my_pipe"

    def test_costs_command(self):
        result = handler(_event("report iac-ci costs all_prod_rds"), None)
        assert result["action"] == "costs"
        assert result["report_name"] == "all_prod_rds"

    def test_non_command_returns_noop(self):
        result = handler(_event("LGTM!"), None)
        assert result["action"] == "noop"
        assert "parse_error" in result

    def test_pull_request_auto_plan(self):
        result = handler(_event(
            comment_body=None,
            event_type="pull_request",
        ), None)
        assert result["action"] == "plan"
        assert result["all_flag"] is True
        assert result.get("auto_plan") is True

    def test_issue_blocks_mutating(self):
        result = handler(_event(
            "apply iac-ci terraform/vpc",
            event_type="issue_comment",
            pr_number=None,
            issue_number=10,
        ), None)
        assert result["action"] == "noop"
        assert "not allowed from issues" in result["parse_error"]

    def test_issue_allows_report(self):
        result = handler(_event(
            "report iac-ci -all",
            event_type="issue_comment",
            pr_number=None,
            issue_number=10,
        ), None)
        assert result["action"] == "report"
        assert result["all_flag"] is True
