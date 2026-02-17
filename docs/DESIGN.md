# iac-ci Design Document

## Overview

iac-ci is a GitHub webhook-driven system that prepares and submits infrastructure-as-code jobs to the aws-exec-engine. It handles:

- **Webhook reception** and PR comment command parsing
- **Action validation** (folder permissions, safety gates)
- **Command resolution** (translating intent into concrete shell commands)
- **Code packaging** (git clone, zip, S3 upload)
- **Job submission** (building and POSTing engine payloads)
- **Confirmation flow** (double-positive for apply/destroy)
- **Done polling** (waiting for engine completion)
- **PR rendering** (reading order_events, formatting IaC-specific comments)

The engine handles everything after submission: execution, orchestration, callbacks, timeouts.

## Architecture

```
GitHub Webhook
      │
      ▼
┌─────────────┐    ┌──────────────┐
│  API Gateway │───▶│ trigger-stepf│  (validate HMAC, check event type)
└─────────────┘    └──────┬───────┘
                          │
                   ┌──────▼───────┐
                   │  iac-ci      │
                   │  Step Function│
                   └──────┬───────┘
                          │
         ┌────────┬───────┼────────┬──────────┬──────────┐
         ▼        ▼       ▼        ▼          ▼          ▼
      [plan]  [apply] [destroy] [report]   [drift]   [costs]
         │        │       │        │          │          │
         │     confirm  confirm    │          │          │
         │        │       │        │          │          │
         ▼        ▼       ▼        ▼          ▼          ▼
      ┌────────────────────────────────────────────────────┐
      │           ValidateAndBuildPayload                   │
      │  shallow clone → read configs → validate folders    │
      │  → resolve cmds → build job_parameters_b64          │
      └──────────────────────┬─────────────────────────────┘
                             │
                      ┌──────▼───────┐
                      │SubmitToEngine│  POST job_parameters_b64
                      └──────┬───────┘
                             │
                      ┌──────▼───────┐
                      │  PollForDone │◄─────┐
                      └──────┬───────┘      │
                             │               │
                       ┌─────▼─────┐         │
                       │  done?    │──[no]───┘  + Wait 30s
                       └─────┬─────┘
                         [yes]│         [timeout] → RenderTimeout
                             │
                      ┌──────▼────────┐
                      │ RenderPR      │  read order_events → format comment
                      └───────────────┘
```

## PR Comment Command Grammar

All commands are issued as PR comments. The grammar is:

```
<action> iac-ci <target> [<args>...]
```

### Read-Only Commands (no confirmation required)

```
plan iac-ci <folder1>, <folder2>, ...
report iac-ci <folder1>, <folder2>, ...
report iac-ci -all
report iac-ci costs <report_name>
eval iac-ci drift <folder1>, <folder2>, ...
eval iac-ci drift -all
```

### Mutating Commands (confirmation required)

```
apply iac-ci <folder1>, <folder2>, ...
destroy iac-ci <folder1>, <folder2>, ...
```

**No `-all` for apply or destroy. Ever.**

### Pipeline Commands

```
exec iac-ci pipeline <pipeline_name>
```

Pipelines are defined in the global `.iac_ci/config.yaml`. They execute
folders sequentially (ordered list). The action (plan/apply/destroy) is
determined by the pipeline definition.

### Confirmation Commands

After `apply` or `destroy`, the system posts a summary and a confirmation
ID. The user must confirm explicitly:

```
confirm apply <confirmation_id>
confirm destroy <confirmation_id>
```

If no confirmation is received within `destroy_wait_seconds` (configurable),
the job expires and nothing happens. Inaction = safety.

### Drift Evaluation

`eval iac-ci drift` runs `terraform plan` and treats any detected changes
as a **failure**. This is useful for scheduled drift detection.

`-all` is allowed for drift since it is read-only.

## Global Configuration (v1)

Location: `<repo-root>/.iac_ci/config.yaml`

