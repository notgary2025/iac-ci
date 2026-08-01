# Design

`iac-ci` is a safe-path GitHub PR automation service. Authentication requires a
collaborator with write or admin permission, a pinned PR head SHA, and a non-fork
pull request. The command surface is `tf plan|drift|validate|report <folder|all>`;
apply and destroy are rejected both by the resolver and the inner state machine.

The outer state machine routes the safe verbs, resolves folders, applies locks,
starts a bounded-concurrency Map, and renders comments. The inner run-folder state
machine performs PrepareAndSubmit, PollDone, and Collect, with one credential-expiry
retry using a fresh immutable execution id.

Engine submissions use the seven-field SimplePayload contract: `trigger_id`,
`s3_package_uri`, `sops_type`, `sops_path`, `commands_b64`, `done_endpoint`, and
`execution_target`. The package contains only SOPS-encrypted `secrets.enc.json`;
responses are bounded summaries and S3 artifact pointers.

Settings store `repo` and `account` row types under `pk`/`sk`; locks use their own
TTL-backed table. See INSTALL.md and OPERATIONS.md for the canonical `just` recipes.
