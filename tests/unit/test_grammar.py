"""Tests for command grammar parser."""

import pytest

from src.command.grammar import ParseError, parse_command


class TestPlan:
    def test_single_folder(self):
        cmd = parse_command("plan iac-ci terraform/vpc")
        assert cmd.action == "plan"
        assert cmd.folders == ["terraform/vpc"]

    def test_multiple_folders_comma(self):
        cmd = parse_command("plan iac-ci terraform/vpc, terraform/rds")
        assert cmd.action == "plan"
        assert cmd.folders == ["terraform/vpc", "terraform/rds"]

    def test_multiple_folders_no_space(self):
        cmd = parse_command("plan iac-ci terraform/vpc,terraform/rds")
        assert cmd.action == "plan"
        assert cmd.folders == ["terraform/vpc", "terraform/rds"]

    def test_no_folders(self):
        with pytest.raises(ParseError, match="requires at least one folder"):
            parse_command("plan iac-ci")

    def test_plan_no_all(self):
        # plan doesn't raise on -all at parse level — that's for apply/destroy only
        # plan with -all will just treat it as a folder name, validator handles it
        cmd = parse_command("plan iac-ci -all")
        # -all is parsed as a folder
        assert "-all" in cmd.folders


class TestApply:
    def test_single_folder(self):
        cmd = parse_command("apply iac-ci terraform/vpc")
        assert cmd.action == "apply"
        assert cmd.folders == ["terraform/vpc"]

    def test_rejects_all(self):
        with pytest.raises(ParseError, match="does not support -all"):
            parse_command("apply iac-ci -all")


class TestDestroy:
    def test_single_folder(self):
        cmd = parse_command("destroy iac-ci terraform/vpc")
        assert cmd.action == "destroy"
        assert cmd.folders == ["terraform/vpc"]

    def test_rejects_all(self):
        with pytest.raises(ParseError, match="does not support -all"):
            parse_command("destroy iac-ci -all")


class TestReport:
    def test_all(self):
        cmd = parse_command("report iac-ci -all")
        assert cmd.action == "report"
        assert cmd.all_flag is True

    def test_folders(self):
        cmd = parse_command("report iac-ci terraform/vpc, terraform/rds")
        assert cmd.action == "report"
        assert cmd.folders == ["terraform/vpc", "terraform/rds"]

    def test_costs(self):
        cmd = parse_command("report iac-ci costs all_prod_rds")
        assert cmd.action == "costs"
        assert cmd.report_name == "all_prod_rds"

    def test_costs_missing_name(self):
        with pytest.raises(ParseError, match="report costs requires a report name"):
            parse_command("report iac-ci costs")


class TestDrift:
    def test_all(self):
        cmd = parse_command("eval iac-ci drift -all")
        assert cmd.action == "drift"
        assert cmd.all_flag is True

    def test_folders(self):
        cmd = parse_command("eval iac-ci drift terraform/vpc")
        assert cmd.action == "drift"
        assert cmd.folders == ["terraform/vpc"]

    def test_missing_subcommand(self):
        with pytest.raises(ParseError, match="requires a subcommand"):
            parse_command("eval iac-ci")

    def test_unknown_subcommand(self):
        with pytest.raises(ParseError, match="Unknown eval subcommand"):
            parse_command("eval iac-ci security terraform/vpc")


class TestPipeline:
    def test_valid(self):
        cmd = parse_command("exec iac-ci pipeline update_irsa_argocd")
        assert cmd.action == "pipeline"
        assert cmd.pipeline_name == "update_irsa_argocd"

    def test_missing_name(self):
        with pytest.raises(ParseError, match="requires a pipeline name"):
            parse_command("exec iac-ci pipeline")

    def test_unknown_subcommand(self):
        with pytest.raises(ParseError, match="Unknown exec subcommand"):
            parse_command("exec iac-ci batch something")


class TestConfirm:
    def test_apply(self):
        cmd = parse_command("confirm apply abc123")
        assert cmd.action == "confirm"
        assert cmd.confirm_action == "apply"
        assert cmd.confirmation_id == "abc123"

    def test_destroy(self):
        cmd = parse_command("confirm destroy xyz789")
        assert cmd.action == "confirm"
        assert cmd.confirm_action == "destroy"
        assert cmd.confirmation_id == "xyz789"

    def test_invalid_action(self):
        with pytest.raises(ParseError, match="Can only confirm apply or destroy"):
            parse_command("confirm plan abc123")

    def test_missing_id(self):
        with pytest.raises(ParseError, match="requires exactly 2 arguments"):
            parse_command("confirm apply")


class TestEdgeCases:
    def test_case_insensitive_action(self):
        cmd = parse_command("Plan iac-ci terraform/vpc")
        assert cmd.action == "plan"

    def test_case_insensitive_namespace(self):
        # iac-ci namespace is case-insensitive (we use .lower())
        cmd = parse_command("plan IAC-CI terraform/vpc")
        assert cmd.action == "plan"
        assert cmd.folders == ["terraform/vpc"]

    def test_too_few_tokens(self):
        with pytest.raises(ParseError, match="Too few tokens"):
            parse_command("plan")

    def test_unknown_action(self):
        with pytest.raises(ParseError, match="Unknown action"):
            parse_command("rollback iac-ci terraform/vpc")

    def test_whitespace_handling(self):
        cmd = parse_command("  plan  iac-ci  terraform/vpc  ")
        assert cmd.action == "plan"
        assert cmd.folders == ["terraform/vpc"]
