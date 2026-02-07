# Plan: Standardize IAC Execution Interface

## Goal

Create a unified execution interface that works identically on both **AWS Lambda** and **AWS CodeBuild**, so that the same buildspec-like definition, the same input mechanisms (SSM, Secrets Manager, S3), and the same shell-out execution engine can run terraform, a Go binary, a Python script, or any arbitrary list of shell commands — regardless of the underlying compute platform.

---

## 1. Current State Analysis

### 1.1 How Lambda Executes IAC Today

**Entry path:**
```
app_lambda.py (handler)
  → LambdaHandler (parses event)
    → Main.run()
      → TriggerLambdabuild._exec_in_aws()
        → Lambdabuild._set_buildparams() → LambdaResourceHelper.submit()
          → Lambda invocation with base64-encoded payload
```

**Executor Lambda (deployment/2-lambda-and-codebuild-executors/lambda/iac-ci-executors/):**
```
main.py (handler)
  → cleanup_tmp_directory()
  → _set_lambda_env()  (HOME=/tmp/lambda)
  → subprocess.run(main_tf.py <base64_event>)
    → main_tf.py → TF_Lambda(**config)
      → TF_Lambda.run()
        → ShellOut.exec_cmds() for each phase: prebuild, build, postbuild
          → subprocess.Popen(command, shell=True)
```

**Key characteristics:**
- Commands are generated as Python lists of shell strings, base64-encoded, sent as Lambda payload
- Three build phases: `prebuild`, `build`, `postbuild` (no `finalize`)
- Phase failure aborts remaining phases (no "always run" finalize phase)
- Writable directory is `/tmp` (Lambda has ~512MB–10GB in `/tmp`)
- Binary installs go to `/tmp/{iac_platform}/bin/`
- Source files extracted to `/tmp/{iac_platform}/{stateful_id}/run/`
- Environment variables decoded from base64, set via `os.environ`
- Logging via `DirectPrintLogger` and temp files in `/tmp/cmd_output_*.log`
- Results written to S3: `executions/{execution_id}/result.json`
- Shell execution uses `subprocess.Popen(command, shell=True)` with env dict
- Lambda writes helper shell scripts at init (`write_awscli_entrypt`, `write_unzip_cli`, etc.) because Lambda doesn't have standard unix tools
- S3 source zip downloaded via boto3 (Python), not aws cli, into the run directory
- Env vars from the S3 zip include encrypted `.env` files (`build_env_vars.env.enc`, `ssm.env.enc`)

**Lambda limitations:**
- 15-minute max execution time
- Limited disk (`/tmp` only, max 10GB)
- No Docker support
- No privileged mode
- Must bundle all tools in Lambda layer or download at runtime
- Cannot install OS packages (no apt-get)

### 1.2 How CodeBuild Executes IAC Today

**Entry path:**
```
app_lambda.py (handler)
  → LambdaHandler (parses event)
    → Main.run()
      → TriggerCodebuild._exec_in_aws()
        → Codebuild._set_buildparams() → get_buildspec() → CodebuildResourceHelper.submit()
          → codebuild_client.start_build(buildspecOverride=yaml_string, ...)
```

**Key characteristics:**
- Commands are assembled into a YAML buildspec string, passed as `buildspecOverride`
- Two build phases used today: `pre_build` (on-failure: ABORT) and `build` (on-failure: ABORT)
- No post_build or finalize phases currently used in dynamic buildspec
- Static template (`buildspec-tf.yml.tpl`) shows all 4 phases: install, pre_build, build, post_build
- Docker container: `aws/codebuild/standard:7.0` (Ubuntu 22.04, privileged mode)
- Binary installs go to `/usr/local/bin/`
- `TMPDIR=/tmp` is set as env var in buildspec
- SSM parameters injected via buildspec `env.parameter-store` section (CodeBuild-native)
- Environment variables passed as CodeBuild env var overrides (PLAINTEXT type)
- Source files from S3 via `aws s3 cp` shell commands (not boto3)
- Env var files decoded via shell: `cat file.enc | base64 -d > file`
- Additional SSM names resolved by generating a shell script, storing it in SSM, then running it
- Logging native to CodeBuild (CloudWatch + S3 gzip logs)
- Build timeout: 90 minutes default (configurable)
- Full OS access: can `apt-get install`, run Docker, etc.

### 1.3 Key Differences Summary

