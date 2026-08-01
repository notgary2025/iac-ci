# Install iac-ci

`just` recipes are the canonical operator interface. Raw Terraform commands are
provided only as a recovery fallback.

1. Deploy the state bootstrap and foundation with `just foundation`. Foundation
   provides the KMS key and tmp, package, and done buckets.
2. Deploy the execution engine with `just engine`, supplying the foundation outputs
   to its documented tfvars. The engine repository and its justfile are owned
   separately.
3. Build and deploy iac-ci with `just deploy`; it consumes foundation outputs and
   engine init Lambda outputs as tfvars. For fallback use `tofu -chdir=infra/deploy
   init` followed by `tofu -chdir=infra/deploy apply` with the same variables.
4. In each target account deploy `infra/modules/target-connect` with the hub role
   ARN, a unique external ID, and read-only plan policy. See ACCOUNTS.md.
5. Store GitHub credentials and the webhook secret in SSM. Run `just register-repo`,
   `just register-account`, and `just create-webhook`; never pass secret values on
   the command line.
6. Open a same-repository PR and comment `tf plan <folder>` to make the first safe
   run. Apply and destroy are intentionally unavailable.

Post-run human gates: perform a clean real-AWS install, a two-account smoke test,
re-apply engine tfvars after foundation values are known, and validate the engine
repository justfile. Those external gates cannot be completed by this repository.