```yaml
version: 1

settings:
  destroy_wait_seconds: 120      # confirmation window for destroy
  apply_wait_seconds: 60         # confirmation window for apply
  default_timeout: 300           # per-order timeout (seconds)
  job_timeout: 1800              # max time to wait for engine completion
  poll_interval: 30              # how often to poll done endpoint
  tf_runtime: "tofu:1.8"        # default binary:version

pipelines:
  update_irsa_argocd:
    - terraform/irsa
    - terraform/argocd

  full_network_stack:
    - terraform/vpc
    - terraform/subnets
    - terraform/nat

reports:
  costs:
    all_prod_rds:
      filter:
        tags:
          Environment: production
          Project: config0
      group_by:
        - dimension: SERVICE
```

## Per-Folder Configuration (v1)

Location: `<folder>/.iac_ci/config.yaml`

```yaml
version: 1

apply: true                     # allow apply from this folder
destroy: false                  # allow destroy from this folder
timeout: 600                    # override default_timeout
tf_runtime: "tofu:1.8"         # override global tf_runtime
```

## Step Function Design

### iac-ci Step Function (preparation + polling)

```json
{
  "StartAt": "ParseCommand",
  "States": {
    "ParseCommand": {
      "Type": "Task",
      "Resource": "iac-ci-parse-command",
      "Next": "RouteAction"
    },
    "RouteAction": {
      "Type": "Choice",
      "Choices": [
        {"Variable": "$.action", "StringEquals": "destroy", "Next": "PostDestroyConfirmation"},
        {"Variable": "$.action", "StringEquals": "apply",   "Next": "PostApplyConfirmation"},
        {"Variable": "$.action", "StringEquals": "plan",    "Next": "ValidateAndBuild"},
        {"Variable": "$.action", "StringEquals": "report",  "Next": "ValidateAndBuild"},
        {"Variable": "$.action", "StringEquals": "drift",   "Next": "ValidateAndBuild"},
        {"Variable": "$.action", "StringEquals": "costs",   "Next": "BuildCostQuery"},
        {"Variable": "$.action", "StringEquals": "pipeline", "Next": "ValidateAndBuild"}
      ],
      "Default": "Done"
    },

    "PostDestroyConfirmation": {
      "Type": "Task",
      "Resource": "iac-ci-post-confirmation",
      "Next": "WaitForDestroyConfirmation"
    },
    "WaitForDestroyConfirmation": {
      "Type": "Wait",
      "SecondsPath": "$.destroy_wait_seconds",
      "Next": "CheckDestroyConfirmation"
    },
    "CheckDestroyConfirmation": {
      "Type": "Task",
      "Resource": "iac-ci-check-confirmation",
      "Next": "DestroyConfirmed?"
    },
    "DestroyConfirmed?": {
      "Type": "Choice",
      "Choices": [
        {"Variable": "$.confirmed", "BooleanEquals": true, "Next": "ValidateAndBuild"}
      ],
      "Default": "ConfirmationExpired"
    },

    "PostApplyConfirmation": {
      "Type": "Task",
      "Resource": "iac-ci-post-confirmation",
      "Next": "WaitForApplyConfirmation"
    },
    "WaitForApplyConfirmation": {
      "Type": "Wait",
      "SecondsPath": "$.apply_wait_seconds",
      "Next": "CheckApplyConfirmation"
    },
    "CheckApplyConfirmation": {
      "Type": "Task",
      "Resource": "iac-ci-check-confirmation",
      "Next": "ApplyConfirmed?"
    },
    "ApplyConfirmed?": {
      "Type": "Choice",
      "Choices": [
        {"Variable": "$.confirmed", "BooleanEquals": true, "Next": "ValidateAndBuild"}
      ],
      "Default": "ConfirmationExpired"
    },

    "ConfirmationExpired": {
      "Type": "Task",
      "Resource": "iac-ci-confirmation-expired",
      "Next": "Done"
    },

    "BuildCostQuery": {
      "Type": "Task",
      "Resource": "iac-ci-build-cost-query",
      "Next": "SubmitToEngine"
    },

    "ValidateAndBuild": {
      "Type": "Task",
      "Resource": "iac-ci-validate-and-build",
      "Next": "SubmitToEngine"
    },

    "SubmitToEngine": {
      "Type": "Task",
      "Resource": "iac-ci-submit-to-engine",
      "Next": "PollForDone"
    },

    "PollForDone": {
      "Type": "Task",
      "Resource": "iac-ci-poll-done",
      "Next": "IsDone?"
    },
    "IsDone?": {
      "Type": "Choice",
      "Choices": [
        {"Variable": "$.done", "BooleanEquals": true, "Next": "RenderPR"},
        {"Variable": "$.timed_out", "BooleanEquals": true, "Next": "RenderTimeout"}
      ],
      "Default": "WaitBeforePoll"
    },
    "WaitBeforePoll": {
      "Type": "Wait",
      "SecondsPath": "$.poll_interval",
      "Next": "PollForDone"
    },

    "RenderPR": {
      "Type": "Task",
      "Resource": "iac-ci-render-pr",
      "Next": "Done"
    },
    "RenderTimeout": {
      "Type": "Task",
      "Resource": "iac-ci-render-timeout",
      "Next": "Done"
    },

    "Done": {
      "Type": "Pass",
      "End": true
    }
  }
}
```

