"""Golden tests for the artifact-driven Phase-2 PR formatter contract."""
from pathlib import Path

import pytest

from src.domain.formatters.artifacts import folder_comment, infracost, initialize, plan, summary, tfsec, validate


FIXTURES = Path("tests/fixtures/artifacts")


@pytest.mark.parametrize(("formatter", "artifact", "golden"), [
    (initialize, "init.txt", "init.md"),
    (validate, "validate.txt", "validate.md"),
    (plan, "plan.txt", "plan.md"),
    (tfsec, "tfsec.json", "tfsec.md"),
    (infracost, "infracost.json", "infracost.md"),
])
def test_recorded_artifact_section_matches_golden(formatter, artifact, golden):
    assert formatter((FIXTURES / artifact).read_text()) == (FIXTURES / golden).read_text().rstrip("\n")


def test_summary_table_uses_real_artifact_producer_shapes():
    rendered = summary([
        {"folder": "good", "succeeded": True},
        {"folder": "drift", "succeeded": True},
        {"folder": "failed", "status": "failed"},
        {"folder": "broken", "status": "infrastructure_error"},
    ], {"drift": {"plan.txt": "Plan: 0 to add, 1 to change, 0 to destroy", "tfsec.json": '{"results":[{"severity":"MEDIUM"}]}', "infracost.json": '{"totalMonthlyCost":"12.50"}'}})
    assert "| Folder | Drift Check | Security | Cost |" in rendered
    assert "| drift | drift detected | medium | $12.50/mo |" in rendered
    assert "| broken | failed | not run | n/a |" in rendered


def test_folder_comment_uses_artifact_sections_not_legacy_event_data():
    artifacts = {name: (FIXTURES / name).read_text() for name in ("init.txt", "validate.txt", "plan.txt", "tfsec.json", "infracost.json")}
    rendered = folder_comment("infra/good", {"status": "succeeded"}, artifacts)
    for heading in ("Initialize", "Validate", "Plan", "Security Scan", "Cost Analysis"):
        assert heading in rendered
