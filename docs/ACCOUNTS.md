# Target accounts

Deploy `infra/modules/target-connect` in each target account with the exact hub role
principal and a unique required external ID.

<!-- # ref 4353245 - iac-ci remote executor consistency naming -->
The remote executor role name is derived from one prefix as
`${role_prefix}-executor-remote`; the checked-in default is `iac-ci-executor-remote`.
Keep `IAC_CI_PROJECT` (Terraform) and `IAC_CI_ROLE_NAME` (registration override) in
sync when installing under a non-default prefix.

Register the account alias using `just register-account`; its account id, role name,
optional external id, and optional TTL are stored in the settings table. The target
and same-account executor policies permit state/lock access only against the existing
Terraform state bucket and lock table, plus read-only planning while explicitly denying
mutations. Adding an account has two required steps: register the row, then add the
account ID to the deploy stack's `target_account_ids` Terraform HCL list (for example
`["123456789012"]`) and re-run `just deploy`. The hub's AssumeRole policy is
intentionally restricted to that explicit allow-list. Raw Terraform is fallback.