### Lambda Functions

| Lambda | Purpose | Timeout |
|--------|---------|---------|
| `iac-ci-trigger-stepf` | HMAC validation, event filtering, starts Step Function | 30s |
| `iac-ci-parse-command` | Parse webhook payload, extract action + folders | 30s |
| `iac-ci-post-confirmation` | Post confirmation prompt to PR, generate confirmation ID | 30s |
| `iac-ci-check-confirmation` | Check if user posted `confirm <action> <id>` | 30s |
| `iac-ci-confirmation-expired` | Update PR comment to show expiry | 30s |
| `iac-ci-validate-and-build` | Shallow clone, read configs, validate folders, resolve cmds, build payload | 300s |
| `iac-ci-build-cost-query` | Build AWS Cost Explorer query from config | 30s |
| `iac-ci-submit-to-engine` | POST job_parameters_b64 to engine API | 30s |
| `iac-ci-poll-done` | Check S3 done endpoint | 30s |
| `iac-ci-render-pr` | Read order_events, format + post PR comment | 300s |
| `iac-ci-render-timeout` | Post timeout failure comment | 30s |

## Module Structure

```
iac-ci/
├── CLAUDE.md
├── docs/
│   └── DESIGN.md                    # this file
├── engine/                          # aws-exec-engine (separate deployment)
├── .original/                       # archived reference
│
├── src/
│   ├── __init__.py
│   │
│   ├── common/                      # shared utilities
│   │   ├── __init__.py
│   │   ├── models.py                # dataclasses: Command, JobPayload, Order, FolderConfig
│   │   ├── github.py                # GitHub API client (PR comments, changed files)
│   │   ├── s3.py                    # S3 upload/download helpers
│   │   ├── dynamo.py                # DynamoDB helpers (runs, settings, confirmations)
│   │   ├── ssm.py                   # SSM Parameter Store helpers
│   │   ├── serialization.py         # base64 encode/decode
│   │   └── logging.py               # structured logging
│   │
│   ├── config/                      # configuration loading
│   │   ├── __init__.py
│   │   ├── global_config.py         # parse repo-root .iac_ci/config.yaml
│   │   ├── folder_config.py         # parse per-folder .iac_ci/config.yaml
│   │   └── settings.py              # parse iac-ci-settings DynamoDB table
│   │
│   ├── webhook/                     # webhook handling
│   │   ├── __init__.py
│   │   ├── handler.py               # Lambda: iac-ci-trigger-stepf
│   │   ├── validate.py              # HMAC signature validation
│   │   └── parse_event.py           # normalize GitHub/Bitbucket payloads
│   │
│   ├── command/                     # PR comment command parsing
│   │   ├── __init__.py
│   │   ├── handler.py               # Lambda: iac-ci-parse-command
│   │   ├── grammar.py               # command grammar parser
│   │   └── validator.py             # folder permission + safety checks
│   │
│   ├── confirmation/                # apply/destroy confirmation flow
│   │   ├── __init__.py
│   │   ├── post_handler.py          # Lambda: iac-ci-post-confirmation
│   │   ├── check_handler.py         # Lambda: iac-ci-check-confirmation
│   │   └── expired_handler.py       # Lambda: iac-ci-confirmation-expired
│   │
│   ├── package/                     # config reading + job building
│   │   ├── __init__.py
│   │   ├── handler.py               # Lambda: iac-ci-validate-and-build
│   │   ├── git_clone.py             # shallow clone to read .iac_ci configs
│   │   ├── cmd_resolver.py          # translate action + config into cmds[]
│   │   ├── cost_query.py            # build AWS Cost Explorer queries
│   │   └── job_builder.py           # assemble engine job_parameters_b64
│   │
│   ├── submit/                      # engine submission
│   │   ├── __init__.py
│   │   └── handler.py               # Lambda: iac-ci-submit-to-engine
│   │
│   ├── poll/                        # done endpoint polling
│   │   ├── __init__.py
│   │   └── handler.py               # Lambda: iac-ci-poll-done
│   │
│   └── render/                      # PR comment rendering
│       ├── __init__.py
│       ├── handler.py               # Lambda: iac-ci-render-pr
│       ├── timeout_handler.py       # Lambda: iac-ci-render-timeout
│       ├── event_reader.py          # read order_events from DynamoDB
│       └── formatters/              # IaC-specific PR comment formatters
│           ├── __init__.py
│           ├── base.py              # base formatter interface
│           ├── tf_plan.py           # terraform plan diff formatting
│           ├── tf_fmt.py            # terraform fmt results
│           ├── tf_validate.py       # terraform validate results
│           ├── tfsec.py             # tfsec security scan formatting
│           ├── infracost.py         # infracost cost estimate formatting
│           ├── drift.py             # drift detection formatting
│           ├── cost_report.py       # AWS Cost Explorer results formatting
│           └── summary.py           # multi-folder summary table
│
├── tests/
│   ├── unit/
│   │   ├── test_grammar.py          # command parsing tests
│   │   ├── test_validator.py        # folder permission tests
│   │   ├── test_cmd_resolver.py     # command resolution tests
│   │   ├── test_job_builder.py      # payload construction tests
│   │   └── test_formatters.py       # PR comment formatting tests
│   └── integration/
│
├── infra/                           # Terraform for iac-ci deployment
│   ├── 01-dynamodb/                 # settings + confirmations tables
│   ├── 02-lambdas/                  # all Lambda functions
│   ├── 03-stepfunction/             # Step Function definition
│   └── 04-api-gateway/             # webhook endpoint
│
├── docker/
│   └── Dockerfile                   # single image for all iac-ci Lambdas
│
├── scripts/
│   └── register_repo.sh             # add repo to iac-ci-settings table
│
└── requirements.txt
```

