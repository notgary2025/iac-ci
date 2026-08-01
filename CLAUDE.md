# iac-ci

iac-ci accepts GitHub PR comments only from collaborators with write/admin access,
pins the PR head SHA, and refuses forks. Its only executable verbs are `plan`,
`drift`, `validate`, and `report`; apply and destroy are permanently disabled.

The outer state machine validates and resolves a safe command, locks folders, and
renders PR results. The inner run-folder state machine mints short-lived target
credentials, packages an encrypted payload, invokes the engine, polls its terminal
result, and returns bounded summaries plus S3 pointers.

The unmodified execution engine receives exactly seven fields: `trigger_id`,
`s3_package_uri`, `sops_type`, `sops_path`, `commands_b64`, `done_endpoint`, and
`execution_target`. Credentials exist only in encrypted `secrets.enc.json`.

Use `just --list` for operator recipes. Foundation is deployed before the engine,
which is deployed before iac-ci. Real-AWS installation and two-account smoke tests
remain human-gated; see docs/INSTALL.md.
