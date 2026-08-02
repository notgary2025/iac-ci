# Install iac-ci

`just` recipes are the canonical operator interface. Raw Terraform commands are
provided only as a recovery fallback.

1. Deploy the state bootstrap and foundation with `just foundation`. Foundation
   provides the KMS key and tmp, package, and done buckets.
2. Deploy the execution engine with `just engine`, supplying the foundation outputs
   to its documented tfvars. The engine repository and its justfile are owned
   separately.
3. Build and deploy iac-ci with `just deploy '["123456789012"]' STATE_BUCKET_ARN
   LOCK_TABLE_ARN` (or set `IAC_CI_TARGET_ACCOUNT_IDS`, `IAC_CI_STATE_BUCKET_ARN`,
   and `IAC_CI_LOCK_TABLE_ARN`). It consumes foundation outputs, engine init Lambda
   outputs, and the existing Terraform state bucket/lock-table ARNs as tfvars. For
   fallback use `tofu -chdir=infra/deploy init` followed by
   `tofu -chdir=infra/deploy apply` with the same variables, including
   `target_account_ids`, `state_bucket_arn`, and `lock_table_arn`.
4. In each target account deploy `infra/modules/target-connect` with the hub role
   ARN, a unique external ID, and read-only plan policy. See ACCOUNTS.md.
5. Store GitHub credentials and the webhook secret in SSM. Run `just register-repo`,
   `just register-account`, and `just create-webhook`; never pass secret values on
   the command line. Adding an account is always two steps: register the row, then
   add that 12-digit ID to `target_account_ids` and re-run `just deploy` so the hub
   policy can assume it.
6. Open a same-repository PR and comment `tf plan <folder>` to make the first safe
   run. Apply and destroy are intentionally unavailable.

Post-run human gates: perform a clean real-AWS install, a two-account smoke test,
re-apply engine tfvars after foundation values are known, and validate the engine
repository justfile. Those external gates cannot be completed by this repository.