## Command Resolution

The `cmd_resolver.py` module translates an action + folder config into
concrete shell commands for the engine.

### plan / check

```python
def resolve_plan(folder_config, global_config):
    binary, version = folder_config.tf_runtime.split(":")
    return {
        "cmds": [
            f"{binary} init -no-color",
            f"{binary} fmt -check -no-color",
            f"{binary} validate -no-color",
            f"{binary} plan -out=plan.out -no-color",
            f"{binary} show -json plan.out > plan.json",
            "tfsec . --format json --out tfsec.json --no-color || true",
            "infracost breakdown --path . --format json --out-file infracost.json || true",
        ],
        "timeout": folder_config.timeout,
        "use_lambda": True
    }
```

### apply

```python
def resolve_apply(folder_config, global_config):
    binary, version = folder_config.tf_runtime.split(":")
    return {
        "cmds": [
            f"{binary} init -no-color",
            f"{binary} apply -auto-approve -no-color",
        ],
        "timeout": folder_config.timeout,
        "use_lambda": False  # CodeBuild for mutating operations
    }
```

### destroy

```python
def resolve_destroy(folder_config, global_config):
    binary, version = folder_config.tf_runtime.split(":")
    return {
        "cmds": [
            f"{binary} init -no-color",
            f"{binary} destroy -auto-approve -no-color",
        ],
        "timeout": folder_config.timeout,
        "use_lambda": False
    }
```

