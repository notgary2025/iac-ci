# iac-ci Build Plan

## Build Order

8 phases, each produces testable, working code before moving on.

---

### Phase 1: Foundation (models + common utilities)

**Goal:** Core data structures and shared helpers that everything depends on.

**Files:**
```
src/__init__.py
src/common/__init__.py
src/common/models.py          # Command, FolderConfig, GlobalConfig, JobPayload, Order dataclasses
src/common/serialization.py   # b64_encode, b64_decode
src/common/logging.py         # structured logger (wrapper around stdlib logging)
src/common/github.py          # GitHub API client: PR comments CRUD, find by tag, get changed dirs
src/common/dynamo.py          # DynamoDB helpers: settings table, confirmations table, order_events read
src/common/ssm.py             # SSM get_parameter helper
src/common/s3.py              # S3 head_object (for done endpoint check)
```

**Test:** Unit tests for models (serialization round-trips, validation).
`tests/unit/test_models.py`

**Key decisions:**
- `Command` dataclass: `action`, `folders`, `pipeline_name`, `report_name`, `flags` (like `-all`)
- `FolderConfig` dataclass: `apply`, `destroy`, `timeout`, `tf_runtime`
- `GlobalConfig` dataclass: `version`, `settings`, `pipelines`, `reports`
- `JobPayload` dataclass: mirrors engine's `job_parameters_b64` schema
- `Order` dataclass: `order_name`, `cmds`, `timeout`, `git_folder`, `queue_id`, `dependencies`, `execution_target`, `must_succeed`

---

### Phase 2: Config Loading

**Goal:** Parse global and per-folder `.iac_ci/config.yaml`, load settings from DynamoDB.

**Files:**
```
src/config/__init__.py
src/config/global_config.py   # parse repo-root .iac_ci/config.yaml → GlobalConfig
src/config/folder_config.py   # parse per-folder .iac_ci/config.yaml → FolderConfig
src/config/settings.py        # load iac-ci-settings DynamoDB entry by trigger_id → dict
```

**Test:** Unit tests with sample YAML fixtures.
`tests/unit/test_config.py`
`tests/fixtures/global_config_v1.yaml`
`tests/fixtures/folder_config_v1.yaml`

---

### Phase 3: Command Parsing + Validation

**Goal:** Parse PR comment text into a structured `Command`, validate folder permissions.

**Files:**
```
src/command/__init__.py
src/command/grammar.py        # parse comment string → Command dataclass
src/command/validator.py      # validate Command against folder configs + safety rules
```

**Grammar rules:**
- Tokenize on whitespace, first token is action
- Second token must be `iac-ci` (namespace identifier)
- Remaining tokens are target-specific: folders (comma-separated), flags, pipeline name
- `confirm <action> <id>` is a special case (not routed through normal flow)
- Reject `-all` for apply/destroy at parse level

**Validation rules:**
- Each folder must have `.iac_ci/config.yaml`
- `apply` requires `apply: true` in folder config
- `destroy` requires `destroy: true` in folder config
- Pipeline name must exist in global config
- `-all` only allowed for report/drift

**Test:** Extensive unit tests — this is the most parser-heavy module.
`tests/unit/test_grammar.py`
`tests/unit/test_validator.py`

---

### Phase 4: Webhook Handler + Event Parsing

**Goal:** Lambda that receives API Gateway event, validates HMAC, normalizes
webhook payload, determines if it's actionable, starts Step Function.

**Files:**
```
src/webhook/__init__.py
src/webhook/handler.py        # Lambda: iac-ci-trigger-stepf
src/webhook/validate.py       # HMAC-SHA256 signature verification
src/webhook/parse_event.py    # normalize GitHub payload → webhook_info dict
```

**This Lambda does:**
1. Validate HMAC signature using secret from iac-ci-settings
2. Check event type (issue_comment, pull_request, issues, push, ping)
3. For issue_comment: extract first word, check if valid action
4. For issues: check if body matches command grammar, restrict to read-only
5. Start Step Function with normalized event as input
6. Return 200

**Test:** Unit tests with sample GitHub webhook payloads.
`tests/unit/test_webhook.py`
`tests/fixtures/github_issue_comment.json`
`tests/fixtures/github_pull_request.json`
`tests/fixtures/github_issue_created.json`

---

### Phase 5: Command Handler (Step Function entry point)

**Goal:** Lambda invoked as first Step Function state. Parses the full
command from the normalized webhook event, resolves action + targets,
returns routing data for the Choice state.

