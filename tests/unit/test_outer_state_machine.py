"""Phase 2 orchestration safety and rendered-definition coverage."""
from pathlib import Path

import pytest

from src.domain.cmd_builder.cmd_resolver import resolve_commands
from src.core.models import FolderConfig
from src.core.errors import ActionDisabledError


SOURCE = Path("infra/deploy/modules/iac_ci/step_function.tf").read_text()


def test_outer_definition_has_safe_and_visibly_disabled_lanes():
    for verb in ("plan", "drift", "validate", "report"):
        assert f'StringEquals = "{verb}", Next = "ValidateAndResolve"' in SOURCE
    assert 'StringEquals = "apply", Next = "ApplyDisabled"' in SOURCE
    assert 'StringEquals = "destroy", Next = "DestroyDisabled"' in SOURCE
    assert "MaxConcurrency = 5" in SOURCE
    assert "states:startExecution.sync:2" in SOURCE
    assert "NormalizeFolderOutcome" in SOURCE and 'ErrorEquals = ["States.ALL"]' in SOURCE
    assert '"output.$" = "$.Output"' in SOURCE
    assert "States.StringToJson($.Output)" not in SOURCE
    assert '"execution_id.$" = "$.execution_id"' in SOURCE


def test_validate_and_resolve_config_errors_are_normalized_for_pr_feedback():
    assert 'ValidateAndResolve = { Type = "Task", Resource = local.lambda_arns["validate-and-resolve"], Catch = [{ ErrorEquals = ["ConfigResolutionError"], ResultPath = "$.error", Next = "NormalizeConfigError" }], Next = "RunFolders" }' in SOURCE
    assert 'NormalizeConfigError' in SOURCE
    assert '"outcomes" = [{ "folder" = "config", "status" = "infrastructure_error", "error.$" = "$.error.Cause" }]' in SOURCE
    assert 'Next       = "RenderPR"' in SOURCE


@pytest.mark.parametrize("action", ["apply", "destroy"])
def test_tampered_actions_never_resolve_to_a_command(action):
    with pytest.raises(ActionDisabledError, match="disabled"):
        resolve_commands(action, FolderConfig(account_alias="target"))
