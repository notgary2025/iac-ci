# CLAUDE.md — iac-ci (Project Level)

## Project Overview

This repo contains a major rearchitecture of `iac-ci`. The core is **`aws-exec-engine`**: a generic, event-driven AWS execution system for arbitrary commands. It lives under `engine/` and is intentionally decoupled from IaC concerns — it may move to its own repo in the future.

The IaC-specific layer (command resolution, terraform formatting, config parsing) will be built on top of the engine later, as a separate layer in this repo or as a standalone project.

## Status

- **Rewrite in progress.** Design docs are complete. Implementation has not started.
- `.original/` contains the previous working system — archived for reference.
- `engine/` is where all new code will be written.

## Repository Layout

```
iac-ci/
├── CLAUDE.md              # this file (project-level)
├── engine/                # aws-exec-engine (generic execution system)
│   ├── CLAUDE.md          # engine-specific dev guide
│   ├── src/               # all engine source code
│   ├── docs/              # engine architecture & design docs
│   ├── docker/
│   ├── infra/
│   ├── scripts/
│   ├── tests/
│   └── requirements.txt
├── .original/             # archived previous iac-ci (reference only)
└── docs/                  # project-level notes (migration plan, etc.)
```

## Reference: `.original/`

The `.original/` directory contains the previous working iac-ci system. It is **archived for reference only** — do not import from or build on `.original/` directly.

### What to reference it for

**PR Comment CRUD and Search Tag Pattern**
- `.original/src/iac_ci/common/github_pr.py` — `GitHubRepo` class with full GitHub PR comment API: create, update, delete, find by tag, pagination
- Search tag format: `iac-ci:::tag::{md5_hash}` appended to the end of comment body for filtering
- Tag is generated from `md5(b64(repo_name + pr_number))` — see `set_search_tag()` in orders.py
- Find by tag: fetch all comments, filter by substring match in body

**Comment Upsert Flow and Cleanup Lifecycle**
- `.original/src/main_pr.py` — `GitPr` class: `_upsert_comment()`, `_delete_and_add_comment()`, `_exec_successful()`
- `.original/src/iac_ci/common/orders.py` — `PlatformReporter` class: `clean_all_pr_comments()`, `_wrapper_clean_pr_comments()`, `set_search_tag()`
- Upsert pattern: find existing comment by search tag → update in place or delete-and-repost
- Cleanup: multiple tag types (search tag, status tag, error tag, report tag) deleted before posting final summary
- Status comment ID tracked in run metadata for direct deletion

**Markdown Formatting Patterns**
- Emoji status indicators: checkmark, X, warning, colored circles for drift/security
- Collapsible `<details>` sections for verbose output (plan diffs, security scans, cost analysis)
- Summary tables for multi-folder/multi-order jobs
- CI pipeline links appended to comments

**Webhook Payload Parsing**
- `.original/src/main_webhook.py`, `.original/src/app_webhook.py` — webhook event handling and action evaluation

### What NOT to reference it for

- Do not import from `.original/` — it uses a different module structure (`iac_ci.*`)
- Do not copy IaC-specific logic (terraform formatting, tfsec analysis, infracost parsing) into the engine
- Do not replicate the `PlatformReporter` inheritance hierarchy — the engine uses a simpler architecture

## Architecture Overview

The engine uses a two-part event-driven flow. See `engine/docs/ARCHITECTURE.md` for the full design.

**Part 1 (init_job):** `process_webhook` Lambda receives job parameters with pre-resolved commands (`cmds[]`), validates orders, repackages with SOPS-encrypted credentials, uploads to S3, inserts into DynamoDB, posts initial PR comment, and triggers the orchestrator via S3 event.

**Part 2 (execute_orders):** `orchestrator` Lambda is triggered by S3 `ObjectCreated` events on the callbacks prefix. It acquires a per-run_id lock, evaluates dependency graphs, dispatches ready orders in parallel to Lambda or CodeBuild, and finalizes when all orders complete. Workers callback via presigned S3 PUT URLs. A Step Function watchdog per order handles timeout safety.

Key property: the engine receives **concrete shell commands** — it does not know or care what they do. Command resolution (e.g., `tf_plan:::tofu:1.6` → `tofu init && tofu plan`) is the responsibility of the upstream caller or IaC layer.

## What is NOT in Scope (Yet)

The following IaC-specific concerns are deferred to a future layer that will sit on top of the engine:

- **Terraform/Tofu command resolution** — translating directives like `tf_plan:::tofu:1.6` into concrete shell commands
- **`.iac_ci/config.yaml` folder-based workflow** — per-repo configuration files that define which folders to plan/apply
- **IaC-specific PR comment formatting** — terraform plan diffs, tfsec security scan results, infracost cost analysis
- **Per-repo settings table** (`iac-ci-settings`) — DynamoDB table mapping repos to triggers, SSM keys, and build config
- **Action commands** — `check tf`, `apply tf`, `report all tf` and other PR comment-driven triggers
- **Multi-folder parallel execution** — orchestrating multiple IaC folders as parallel sub-runs with a summary table