| Aspect | Lambda | CodeBuild |
|--------|--------|-----------|
| Phase names | `prebuild`, `build`, `postbuild` | `pre_build`, `build`, `post_build` |
| Finalize (always-run) | None | None (but CodeBuild supports it natively) |
| Command format | Python list of strings, base64-encoded | YAML buildspec string |
| Shell execution | `subprocess.Popen(cmd, shell=True)` | Native shell in Docker container |
| Binary install dir | `/tmp/{platform}/bin/` | `/usr/local/bin/` |
| Working dir | `/tmp/{platform}/{stateful_id}/run/` | `/tmp/{platform}/{stateful_id}/run/` (same) |
| SSM retrieval | Boto3 in Python (pre-fetch) | Buildspec `env.parameter-store` (native) |
| S3 source download | Boto3 `download_fileobj` (Python) | `aws s3 cp` (shell) |
| Env var loading | Python `os.environ` | Shell `export` + buildspec variables |
| OS packages | Cannot install | `apt-get install` available |
| Timeout | 15 min max | 90 min default, 8 hours max |
| Docker | Not available | Available (privileged mode) |
| Writable dirs | `/tmp` only | Full filesystem |

### 1.4 Common Patterns (Already Shared)

- Both use `TFCmdOnAWS` to generate the same terraform commands
- Both use `TFAwsBaseBuildParams` for parameter setup
- Both use `TFAppHelper` for directory layout (`$TMPDIR/{iac_platform}/$STATEFUL_ID/run/`)
- Both share environment variable keys: `IAC_PLATFORM`, `TF_PATH`, `METHOD`, `OUTPUT_BUCKET`, `REMOTE_SRC_BUCKET`, `STATEFUL_ID`, `TMPDIR`, etc.
- Both download source from S3 zip, extract to run dir
- Both support the same terraform operations (init, validate, plan, apply, destroy)

---

## 2. Proposed Standard Execution Interface

### 2.1 Unified Buildspec Format

Adopt a CodeBuild-inspired buildspec format that works on both Lambda and CodeBuild. This is a YAML/dict structure — on CodeBuild it gets rendered to native YAML buildspec; on Lambda it gets interpreted by the Python executor.

```yaml
version: "1.0"

env:
  variables:                    # Plain environment variables
    TMPDIR: /tmp
    APP_DIR: var/tmp/terraform
  parameter-store:              # SSM Parameter Store references (key: ssm-path)
    SSM_VALUE: /iac-ci/imported/tmp/abc123
  secrets-manager:              # Secrets Manager references (key: secret-arn)
    DB_PASSWORD: arn:aws:secretsmanager:us-east-1:123456:secret:my-secret
  s3:                           # S3 source package
    bucket: my-bucket
    key: stateful-id/state/src.zip
    extract_to: $TMPDIR/$IAC_PLATFORM/$STATEFUL_ID/run

phases:
  pre_build:
    on-failure: ABORT           # ABORT | CONTINUE
    commands:
      - echo "Installing terraform"
      - /tmp/install_terraform.sh
      - echo "Loading env files"

  build:
    on-failure: ABORT
    commands:
      - cd $EXEC_DIR && terraform init
      - cd $EXEC_DIR && terraform plan -out=tfplan
      - cd $EXEC_DIR && terraform apply tfplan

  post_build:
    on-failure: CONTINUE
    commands:
      - echo "Uploading state"
      - aws s3 cp state.tar.gz s3://$REMOTE_STATEFUL_BUCKET/$STATEFUL_ID/

  finalize:                     # Always runs, even if previous phases fail
    commands:
      - echo "Cleanup"
      - rm -rf $TMPDIR/$IAC_PLATFORM
```

### 2.2 Standard Execution Engine (Python)

A single Python class `BuildExecutor` that both Lambda and CodeBuild use. It replaces the current `TF_Lambda` + `ShellOut` combo on Lambda, and replaces the YAML buildspec generation on CodeBuild.

```
┌─────────────────────────────────────────────────┐
│                  BuildExecutor                  │
│                                                 │
│  Inputs:                                        │
│    - buildspec (dict/yaml)                      │
│    - env_overrides (dict)                       │
│    - working_dir (default: /tmp)                │
│                                                 │
│  Responsibilities:                              │
│    1. Resolve env.variables → os.environ        │
│    2. Resolve env.parameter-store → fetch SSM   │
│    3. Resolve env.secrets-manager → fetch secret│
│    4. Resolve env.s3 → download & extract zip   │
│    5. Execute phases in order:                  │
│       pre_build → build → post_build → finalize │
│    6. Handle on-failure per phase               │
│    7. finalize always runs                      │
│    8. Stream/capture logs                       │
│    9. Return structured result                  │
│                                                 │
│  Shell Execution:                               │
│    subprocess.Popen(cmd, shell=True, env=env,   │
│                     cwd=working_dir)            │
│                                                 │
│  Result:                                        │
│    { status, exitcode, phase_results, logs }    │
└─────────────────────────────────────────────────┘
```

