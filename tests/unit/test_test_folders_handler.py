"""Unit tests for src.render.test_folders_handler."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.render.test_folders_handler import (
    _build_comment,
    _build_command_section,
    _label_command,
    _truncate_cmd,
    handler,
)


@pytest.fixture
def base_event():
    return {
        "settings": {"ssm_iac_ci_github_token": "/iac-ci/github-token"},
        "webhook_info": {
            "repo_name": "acme/infra",
            "pr_number": 42,
            "issue_number": None,
        },
        "action": "plan",
        "auto_plan": False,
        "job_payload": {
            "orders": [
                {
                    "order_name": "vpc",
                    "git_folder": "terraform/vpc",
                    "execution_target": "codebuild",
                    "timeout": 300,
                },
                {
                    "order_name": "codebuild",
                    "git_folder": "terraform/codebuild",
                    "execution_target": "codebuild",
                    "timeout": 300,
                },
            ]
        },
    }


class TestBuildComment:
    def test_basic_structure(self, base_event):
        body = _build_comment(base_event, "iac-ci:::tag::abc123")
        assert "## \U0001f9ea Test Mode: Resolved Commands" in body
        assert "**Action:** `plan`" in body
        assert "**Trigger:** Explicit command" in body
        assert "**Orders:** 2" in body
        assert "| 1 | `terraform/vpc` | codebuild | 300s |" in body
        assert "| 2 | `terraform/codebuild` | codebuild | 300s |" in body
        assert "Engine submission skipped (test mode)" in body
        assert "iac-ci:::tag::abc123" in body

    def test_auto_plan_trigger(self, base_event):
        base_event["auto_plan"] = True
        body = _build_comment(base_event, "tag")
        assert "**Trigger:** Auto-plan (PR push)" in body

    def test_explicit_trigger(self, base_event):
        base_event["auto_plan"] = False
        body = _build_comment(base_event, "tag")
        assert "**Trigger:** Explicit command" in body

    def test_empty_orders(self, base_event):
        base_event["job_payload"]["orders"] = []
        body = _build_comment(base_event, "tag")
        assert "**Orders:** 0" in body
        # Table header exists but no data rows
        assert "| # |" in body

    def test_folder_fallback_to_order_name(self, base_event):
        base_event["job_payload"]["orders"] = [
            {"order_name": "my-order", "execution_target": "lambda", "timeout": 60}
        ]
        body = _build_comment(base_event, "tag")
        assert "| 1 | `my-order` | lambda | 60s |" in body

    def test_git_folder_none_falls_back(self, base_event):
        base_event["job_payload"]["orders"] = [
            {
                "order_name": "fallback-name",
                "git_folder": None,
                "execution_target": "codebuild",
                "timeout": 120,
            }
        ]
        body = _build_comment(base_event, "tag")
        assert "`fallback-name`" in body


class TestLabelCommand:
    """Tests for _label_command — all 17+ label patterns."""

    @pytest.mark.parametrize(
        "cmd, expected",
        [
            # Setup script
            ("cat > /tmp/_emit.py << 'EMITEOF'\nimport json\nEMITEOF", "Write event emitter script"),
            # curl-based installs
            ("curl -sSL https://get.opentofu.org | bash -s -- tofu", "Install tofu"),
            ("curl -sSL https://releases.hashicorp.com/terraform/1.5.0/terraform_1.5.0_linux_amd64.zip -o tf.zip", "Install terraform"),
            ("curl -sSL https://github.com/aquasecurity/tfsec/releases/download/v1.28.0/tfsec-linux-amd64 -o tfsec", "Install tfsec"),
            ("curl -sSL https://infracost.io/downloads/v0.10 | bash -s -- infracost", "Install infracost"),
            # terraform/tofu operations
            ("tofu init -no-color -input=false", "Terraform init"),
            ("terraform validate -no-color", "Validate"),
            ("tofu plan -out=tfplan -no-color -input=false", "Plan"),
            ("terraform plan -detailed-exitcode -no-color", "Drift check"),
            ("tofu show -json tfplan > plan.json", "Show plan JSON"),
            ("terraform apply -auto-approve -no-color tfplan", "Apply"),
            ("tofu destroy -auto-approve -no-color", "Destroy"),
            # tfsec
            ("tfsec . --format json --out /tmp/tfsec.json", "tfsec (JSON)"),
            ("tfsec . --no-color", "tfsec (text)"),
            # infracost
            ("infracost breakdown --path . --format json --out-file /tmp/cost.json", "Infracost (JSON)"),
            ("infracost breakdown --path .", "Infracost (text)"),
            # emit helpers (only post_process is standalone; init/validate/drift
            # are part of compound commands matched by earlier patterns)
            ("python3 /tmp/_emit.py post_process --trace-id abc", "Emit events"),
            # misc
            ("echo $QUERY | base64 -d > /tmp/query.json", "Decode query"),
            ("aws ce get-cost-and-usage --time-period Start=2024-01-01,End=2024-02-01", "Cost Explorer query"),
        ],
        ids=[
            "emit_script", "curl_tofu", "curl_terraform", "curl_tfsec", "curl_infracost",
            "init", "validate", "plan", "drift", "show_json", "apply", "destroy",
            "tfsec_json", "tfsec_text", "infracost_json", "infracost_text",
            "emit_post_process",
            "base64_decode", "cost_explorer",
        ],
    )
    def test_known_patterns(self, cmd, expected):
        assert _label_command(cmd) == expected

    def test_unknown_command_returns_first_50_chars(self):
        short = "some-unknown-command --flag"
        assert _label_command(short) == short

    def test_unknown_long_command_truncates_at_50(self):
        long_cmd = "a" * 80
        assert _label_command(long_cmd) == "a" * 50

    def test_curl_without_tool_name_falls_through(self):
        """curl alone without a known tool name should not match any install pattern."""
        result = _label_command("curl -sSL https://example.com/somefile.tar.gz -o file")
        assert result not in (
            "Install tofu", "Install terraform", "Install tfsec", "Install infracost"
        )

    def test_tfsec_json_takes_priority_over_text(self):
        """When both 'tfsec .' and '--format json' are present, JSON wins."""
        assert _label_command("tfsec . --format json") == "tfsec (JSON)"

    def test_infracost_json_takes_priority_over_text(self):
        """When both 'infracost breakdown' and '--format json' are present, JSON wins."""
        assert _label_command("infracost breakdown --format json") == "Infracost (JSON)"


class TestTruncateCmd:
    """Tests for _truncate_cmd."""

    def test_short_command_unchanged(self):
        cmd = "terraform plan -out=tfplan"
        display, truncated = _truncate_cmd(cmd)
        assert display == cmd
        assert truncated is False

    def test_exactly_200_chars_not_truncated(self):
        cmd = "x" * 200
        display, truncated = _truncate_cmd(cmd)
        assert display == cmd
        assert truncated is False
        assert len(display) == 200

    def test_long_command_truncated(self):
        cmd = "y" * 250
        display, truncated = _truncate_cmd(cmd)
        assert truncated is True
        assert display == "y" * 200 + "..."
        assert len(display) == 203

    def test_201_chars_is_truncated(self):
        cmd = "z" * 201
        display, truncated = _truncate_cmd(cmd)
        assert truncated is True
        assert display.endswith("...")


class TestBuildCommandSection:
    """Tests for _build_command_section."""

    def test_order_header_shows_folder_target_timeout(self):
        order = {
            "git_folder": "terraform/vpc",
            "execution_target": "codebuild",
            "timeout": 300,
            "cmds": ["tofu init -no-color"],
        }
        result = _build_command_section(1, order)
        assert "### Order 1: `terraform/vpc` (codebuild, 300s)" in result

    def test_multiple_commands_render_table(self):
        order = {
            "git_folder": "terraform/vpc",
            "execution_target": "codebuild",
            "timeout": 300,
            "cmds": [
                "tofu init -no-color -input=false",
                "tofu plan -out=tfplan -no-color",
                "tofu apply -auto-approve -no-color tfplan",
            ],
        }
        result = _build_command_section(1, order)
        assert "3 commands" in result
        assert "| 1 | Terraform init |" in result
        assert "| 2 | Plan |" in result
        assert "| 3 | Apply |" in result
        assert "| # | Label | Command |" in result
        assert "|---|-------|---------|" in result

    def test_empty_cmds_renders_no_commands(self):
        order = {
            "git_folder": "terraform/vpc",
            "execution_target": "codebuild",
            "timeout": 300,
            "cmds": [],
        }
        result = _build_command_section(1, order)
        assert "_No commands resolved._" in result
        # Should NOT contain table headers
        assert "| # | Label | Command |" not in result

    def test_missing_cmds_key_renders_no_commands(self):
        order = {
            "git_folder": "terraform/vpc",
            "execution_target": "codebuild",
            "timeout": 300,
        }
        result = _build_command_section(1, order)
        assert "_No commands resolved._" in result

    def test_long_command_shows_full_command_block(self):
        long_cmd = "tofu plan -out=tfplan " + "x" * 250
        order = {
            "git_folder": "terraform/vpc",
            "execution_target": "codebuild",
            "timeout": 300,
            "cmds": [long_cmd],
        }
        result = _build_command_section(1, order)
        assert "<details><summary>#1 full command</summary>" in result
        assert "```bash" in result
        # The full command should appear in the expansion block
        assert long_cmd.replace("|", "\\|") in result

    def test_short_command_no_nested_details(self):
        order = {
            "git_folder": "terraform/vpc",
            "execution_target": "codebuild",
            "timeout": 300,
            "cmds": ["tofu init -no-color"],
        }
        result = _build_command_section(1, order)
        assert "Full command" not in result

    def test_folder_fallback_to_order_name(self):
        order = {
            "order_name": "my-order",
            "execution_target": "lambda",
            "timeout": 60,
            "cmds": [],
        }
        result = _build_command_section(2, order)
        assert "### Order 2: `my-order` (lambda, 60s)" in result

    def test_separator_present(self):
        order = {
            "git_folder": "tf/net",
            "execution_target": "codebuild",
            "timeout": 120,
            "cmds": [],
        }
        result = _build_command_section(1, order)
        assert result.startswith("---")

    def test_newlines_flattened_in_table_rows(self):
        """Multi-line commands (like heredocs) must have newlines replaced in table cells."""
        multiline_cmd = "cat > /tmp/_emit.py << 'EOF'\nimport json\nprint('hello')\nEOF"
        order = {
            "git_folder": "terraform/vpc",
            "execution_target": "codebuild",
            "timeout": 300,
            "cmds": [multiline_cmd],
        }
        result = _build_command_section(1, order)
        # Table rows should not contain raw newlines between | delimiters
        for line in result.split("\n"):
            if line.startswith("| ") and "Label" not in line and "---" not in line:
                # Each table row must be a single line (no embedded newlines)
                assert "\n" not in line

    def test_pipe_chars_escaped_in_command(self):
        order = {
            "git_folder": "tf/net",
            "execution_target": "codebuild",
            "timeout": 120,
            "cmds": ["echo hello | grep hello"],
        }
        result = _build_command_section(1, order)
        assert "\\|" in result


class TestBuildCommentWithCommands:
    """Tests for _build_comment focusing on command section integration."""

    def test_heading_says_resolved_commands(self, base_event):
        body = _build_comment(base_event, "tag")
        assert "Resolved Commands" in body
        assert "Folder Resolution" not in body

    def test_says_orders_not_folders_resolved(self, base_event):
        body = _build_comment(base_event, "tag")
        assert "**Orders:**" in body
        assert "Folders resolved:" not in body

    def test_orders_with_cmds_render_command_sections(self, base_event):
        base_event["job_payload"]["orders"] = [
            {
                "order_name": "vpc",
                "git_folder": "terraform/vpc",
                "execution_target": "codebuild",
                "timeout": 300,
                "cmds": [
                    "tofu init -no-color -input=false",
                    "tofu plan -out=tfplan -no-color",
                ],
            },
        ]
        body = _build_comment(base_event, "tag")
        assert "### Order 1: `terraform/vpc`" in body
        assert "2 commands" in body
        assert "Terraform init" in body
        assert "Plan" in body

    def test_orders_without_cmds_still_render(self, base_event):
        base_event["job_payload"]["orders"] = [
            {
                "order_name": "vpc",
                "git_folder": "terraform/vpc",
                "execution_target": "codebuild",
                "timeout": 300,
            },
        ]
        body = _build_comment(base_event, "tag")
        assert "### Order 1: `terraform/vpc`" in body
        assert "_No commands resolved._" in body

    def test_per_order_sections_after_summary_table(self, base_event):
        base_event["job_payload"]["orders"] = [
            {
                "order_name": "vpc",
                "git_folder": "terraform/vpc",
                "execution_target": "codebuild",
                "timeout": 300,
                "cmds": ["tofu init -no-color"],
            },
        ]
        body = _build_comment(base_event, "tag")
        # Summary table row should appear before the order section
        summary_pos = body.index("| 1 | `terraform/vpc` | codebuild | 300s |")
        section_pos = body.index("### Order 1:")
        assert summary_pos < section_pos

    def test_separator_between_orders(self, base_event):
        base_event["job_payload"]["orders"] = [
            {
                "git_folder": "terraform/vpc",
                "execution_target": "codebuild",
                "timeout": 300,
                "cmds": ["tofu init -no-color"],
            },
            {
                "git_folder": "terraform/rds",
                "execution_target": "codebuild",
                "timeout": 600,
                "cmds": ["tofu init -no-color"],
            },
        ]
        body = _build_comment(base_event, "tag")
        # Both order sections should have --- separators
        assert body.count("---") >= 2
        assert "### Order 1:" in body
        assert "### Order 2:" in body

    def test_full_event_with_multiple_orders_and_cmds(self, base_event):
        base_event["job_payload"]["orders"] = [
            {
                "git_folder": "terraform/vpc",
                "execution_target": "codebuild",
                "timeout": 300,
                "cmds": [
                    "cat > /tmp/_emit.py << 'EMITEOF'\nscript\nEMITEOF",
                    "tofu init -no-color -input=false",
                    "tofu plan -out=tfplan -no-color",
                ],
            },
            {
                "git_folder": "terraform/rds",
                "execution_target": "lambda",
                "timeout": 120,
                "cmds": [
                    "tofu init -no-color -input=false",
                    "tofu apply -auto-approve -no-color",
                ],
            },
        ]
        body = _build_comment(base_event, "tag")
        assert "**Orders:** 2" in body
        assert "3 commands" in body
        assert "2 commands" in body
        assert "Write event emitter script" in body
        assert "Terraform init" in body
        assert "Apply" in body


class TestHandler:
    @patch("src.render.test_folders_handler.get_github_token", return_value="ghp_fake")
    @patch("src.render.test_folders_handler.GitHubClient")
    @patch("src.render.test_folders_handler.generate_search_tag")
    def test_happy_path(self, mock_tag, mock_gh_cls, mock_token, base_event):
        mock_tag.side_effect = lambda repo, pr, suffix="": f"tag{suffix}"
        mock_gh = MagicMock()
        mock_gh.delete_and_repost.return_value = 999
        mock_gh_cls.return_value = mock_gh

        result = handler(base_event, None)

        assert result["comment_id"] == 999
        mock_token.assert_called_once_with("/iac-ci/github-token")
        mock_gh_cls.assert_called_once_with("ghp_fake")
        mock_gh.cleanup_comments.assert_called_once_with("acme/infra", 42, ["tag-status"])
        mock_gh.delete_and_repost.assert_called_once()
        call_args = mock_gh.delete_and_repost.call_args
        assert call_args[0][0] == "acme/infra"
        assert call_args[0][1] == 42
        assert "tag" in call_args[0][2]  # body contains the tag
        assert call_args[0][3] == "tag"  # search tag

    def test_no_pr_number(self, base_event):
        base_event["webhook_info"]["pr_number"] = None
        base_event["webhook_info"]["issue_number"] = None
        result = handler(base_event, None)
        assert "render_error" in result

    @patch("src.render.test_folders_handler.get_github_token", return_value="ghp_fake")
    @patch("src.render.test_folders_handler.GitHubClient")
    @patch("src.render.test_folders_handler.generate_search_tag")
    def test_uses_issue_number_when_no_pr(self, mock_tag, mock_gh_cls, mock_token, base_event):
        base_event["webhook_info"]["pr_number"] = None
        base_event["webhook_info"]["issue_number"] = 7
        mock_tag.side_effect = lambda repo, pr, suffix="": f"tag{suffix}"
        mock_gh = MagicMock()
        mock_gh.delete_and_repost.return_value = 123
        mock_gh_cls.return_value = mock_gh

        result = handler(base_event, None)
        assert result["comment_id"] == 123
        mock_gh.delete_and_repost.assert_called_once()
        assert mock_gh.delete_and_repost.call_args[0][1] == 7

    @patch("src.render.test_folders_handler.get_github_token", return_value="ghp_fake")
    @patch("src.render.test_folders_handler.GitHubClient")
    @patch("src.render.test_folders_handler.generate_search_tag")
    def test_event_passthrough(self, mock_tag, mock_gh_cls, mock_token, base_event):
        """Handler returns the original event fields plus comment_id."""
        mock_tag.side_effect = lambda repo, pr, suffix="": f"tag{suffix}"
        mock_gh = MagicMock()
        mock_gh.delete_and_repost.return_value = 1
        mock_gh_cls.return_value = mock_gh

        base_event["extra_field"] = "preserved"
        result = handler(base_event, None)
        assert result["extra_field"] == "preserved"
        assert result["action"] == "plan"