**Files:**
```
src/command/handler.py        # Lambda: iac-ci-parse-command
```

**Input:** Normalized webhook event from trigger-stepf
**Output:** `{ action, folders, pipeline_name, report_name, flags, webhook_info, settings, ... }`

The Choice state in the Step Function routes based on `$.action`.

**Test:** Integration-style test with mock webhook input.
`tests/unit/test_command_handler.py`

---

### Phase 6: Confirmation Flow

**Goal:** Three Lambdas for the double-positive apply/destroy confirmation.

**Files:**
```
src/confirmation/__init__.py
src/confirmation/post_handler.py     # Lambda: iac-ci-post-confirmation
src/confirmation/check_handler.py    # Lambda: iac-ci-check-confirmation
src/confirmation/expired_handler.py  # Lambda: iac-ci-confirmation-expired
```

**post_handler:**
1. Generate confirmation_id (short random string)
2. Write to iac-ci-confirmations DynamoDB (with TTL)
3. Post PR comment with confirmation prompt + ID
4. Return `{ confirmation_id, destroy_wait_seconds or apply_wait_seconds, ... }`

**check_handler:**
1. Search PR comments for `confirm <action> <confirmation_id>`
2. If found: update DynamoDB `confirmed: true`, return `{ confirmed: true, ... }`
3. If not found: return `{ confirmed: false, ... }`

**expired_handler:**
1. Update the confirmation PR comment to show "Expired"
2. Clean up DynamoDB entry

**Test:** Unit tests with mocked GitHub API + DynamoDB.
`tests/unit/test_confirmation.py`

---

### Phase 7: ValidateAndBuild + Command Resolution + Job Builder

**Goal:** The core Lambda that reads configs, validates, resolves commands,
and builds the engine payload. This is the heaviest Lambda.

**Files:**
```
src/package/__init__.py
src/package/handler.py        # Lambda: iac-ci-validate-and-build
src/package/git_clone.py      # shallow clone to read .iac_ci configs
src/package/cmd_resolver.py   # action + folder_config → cmds[] + order params
src/package/cost_query.py     # build Cost Explorer JSON from report config
src/package/job_builder.py    # assemble full job_parameters_b64
```

**handler flow:**
1. Shallow clone repo at commit_hash (for config reading only)
2. Read global `.iac_ci/config.yaml` → GlobalConfig
3. For each folder in command:
   - Read folder `.iac_ci/config.yaml` → FolderConfig
   - Validate permissions (apply/destroy allowed?)
   - Resolve commands via cmd_resolver
4. If pipeline: resolve folder list from global config, chain dependencies
5. Build `JobPayload` via job_builder
6. Return payload for SubmitToEngine

**cmd_resolver resolves:**
- plan → init, fmt, validate, plan, show, tfsec, infracost
- apply → init, apply
- destroy → init, destroy
- drift → init, plan -detailed-exitcode
- report → init, fmt, validate, plan, show, tfsec, infracost, plan -detailed-exitcode
- costs → base64 decode + aws ce get-cost-and-usage

**cost_query builds:**
- Today vs yesterday delta
- Today vs last-week-avg delta
- Month-to-date total
- Three separate cost queries per report

**Test:** Unit tests for each resolver, job builder output validation.
`tests/unit/test_cmd_resolver.py`
`tests/unit/test_cost_query.py`
`tests/unit/test_job_builder.py`

---

### Phase 8: Submit + Poll + Render

**Goal:** The remaining three Lambda groups: submit to engine, poll for
done, and render the final PR comment.

**Files:**
```
src/submit/__init__.py
src/submit/handler.py            # Lambda: iac-ci-submit-to-engine

src/poll/__init__.py
src/poll/handler.py              # Lambda: iac-ci-poll-done

src/render/__init__.py
src/render/handler.py            # Lambda: iac-ci-render-pr
src/render/timeout_handler.py    # Lambda: iac-ci-render-timeout
src/render/event_reader.py       # read order_events from engine's DynamoDB
src/render/formatters/__init__.py
src/render/formatters/base.py
src/render/formatters/tf_plan.py
src/render/formatters/tf_fmt.py
src/render/formatters/tf_validate.py
src/render/formatters/tfsec.py
src/render/formatters/infracost.py
src/render/formatters/drift.py
src/render/formatters/cost_report.py
src/render/formatters/summary.py
```

**submit/handler:**
1. Base64-encode JobPayload
2. Compute HMAC-SHA256 signature with engine_webhook_secret
3. POST to engine_api_url
4. Parse response: extract run_id, trace_id, done_endpt
5. Return `{ run_id, trace_id, done_endpt, poll_interval, job_timeout, ... }`