### 2.3 Platform Adapters

Thin adapters that prepare the environment and then delegate to `BuildExecutor`:

```
┌─────────────────────┐     ┌─────────────────────┐
│   LambdaAdapter     │     │  CodeBuildAdapter    │
│                     │     │                      │
│ - cleanup /tmp      │     │ - render buildspec   │
│ - set HOME=/tmp/λ   │     │   YAML from spec     │
│ - write helper      │     │ - OR run             │
│   scripts           │     │   BuildExecutor in   │
│ - run BuildExecutor │     │   the Docker         │
│   directly in proc  │     │   container          │
│ - write results     │     │ - logs to CloudWatch │
│   to S3             │     │                      │
└─────────────────────┘     └─────────────────────┘
```

**Lambda path:** The Lambda handler deserializes the buildspec, instantiates `BuildExecutor`, and runs it in-process. This replaces the current approach of launching `main_tf.py` as a subprocess.

**CodeBuild path (Option A — native buildspec):** The adapter renders the buildspec dict into CodeBuild-native YAML and submits via `start_build(buildspecOverride=...)`. This is how it works today but with a standardized input format.

**CodeBuild path (Option B — Python executor in Docker):** The CodeBuild buildspec simply installs Python, downloads the executor package, and runs `BuildExecutor` inside the Docker container. This gives identical behavior to Lambda. The buildspec would be:

```yaml
version: 0.2
phases:
  build:
    commands:
      - pip install iac-ci-executor
      - python -m iac_ci.executor --spec-s3 s3://bucket/specs/build-xyz.yaml
```

Option B is recommended for maximum consistency.

### 2.4 Input Resolution

All inputs are resolved by `BuildExecutor` before any phase runs:

```
┌──────────────────────────────────────────────────────┐
│                 Input Resolution Order                │
│                                                      │
│  1. env.variables     → set in os.environ directly   │
│  2. env.parameter-store → boto3 SSM GetParameter     │
│     (WithDecryption=True) → set in os.environ        │
│  3. env.secrets-manager → boto3 SecretsManager       │
│     GetSecretValue → set in os.environ               │
│  4. env.s3            → boto3 S3 download_fileobj    │
│     → unzip to extract_to directory                  │
│  5. Env var files in zip (build_env_vars.env.enc)    │
│     → base64 decode → parse → set in os.environ     │
│                                                      │
│  All steps use boto3 (Python) — not aws cli.         │
│  This works on both Lambda and CodeBuild.            │
└──────────────────────────────────────────────────────┘
```

### 2.5 Standard Directory Layout

Both Lambda and CodeBuild use `/tmp` as the base writable directory:

```
/tmp/                                    # $TMPDIR - common writable root
├── {iac_platform}/                      # e.g. "config0" or "iac-ci"
│   ├── bin/                             # Binary installs (terraform, tofu, etc.)
│   │   └── terraform
│   └── {stateful_id}/                   # Per-execution workspace
│       ├── run/                         # Extracted source files
│       │   └── {app_dir}/              # e.g. var/tmp/terraform
│       │       ├── main.tf
│       │       ├── variables.tf
│       │       └── build_env_vars.env.enc
│       ├── output/                      # Build outputs
│       │   └── terraform.{stateful_id}.tfplan
│       └── generated/                   # Generated artifacts
├── lambda/                              # HOME directory (Lambda only)
├── .env                                 # Decoded env vars
├── .ssm_value                           # Decoded SSM values
├── .netrc                               # Git credentials
└── cmd_output_*.log                     # Temporary command output
```

**Key change:** On CodeBuild, binaries currently install to `/usr/local/bin/`. The standard interface moves them to `/tmp/{iac_platform}/bin/` for consistency. The `$PATH` is extended to include this directory.

---

## 3. Implementation Plan

### Phase 1: Core Executor Module

Create a new module `src/iac_ci/executor/` with the standard execution engine.

**Files to create:**

```
src/iac_ci/executor/
├── __init__.py
├── buildspec.py          # Buildspec parser and validator
├── executor.py           # BuildExecutor - core execution engine
├── input_resolver.py     # SSM, Secrets Manager, S3 input resolution
├── shell_runner.py       # Shell command execution (replaces ShellOut + exec_log_s3.py)
├── phase_runner.py       # Phase orchestration (pre_build, build, post_build, finalize)
├── result.py             # Structured result object
└── logger.py             # Unified logger (works for both Lambda and CodeBuild)
```

