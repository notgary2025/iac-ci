from src.domain.formatters.artifacts import folder_comment, summary


def test_render_mixed_outcomes_includes_folder_reports_and_summary_columns():
    good = folder_comment("infra/good", {"status": "succeeded"}, {"plan.txt": "Plan: 1 to add, 0 to change, 0 to destroy"})
    failed = folder_comment("infra/bad", {"status": "infrastructure_error", "error": "engine failed"}, {})
    table = summary([{"folder": "infra/good", "status": "succeeded"}, {"folder": "infra/bad", "status": "infrastructure_error"}])
    assert "Initialize" in good and "Infrastructure error" in failed
    assert "| Folder | Drift Check | Security | Cost |" in table


def test_rejected_artifact_is_rendered_as_bounded_text():
    comment = folder_comment("infra/x", {"status": "succeeded"}, {"plan.txt": "[artifact rejected: exceeds size limit]"})
    assert "artifact rejected" in comment