### drift

```python
def resolve_drift(folder_config, global_config):
    binary, version = folder_config.tf_runtime.split(":")
    return {
        "cmds": [
            f"{binary} init -no-color",
            f"{binary} plan -detailed-exitcode -no-color",
            # exit code 2 = changes detected = drift = failure
        ],
        "timeout": folder_config.timeout,
        "use_lambda": True
    }
```

### costs

```python
def resolve_costs(report_name, report_config, global_config):
    query = build_cost_explorer_query(report_config)
    b64 = base64.b64encode(json.dumps(query).encode()).decode()
    return {
        "cmds": [
            f"echo '{b64}' | base64 -d > /tmp/cost-query.json",
            "aws ce get-cost-and-usage --cli-input-json file:///tmp/cost-query.json > /tmp/cost-result.json",
        ],
        "timeout": 60,
        "use_lambda": True
    }
```

## Event Writing Convention

Commands executed by the engine write structured events to a local shared
directory. The engine's main process transfers these to the `order_events`
DynamoDB table.

### Shared Directory Layout

```
/var/tmp/share/{trace_id}/events/
├── tf_plan.json
├── tf_fmt.json
├── tf_validate.json
├── tfsec.json
├── infracost.json
├── drift.json
└── cost_report.json
```

### Event Schema

Each event is a JSON file:

```json
{
  "type": "tf_plan",
  "status": "changes",
  "data": {
    "plan_text_b64": "<base64 encoded plan output>",
    "plan_json_b64": "<base64 encoded plan JSON>",
    "add": 3,
    "change": 1,
    "destroy": 0
  }
}
```

### Event Types

| Type | Status Values | Data Fields |
|------|---------------|-------------|
| `tf_plan` | `changes`, `no_changes`, `error` | `plan_text_b64`, `plan_json_b64`, `add`, `change`, `destroy` |
| `tf_fmt` | `pass`, `fail` | `files` (list of unformatted files) |
| `tf_validate` | `pass`, `fail` | `errors` (list of validation errors) |
| `tfsec` | `pass`, `fail` | `findings`, `severity_counts` |
| `infracost` | `success`, `error` | `monthly_cost`, `diff_b64`, `breakdown_json_b64` |
| `drift` | `no_drift`, `drift` | `plan_text_b64` |
| `cost_report` | `success`, `error` | `period`, `total`, `by_service`, `delta_day`, `delta_week` |

## Engine Job Payload Example

For `plan iac-ci terraform/vpc, terraform/rds`:

```json
{
  "git_repo": "org/infra-repo",
  "pr_number": 42,
  "git_token_location": "aws:::ssm:/iac-ci/github-token",
  "username": "gear",
  "flow_label": "plan",
  "job_timeout": 1800,
  "orders": [
    {
      "order_name": "plan-terraform/vpc",
      "cmds": [
        "tofu init -no-color",
        "tofu fmt -check -no-color",
        "tofu validate -no-color",
        "tofu plan -out=plan.out -no-color",
        "tofu show -json plan.out > plan.json",
        "tfsec . --format json --out tfsec.json --no-color || true",
        "infracost breakdown --path . --format json --out-file infracost.json || true"
      ],
      "timeout": 300,
      "git_folder": "terraform/vpc",
      "ssm_paths": ["/infra/staging/aws-creds"],
      "use_lambda": true,
      "queue_id": "plan-vpc",
      "must_succeed": true
    },
    {
      "order_name": "plan-terraform/rds",
      "cmds": [
        "tofu init -no-color",
        "tofu fmt -check -no-color",
        "tofu validate -no-color",
        "tofu plan -out=plan.out -no-color",
        "tofu show -json plan.out > plan.json",
        "tfsec . --format json --out tfsec.json --no-color || true",
        "infracost breakdown --path . --format json --out-file infracost.json || true"
      ],
      "timeout": 300,
      "git_folder": "terraform/rds",
      "ssm_paths": ["/infra/staging/aws-creds"],
      "use_lambda": true,
      "queue_id": "plan-rds",
      "dependencies": ["plan-vpc"],
      "must_succeed": true
    }
  ]
}
```