**`buildspec.py` — Buildspec Parser:**
- Parse YAML or dict into a validated `BuildSpec` dataclass
- Validate phase names, on-failure values, required fields
- Support both the standard format and legacy format (for migration)

**`input_resolver.py` — Input Resolution:**
- `resolve_variables(spec)` → set plain env vars
- `resolve_ssm_params(spec)` → fetch SSM parameters via boto3, set in env
- `resolve_secrets(spec)` → fetch Secrets Manager values via boto3, set in env
- `resolve_s3_source(spec)` → download S3 zip, extract to target dir
- `resolve_env_files(run_dir)` → decode `.env.enc` files, parse, set in env
- All methods use boto3 (Python), not aws cli shell commands

**`shell_runner.py` — Shell Execution:**
- Replace the current dual `_exec_cmd` / `_exec_cmd2` with a single clean implementation
- `run_command(cmd, env, cwd, timeout)` → `(exitcode, stdout, stderr)`
- Uses `subprocess.Popen(cmd, shell=True, env=env, cwd=cwd)`
- Streams output to logger in real-time
- Supports named commands: `{"name": "terraform init", "cmd": "cd $DIR && terraform init"}`
- Timeout enforcement per command

**`phase_runner.py` — Phase Orchestration:**
- Runs phases in order: `pre_build` → `build` → `post_build` → `finalize`
- Respects `on-failure: ABORT` (stop) vs `on-failure: CONTINUE` (keep going)
- `finalize` phase always runs regardless of previous phase outcomes
- Collects per-phase results: `{phase, status, exitcode, failed_command, duration}`

**`executor.py` — BuildExecutor (main entry point):**
```python
class BuildExecutor:
    def __init__(self, buildspec, env_overrides=None, working_dir="/tmp"):
        ...

    def run(self) -> ExecutionResult:
        # 1. Resolve inputs
        self.input_resolver.resolve_all(self.buildspec)
        # 2. Run phases
        result = self.phase_runner.run_phases(self.buildspec.phases)
        # 3. Return structured result
        return result
```

### Phase 2: Platform Adapters

**`src/iac_ci/executor/adapters/lambda_adapter.py`:**
- Replaces `deployment/2-lambda-and-codebuild-executors/lambda/iac-ci-executors/main.py` + `main_tf.py` + `iac_ci/tf.py`
- Cleanup /tmp, set HOME, write helper scripts
- Deserialize buildspec from event payload
- Instantiate and run `BuildExecutor`
- Write results to S3

**`src/iac_ci/executor/adapters/codebuild_adapter.py`:**
- Option A: Render buildspec dict → YAML for CodeBuild-native execution
- Option B (recommended): Generate a minimal buildspec that runs `BuildExecutor` inside the Docker container
- Both options produce the same results

### Phase 3: Buildspec Generators

Refactor the current command generation code (`TFCmdOnAWS`, `Lambdabuild`, `Codebuild`) to produce standard buildspec dicts instead of platform-specific formats.

**`src/iac_ci/executor/generators/terraform.py`:**
```python
class TerraformBuildspecGenerator:
    def generate(self, method, binary, version, ...) -> dict:
        """Generate a standard buildspec for terraform operations."""
        return {
            "version": "1.0",
            "env": { ... },
            "phases": {
                "pre_build": {
                    "on-failure": "ABORT",
                    "commands": [
                        # install binary
                        # download source from S3
                        # load env files
                    ]
                },
                "build": {
                    "on-failure": "ABORT",
                    "commands": [
                        # terraform init, plan, apply/destroy
                    ]
                },
                "post_build": { ... },
                "finalize": {
                    "commands": [
                        # cleanup, upload state
                    ]
                }
            }
        }
```

This replaces:
- `Lambdabuild.get_cmds()` → which generates `{"prebuild": {"cmds": [...]}, "build": {"cmds": [...]}}`
- `Codebuild.get_buildspec()` → which generates a YAML string

### Phase 4: Wire Up Lambda and CodeBuild Triggering

Update the trigger classes (`TriggerLambdabuild`, `TriggerCodebuild`) to:
1. Use `TerraformBuildspecGenerator` to produce a standard buildspec
2. Pass it to the appropriate adapter
3. The adapter handles execution

### Phase 5: Non-Terraform Use Cases

The standard interface is generic. To run a Go binary, Python script, or any shell commands:

