# Plan: self-contained install — SSM-backed config, justfile automation, in-account source snapshot

Status: OWNER-DIRECTED 2026-08-01, open questions pending before implementation ("make it very clear that we need to do this").
Separate from the findings-fix plan; the justfile is the canonical install surface
(GitHub Actions is no longer the apply path).

Goal: an installed kit is fully self-contained in the user's main AWS account — its
configuration lives in SSM Parameter Store, and the exact Terraform source used for the
install is snapshotted next to its own state in the user's state bucket. The repo checkout
is the tool that performs the install, never a runtime dependency of the installed system;
kit updates in the repo cannot deviate an existing install, and the account always holds a
recoverable copy of the code that built it.

## Shape

1. **Install variables in SSM Parameter Store (SecureString).**
   - One namespace, e.g. `/iac-ci/install/<project>/...`: project/role prefix,
     target_account_ids, region, engine wiring values, bucket names, external ids —
     everything currently spread across tfvars/env/workflow inputs.
   - justfile recipes read SSM first (env override allowed for dev), then thread values
     as TF_VAR_/-var. Secrets never land in files in the repo checkout.
   - register_account.sh / create_webhook.sh read the same namespace for defaults.
   - Naming consistency sites carry the owner's marker comment convention
     (`# ref <id> - <topic>`), same as ref 4353245 for the executor role name.

2. **Bootstrap: unique state bucket first.**
   - Existing `infra/bootstrap` root (currently local-state; creates the state bucket)
     becomes step one of install: create the uniquely named state bucket (+ lock table if
     not present) in the user's main account.
   - All subsequent roots (foundation, deploy, and the step-function stacks) use that
     bucket as their S3 backend destination.
   - Bootstrap's own tiny state: uploaded to the bucket it created after apply (documented
     one-time chicken-and-egg step).

3. **Source snapshot uploaded next to state.**
   - After each successful apply of a root, upload a copy of the Terraform source that was
     applied to the same bucket under a versioned prefix, e.g.
     `s3://<state-bucket>/source/<root>/<git-sha-or-content-hash>/...` plus a small
     manifest (root, git sha, content hash, timestamp, tf/tofu version, variable names
     used — not secret values; values live in SSM).
   - A stable `source/<root>/latest` manifest points at the newest snapshot (pointer for
     humans/tools; state identity still comes from the backend, mirroring the immutable
     artifacts + index.json convention from F1's decision context).
   - Result: the account can always re-plan/re-apply or audit with the exact code that
     built it, independent of the repo's later evolution.

4. **justfile recipes.**
   - `just bootstrap` — create bucket, migrate bootstrap state into it.
   - `just install` — bootstrap → foundation → engine delegation → deploy, each reading
     SSM config, using the S3 backend, and snapshotting source on success.
   - `just snapshot <root>` — upload/refresh the source copy explicitly.
   - `just config set|get <key>` — thin wrappers over the SSM namespace (SecureString).
   - teardown updated to reverse order and (optionally, prompted) leave the bucket +
     snapshots as the surviving record.

## Open questions for plan finalization

- Bucket naming scheme for uniqueness (account-id + project suffix vs random suffix —
  bootstrap already takes state_bucket_name; decide the default derivation).
- Whether engine-repo source (separate repository) is also snapshotted, or only its
  version/ref recorded in the manifest.
- Encryption: bucket SSE-KMS with the foundation key vs SSE-S3 for the source copies.
- Retention: do snapshots ever expire, or keep-forever (they are small)?

## Interactions

- F2 (executor role naming): the central name/prefix becomes an SSM parameter in the same
  namespace; justfile exports TF_VAR_ from it.
- F3 (target_account_ids): stored in SSM; re-apply after registering a new account reads
  the updated list from SSM.
- INSTALL.md rewrite follows once this plan is approved and implemented.
