# Plan: post-run findings fixes (from phase-3 audit non-blocking notes)

Status: APPROVED by owner 2026-08-01 — all five findings dispositioned (F1–F5 below).
Execution mode: to be chosen (worker pipeline phase vs direct implementation).
Origin: work-log/2026-08-01/run-phase-2-3/ phase-3 stage-2 audit try-2 non-blocking notes.

## Accepted fixes

### F1 (from audit note N1) — renderer must use the completed execution's own ID

Problem: after a credential-expiry retry, artifacts land under `<run>.<digest>.1/` but the
renderer lists `<run>.<digest>.0/` because `render/handler.py:24` prefers the outer state
machine's stale `raw["execution_id"]` (propagated by `iac_ci/step_function.tf:37`
ResultSelector from the pre-retry map item) over the inner machine's own reported
`output["exec_id"]`. Empty S3 listing is not an error → silently empty PR comment sections
on exactly the path built to rescue a run.

Fix:
- `src/services/render/handler.py:24`: prefer the inner execution's self-reported exec id
  over the outer machine's remembered copy (fall back to raw only when output has none).
- Add a seam test threading a retry (attempt=1) through outcome → render, asserting the
  renderer lists the attempt-1 prefix and the comment body is non-empty.

Decision context (owner discussion 2026-08-01): considered replacing immutable
`run.digest.attempt` keys with a single clobbered per-PR+folder location; rejected —
check-then-write races, zombie late-writer overwrites, torn multi-file state. Immutable
per-execution prefixes ARE the reliability mechanism; audit trail is a side benefit.
PR number is already namespaced into run_id (`trigger_id-pr_number`). Optional future
nicety (not in this fix): stable per-PR `index.json` written last, recording latest exec
id per folder for human/AI browsing only.

### F2 (from audit note N2) — one central knob for the target executor role name

Problem: three sites disagree on the target role name, so NO documented install path can
mint credentials: target-connect creates `${role_prefix}-executor-remote`
(target-connect/main.tf:4); register_account.sh defaults role_name to `iac-ci-target`
(line 4, a role nothing creates); run_folder/iam.tf:6 permits AssumeRole only on
`arn:aws:iam::*:role/iac-ci-target*` (rejects the real role even when registered
correctly). Pre-existing; only manifests against real AWS, so no local test sees it.

Fix (owner-approved shape, 2026-08-01):
- Single source of truth: one Terraform variable (`project_name`/`role_prefix`, checked-in
  default `iac-ci`); every root derives the full name via a local
  `"${var.role_prefix}-executor-remote"`; fix the run_folder/iam.tf hardcode to use it.
- Export the derived role name as a deploy-stack Terraform output.
- Central env override, not a second truth: justfile exports
  `TF_VAR_...` from `IAC_CI_PROJECT` (env_var_or_default, default `iac-ci`);
  register_account.sh default becomes `${IAC_CI_ROLE_NAME:-iac-ci-executor-remote}`.
  (No env() in Terraform locals — TF_VAR_ mapping through a declared variable is the
  mechanism; declared default keeps installs working with nothing set.)
- OWNER CONVENTION: every site that must repeat this name/prefix (2+ places) carries the
  marker comment, greppable across tf/sh/yaml/docs:
  `# ref 4353245 - iac-ci remote executor consistency naming`
- Note in docs/ACCOUNTS.md; smoke test remains the real-AWS proof.

### F3 (from audit note N3) — surface the target_account_ids knob in the install path

Problem: the 9652353 security fix replaced the hub's wildcard-account AssumeRole with an
explicit `target_account_ids` allow-list (validated 12-digit ids). No install path passes
it, so a default install applies clean but is fail-closed dead: first cross-account run
gets AccessDenied at credential minting with nothing naming the empty allow-list.

OWNER DIRECTION (2026-08-01): GitHub Actions is NO LONGER the install path — the justfile
is canonical. Fix accordingly:
- justfile `install`/`deploy` accept/thread `target_account_ids` (from the SSM-backed
  install variables — see separate self-contained-install plan) into
  `-var target_account_ids=...`.
- install.yml: mark deprecated as an apply path (or delete per owner choice at
  implementation time); it must not silently deploy an empty allow-list — if retained,
  make target_account_ids a required input.
- docs/ACCOUNTS.md + docs/INSTALL.md: adding an account is TWO steps — register row +
  re-apply hub stack with the updated allow-list.
- register_account.sh prints the re-apply reminder after a successful write.
- Two-step model accepted by owner; no --allow-empty escape hatch needed.

### F4 (from audit note N4) — executor-local must mirror executor-remote's state/lock policy

Problem: `hub-setup/local_executor.tf` (same-account execution role) has ReadOnlyAccess +
mutation-deny but NO allow for state-object writes or lock-table item ops. Terraform
acquires the DynamoDB state lock (PutItem) before any operation, even plan, so every run
targeting the main account fails at lock acquisition with AccessDenied. executor-remote
(`target-connect/main.tf:28-48`) has the correct shape.

Fix (owner-approved 2026-08-01):
- Mirror target-connect's three allow statements into local_executor.tf: state bucket
  object Get/Put/Delete, bucket ListBucket, lock-table Get/Put/Delete/Update/DescribeTable
  — scoped to the MAIN account's EXISTING state bucket + EXISTING lock table (no new
  tables/buckets created; permissions only).
- Keep the Deny statement identical in shape to remote's
  (DenyInfrastructureMutationOutsideStateAndLock with the NotResource carve-out).
- hub-setup grows `state_bucket_arn` + `lock_table_arn` variables threaded from the
  deploy root (same pattern target-connect uses).
- Real-AWS proof deferred to the smoke test, same as F2/F3.

### F5 (from audit note N5) — exact argument forwarding in justfile recipes

Problem: `register-repo`/`register-account`/`create-webhook` interpolate `{{ARGS}}`
unquoted into the shell line — quoting is lost, spaced values word-split (wrong
external-id/secret registered), and shell metacharacters in values get interpreted.

Fix (owner-approved 2026-08-01, "small — just include it"):
- Add `set positional-arguments` to the justfile.
- Each of the three recipes forwards with `"$@"` and gates help on `[ $# -gt 0 ]`:
  `@if [ $# -gt 0 ]; then ./scripts/register_account.sh "$@"; else ./scripts/register_account.sh --help; fi`
- Verify `just --list` still works and `just register-account --external-id "a b"`
  delivers a single argument (spot check in the phase's seam checks).

## All findings dispositioned

F1–F5 accepted into this plan. Separate owner-directed plan:
plan-self-contained-install.md (SSM SecureString config + state bucket bootstrap +
per-root source snapshots). Harness issues documented at /tmp/harness-issue.md
(H1 herdr wait-probe decode crash; H2 consult staging failures; H3 stale cockpit_pane
after leader restart).