```yaml
version: "1.0"
env:
  variables:
    TMPDIR: /tmp
  s3:
    bucket: my-bucket
    key: builds/my-go-app.zip
    extract_to: /tmp/workspace

phases:
  pre_build:
    commands:
      - chmod +x /tmp/workspace/my-go-binary

  build:
    commands:
      - cd /tmp/workspace && ./my-go-binary --config config.yaml

  finalize:
    commands:
      - echo "Done"
```

Or a Python script:

```yaml
version: "1.0"
env:
  variables:
    TMPDIR: /tmp
  parameter-store:
    API_KEY: /myapp/api-key

phases:
  pre_build:
    commands:
      - pip install -r /tmp/workspace/requirements.txt

  build:
    commands:
      - python /tmp/workspace/run_migration.py

  finalize:
    commands:
      - echo "Migration complete"
```

---

## 4. Migration Strategy

### 4.1 Backward Compatibility

During migration, support both the legacy format and the new standard format:

```python
# In BuildExecutor.__init__:
if "prebuild" in spec:
    # Legacy Lambda format — convert to standard
    spec = convert_legacy_lambda_spec(spec)
elif "pre_build" in spec and isinstance(spec["pre_build"], str):
    # Legacy CodeBuild YAML — parse and convert
    spec = convert_legacy_codebuild_spec(spec)
```

### 4.2 Migration Order

1. **Create `executor` module** with `BuildExecutor`, `InputResolver`, `ShellRunner`, `PhaseRunner`
2. **Create `LambdaAdapter`** — wire up Lambda executor to use `BuildExecutor`
3. **Test Lambda path** — ensure parity with current behavior
4. **Create `CodeBuildAdapter`** (Option B) — minimal buildspec that runs `BuildExecutor`
5. **Test CodeBuild path** — ensure parity with current behavior
6. **Create `TerraformBuildspecGenerator`** — replace `TFCmdOnAWS` + `Lambdabuild.get_cmds()` + `Codebuild.get_buildspec()`
7. **Update triggers** — `TriggerLambdabuild` and `TriggerCodebuild` use new generators + adapters
8. **Remove legacy code** — delete `iac_ci/tf.py`, `exec_log_s3.py`, inline buildspec generation

### 4.3 What Stays the Same

- `TFAwsBaseBuildParams` — still provides the base parameter setup
- `TFAppHelper` — still provides directory layout and S3 file helpers
- `TFCmdOnAWS` — refactored but same terraform command generation logic
- S3 artifact structure (`{stateful_id}/cur/`, `{stateful_id}/applied/`)
- Execution tracking via S3 markers (`executions/{id}/initiated`, `done`, `result.json`)

---

## 5. CodeBuild Docker Container for Python Executor

For CodeBuild Option B (recommended), the Docker container needs Python and the executor package.

### 5.1 Approach

Use the existing `aws/codebuild/standard:7.0` image which already has Python 3.11+. The buildspec installs the executor:

```yaml
version: 0.2
env:
  variables:
    TMPDIR: /tmp
phases:
  install:
    commands:
      - pip install /tmp/iac-ci-executor.zip   # or from S3
  build:
    commands:
      - python -m iac_ci.executor --spec-b64 $BUILDSPEC_B64
```

### 5.2 Alternative: Custom Docker Image

Build a custom image with the executor pre-installed:

```dockerfile
FROM aws/codebuild/standard:7.0
RUN pip install iac-ci-executor
# Pre-install common tools
RUN pip install boto3 pyyaml
```

This reduces build startup time since the executor is already installed.

---

## 6. Summary of Key Design Decisions

1. **Python environment as the common runtime.** Both Lambda and CodeBuild run Python. The executor is a Python package.

2. **`/tmp` as the common writable root.** Lambda requires `/tmp`; CodeBuild can use anywhere but `/tmp` works. All paths are relative to `$TMPDIR=/tmp`.

3. **Buildspec dict as the universal contract.** One format, two renderers (direct execution on Lambda, YAML generation or direct execution on CodeBuild).

4. **boto3 for all AWS interactions.** No dependency on aws cli for input resolution. AWS cli may still be used in user commands (e.g., `aws s3 cp` in build phase).

5. **Four phases: pre_build, build, post_build, finalize.** The `finalize` phase always runs — this is new and addresses the current gap.

6. **`on-failure` per phase.** ABORT (stop, skip remaining phases except finalize) or CONTINUE (proceed to next phase).

7. **Binary installs to `/tmp/{platform}/bin/`** on both platforms, with `$PATH` extended. This replaces the current split of `/tmp/` (Lambda) vs `/usr/local/bin/` (CodeBuild).

8. **Structured results.** Every execution returns `{status, exitcode, phase_results[], logs, duration}` — same format from both platforms.
