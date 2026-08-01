"""Coverage for the in-place superseded v2 payload builder."""

import pytest

from src.core.errors import ActionDisabledError
from src.core.models import FolderConfig, GlobalConfig, GlobalSettings
from src.domain.cmd_builder.job_builder import build_job_payload, build_pipeline_payload


def test_build_job_payload_chains_folders_and_preserves_configured_target() -> None:
    payload = build_job_payload(
        action="plan",
        folders=["terraform/vpc", "terraform/rds"],
        folder_configs={
            "terraform/vpc": FolderConfig(account_alias="main"),
            "terraform/rds": FolderConfig(account_alias="main", execution_target="codebuild"),
        },
        global_config=GlobalConfig(settings=GlobalSettings(job_timeout=1800)),
        repo_name="org/repo",
        pr_number=42,
    )
    assert payload.orders[0].dependencies is None
    assert payload.orders[1].dependencies == ["plan-terraform-vpc"]
    assert payload.orders[1].execution_target == "codebuild"
    assert payload.to_dict()["orders"][0]["git_folder"] == "terraform/vpc"


def test_in_place_builder_refuses_disabled_action() -> None:
    with pytest.raises(ActionDisabledError):
        build_job_payload(
            "apply", ["terraform/vpc"],
            {"terraform/vpc": FolderConfig(account_alias="main")},
            GlobalConfig(), "org/repo", pr_number=1,
        )


def test_pipeline_builder_is_explicitly_disabled() -> None:
    with pytest.raises(NotImplementedError):
        build_pipeline_payload()
