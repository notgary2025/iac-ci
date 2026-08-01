from pathlib import Path


def test_only_outer_role_policy_grants_inner_machine_start_execution():
    policy = Path("infra/deploy/modules/iac_ci/iam.tf").read_text()
    assert '"states:StartExecution", "states:DescribeExecution", "states:StopExecution"' in policy
    assert "Resource = var.run_folder_state_machine_arn" in policy
    assert "run_folder_state_machine_arn" not in Path("infra/deploy/modules/run_folder/iam.tf").read_text()
