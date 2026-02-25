"""Tests for PR comment formatters."""

import pytest

from src.common.serialization import b64_encode
from src.render.formatters.tf_plan import TfPlanFormatter
from src.render.formatters.tf_fmt import TfFmtFormatter
from src.render.formatters.tf_validate import TfValidateFormatter
from src.render.formatters.tfsec import TfsecFormatter
from src.render.formatters.infracost import InfracostFormatter
from src.render.formatters.drift import DriftFormatter
from src.render.formatters.cost_report import CostReportFormatter
from src.render.formatters.summary import SummaryFormatter


class TestTfPlanFormatter:
    def test_changes(self):
        event = {
            "status": "changes",
            "data": {
                "add": 3, "change": 1, "destroy": 0,
                "plan_text_b64": b64_encode("+ resource aws_vpc"),
            },
        }
        result = TfPlanFormatter().format(event)
        assert "### 3\ufe0f\u20e3 Plan" in result
        assert "3 to add" in result
        assert "1 to change" in result
        assert "0 to destroy" in result
        assert "<details>" in result
        assert "```diff" in result

    def test_no_changes(self):
        event = {"status": "no_changes", "data": {}}
        result = TfPlanFormatter().format(event)
        assert "no changes" in result
        assert "### 3\ufe0f\u20e3 Plan" in result

    def test_error(self):
        event = {"status": "error", "data": {}}
        result = TfPlanFormatter().format(event)
        assert "`error`" in result
        assert "### 3\ufe0f\u20e3 Plan" in result


class TestTfFmtFormatter:
    def test_pass(self):
        event = {"status": "pass", "data": {}}
        result = TfFmtFormatter().format(event)
        assert "### 1\ufe0f\u20e3 Format Check" in result
        assert "`pass`" in result

    def test_fail(self):
        event = {"status": "fail", "data": {"files": ["main.tf", "vars.tf"]}}
        result = TfFmtFormatter().format(event)
        assert "### 1\ufe0f\u20e3 Format Check" in result
        assert "2 file(s)" in result
        assert "`main.tf`" in result


class TestTfValidateFormatter:
    def test_pass(self):
        event = {"status": "pass", "data": {}}
        result = TfValidateFormatter().format(event)
        assert "### 2\ufe0f\u20e3 Validate" in result
        assert "Configuration is valid" in result

    def test_fail(self):
        event = {"status": "fail", "data": {"errors": ["missing var", "bad ref"]}}
        result = TfValidateFormatter().format(event)
        assert "### 2\ufe0f\u20e3 Validate" in result
        assert "2 validation error(s)" in result


class TestTfsecFormatter:
    def test_pass(self):
        event = {"status": "pass", "data": {}}
        result = TfsecFormatter().format(event)
        assert "### 4\ufe0f\u20e3 Security Scan" in result
        assert "No issues" in result

    def test_findings(self):
        event = {
            "status": "fail",
            "data": {
                "severity_counts": {"HIGH": 2, "MEDIUM": 1},
                "findings": [
                    {"severity": "HIGH", "rule_id": "AWS001", "description": "open SG", "location": "main.tf:10"},
                    {"severity": "HIGH", "rule_id": "AWS002", "description": "public S3", "location": "s3.tf:5"},
                    {"severity": "MEDIUM", "rule_id": "AWS003", "description": "no encryption", "location": "rds.tf:8"},
                ],
            },
        }
        result = TfsecFormatter().format(event)
        assert "### 4\ufe0f\u20e3 Security Scan" in result
        assert "2 HIGH" in result
        assert "1 MEDIUM" in result
        assert "AWS001" in result
        assert "<details>" in result


class TestInfracostFormatter:
    def test_success(self):
        event = {
            "status": "success",
            "data": {"monthly_cost": "142.50"},
        }
        result = InfracostFormatter().format(event)
        assert "### 5\ufe0f\u20e3 Cost Analysis" in result
        assert "$142.50/mo" in result

    def test_success_with_diff(self):
        event = {
            "status": "success",
            "data": {
                "monthly_cost": "142.50",
                "diff_b64": b64_encode("Monthly cost: $142.50"),
            },
        }
        result = InfracostFormatter().format(event)
        assert "### 5\ufe0f\u20e3 Cost Analysis" in result
        assert "<details>" in result
        assert "$142.50/mo" in result

    def test_error(self):
        event = {"status": "error", "data": {}}
        result = InfracostFormatter().format(event)
        assert "### 5\ufe0f\u20e3 Cost Analysis" in result
        assert "Error" in result


class TestDriftFormatter:
    def test_no_drift(self):
        event = {"status": "no_drift", "data": {}}
        result = DriftFormatter().format(event)
        assert "No drift" in result

    def test_drift(self):
        event = {
            "status": "drift",
            "data": {"plan_text_b64": b64_encode("~ resource changed")},
        }
        result = DriftFormatter().format(event)
        assert "Drift detected" in result
        assert "<details>" in result


class TestCostReportFormatter:
    def test_success(self):
        event = {
            "status": "success",
            "data": {
                "total": "1234.56",
                "period": "2024-01-01 to 2024-01-15",
                "delta_day": "+$12.00 (+1.0%)",
                "delta_week": "+$50.00 (+4.2%)",
                "by_service": {"EC2": "800.00", "RDS": "300.00", "S3": "134.56"},
            },
        }
        result = CostReportFormatter().format(event)
        assert "$1234.56" in result
        assert "EC2" in result
        assert "RDS" in result


class TestSummaryFormatter:
    def test_multi_folder(self):
        event = {
            "action": "plan",
            "orders": [
                {"order_name": "plan-vpc", "status": "changes", "add": 3, "change": 1, "destroy": 0},
                {"order_name": "plan-rds", "status": "no_changes", "add": 0, "change": 0, "destroy": 0},
            ],
        }
        result = SummaryFormatter().format(event)
        assert "Plan Summary" in result
        assert "plan-vpc" in result
        assert "plan-rds" in result
        assert "**3**" in result  # total add

    def test_empty(self):
        result = SummaryFormatter().format({"orders": []})
        assert "No orders" in result