Orders execute **sequentially** via `dependencies` chain. Each order depends
on the previous one. This is the micro-pipeline pattern.

The engine clones `git_repo` once (grouped by `git_repo:commit_hash`),
then extracts each `git_folder` to build per-order `exec.zip` packages.
iac-ci never touches S3 for code packaging.

## Confirmation Flow

### Step 1: User comments `destroy iac-ci terraform/vpc`

### Step 2: iac-ci posts confirmation prompt

```markdown
## Destroy Confirmation Required

**Action:** destroy
**Folders:**
- `terraform/vpc`

**Confirmation ID:** `abc123`

To proceed, comment within 120 seconds:
```
confirm destroy abc123
```

iac-ci:::confirmation::abc123
```

### Step 3: Wait (configurable via `destroy_wait_seconds`)

### Step 4: Check for confirmation comment

Lambda searches PR comments for `confirm destroy abc123`.

- **Found:** proceed to ValidateAndBuild
- **Not found:** update comment to show expiry

### Step 5: On expiry

```markdown
## Destroy Confirmation Expired

**Action:** destroy
**Folders:**
- `terraform/vpc`

No confirmation received within 120 seconds. No action taken.
```

## Issue-Driven Reports

When a GitHub issue is created (not a PR), iac-ci can run read-only
operations:

1. Webhook receives `event_type: issues`, `action: opened`
2. Parse issue title/body for command (same grammar, restricted to read-only)
3. Create a branch + PR programmatically
4. Run the report pipeline against that PR
5. Post results as PR comment

**Safety constraint:** Issues can only trigger `report`, `eval drift`, `costs`.
Never `apply`, `destroy`, or `plan` (no code changes to plan against).

## DynamoDB Tables (iac-ci specific)

### iac-ci-settings

Same as original. Per-repo configuration:

```
PK: trigger_id (from API Gateway URL path)

Fields:
  repo_name, git_url, ssh_url,
  ssm_ssh_key, ssm_iac_ci_github_token,
  s3_bucket_tmp, remote_stateful_bucket,
  secret (HMAC webhook validation),
  aws_default_region,
  engine_api_url (engine's API Gateway URL),
  engine_webhook_secret (HMAC secret for engine submission)
```

### iac-ci-confirmations

Tracks pending confirmations for apply/destroy:

```
PK: confirmation_id
TTL: wait_seconds + 60 (auto-cleanup)

Fields:
  action, folders, pr_number, repo_name, owner,
  trigger_id, run_id, webhook_info_b64,
  created_at, expires_at, confirmed (bool),
  comment_id (for updating the confirmation comment)
```

## Separation of Concerns

| Concern | iac-ci | Engine |
|---------|--------|--------|
| Webhook HMAC validation | Yes | Yes (its own) |
| PR comment grammar parsing | Yes | No |
| Folder permission validation | Yes | No |
| Apply/destroy confirmation | Yes | No |
| Git clone + code packaging | No | Yes (per-order via git_folder) |
| Command resolution (action → cmds[]) | Yes | No |
| Job submission | Yes (API call) | Yes (receives) |
| Order execution | No | Yes |
| Event storage (order_events) | No | Yes |
| Done signal (S3 marker) | No (reads it) | Yes (writes it) |
| Poll / wait for done | Yes | No |
| Read order_events | Yes | No (stores them) |
| IaC-specific PR rendering | Yes | No |
| Generic PR status comments | No | Yes (progress updates) |

Note: iac-ci does a **lightweight clone** (shallow, depth=1) solely to read
`.iac_ci/config.yaml` files for validation and command resolution. It does
NOT zip or upload code to S3. The engine handles all code packaging via
`git_folder` in the order payload — the engine's `repackage` step clones
at the specified commit, extracts each folder, and builds `exec.zip`.

The engine's `repackage` step should group orders by `git_repo:commit_hash`,
clone once per group, and extract each `git_folder` from the single local
clone. This means 100 orders against the same repo = 1 git clone + 100
folder extractions, not 100 clones.