**poll/handler:**
1. S3 head_object on done_endpt path
2. If exists: read content, return `{ done: true, status: ... }`
3. If not: check elapsed time vs job_timeout
   - Exceeded: return `{ timed_out: true }`
   - Not exceeded: return `{ done: false, timed_out: false }`

**render/handler:**
1. Read all order_events for trace_id from engine's DynamoDB
2. Group events by order_name and event type
3. For each order: run appropriate formatters
4. Build summary table (multi-folder)
5. Compose full PR comment markdown
6. Upsert PR comment with search tag (clean up old status comments)

**render/timeout_handler:**
1. Post timeout failure comment to PR
2. Include whatever partial results are available

**Formatters:** Each takes event data, returns markdown string.
- `tf_plan.py`: collapsible plan diff, resource count summary
- `tfsec.py`: severity table, finding list
- `infracost.py`: monthly cost, diff from baseline
- `cost_report.py`: service breakdown table with day/week/month deltas
- `drift.py`: drift/no-drift badge, plan diff if drift
- `summary.py`: multi-folder table with per-folder status

**Test:** Formatter unit tests with fixture event data.
`tests/unit/test_formatters.py`
`tests/unit/test_event_reader.py`
`tests/fixtures/order_events/`

---

### Phase 9: Infrastructure + Docker + Deployment

**Goal:** Terraform modules, Dockerfile, Step Function definition, API Gateway.

**Files:**
```
docker/Dockerfile

infra/01-dynamodb/
  main.tf                     # iac-ci-settings, iac-ci-confirmations tables
  variables.tf
  outputs.tf

infra/02-lambdas/
  main.tf                     # all 11 Lambda functions
  variables.tf
  outputs.tf
  policy.json.tpl             # IAM policy

infra/03-stepfunction/
  main.tf                     # Step Function state machine
  variables.tf

infra/04-api-gateway/
  main.tf                     # HTTP API + POST /webhook/{trigger_id} route
  variables.tf

scripts/register_repo.sh      # CLI to add repo to iac-ci-settings table

requirements.txt
```

**Dockerfile:** Single image based on `public.ecr.aws/lambda/python:3.14`
with all src/ code. Lambda functions use different `image_config.command`
overrides pointing to each handler.

**Step Function:** Terraform resource with the JSON definition from DESIGN.md,
parameterized with Lambda ARNs.

---

## Build Sequence Summary

```mermaid
graph LR
    P1["Phase 1<br><b>Foundation</b><br><i>models + common</i>"]
    P2["Phase 2<br><b>Config</b><br><i>global + folder</i>"]
    P3["Phase 3<br><b>Command Parsing</b><br><i>grammar + validation</i>"]
    P4["Phase 4<br><b>Webhook</b><br><i>trigger-stepf</i>"]
    P5["Phase 5<br><b>Command Handler</b><br><i>parse-command</i>"]
    P6["Phase 6<br><b>Confirmation</b><br><i>3 Lambdas</i>"]
    P7["Phase 7<br><b>ValidateAndBuild</b><br><i>cmd resolver</i>"]
    P8["Phase 8<br><b>Submit+Poll+Render</b><br><i>4 Lambdas + formatters</i>"]
    P9["Phase 9<br><b>Infra+Docker</b><br><i>Terraform + deploy</i>"]

    P1 --> P2
    P1 --> P3
    P2 --> P3
    P1 --> P4
    P3 --> P4
    P3 --> P5
    P4 --> P5
    P1 --> P6
    P1 --> P7
    P2 --> P7
    P3 --> P7
    P1 --> P8
    P7 --> P8
    P1 --> P9
    P2 --> P9
    P3 --> P9
    P4 --> P9
    P5 --> P9
    P6 --> P9
    P7 --> P9
    P8 --> P9

    style P1 fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style P2 fill:#0a3544,stroke:#06b6d4,color:#e2e8f0
    style P3 fill:#0a3544,stroke:#06b6d4,color:#e2e8f0
    style P4 fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style P5 fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style P6 fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style P7 fill:#3d1f00,stroke:#f97316,color:#e2e8f0
    style P8 fill:#003d2b,stroke:#10b981,color:#e2e8f0
    style P9 fill:#3d2b00,stroke:#eab308,color:#e2e8f0
```

Phases 1-3 are pure Python, no AWS dependencies, fully unit-testable.
Phases 4-8 need mocked AWS (moto) for testing.
Phase 9 is infrastructure-only.
