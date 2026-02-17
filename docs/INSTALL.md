# iac-ci Installation Guide

> **GitHub Action `workflow_dispatch` → Terraform → AWS**

---

## How It Works

```
┌─────────────────────┐         ┌─────────────────────┐         ┌─────────────────────────┐
│                     │         │                     │         │                         │
│    1. Fork Repo     │────────▸│  2. GitHub Actions   │────────▸│   3. Your AWS Account   │
│                     │ create  │                     │ deploys │                         │
│  Fork iac-ci repo   │ branch, │  workflow_dispatch   │  to     │  S3 state bucket + ECR  │
│  Add AWS secrets    │ run     │  Terraform + Docker  │  your   │  DynamoDB + 11 Lambdas  │
│  to repo settings   │ workflow│  fully automated     │ account │  Step Function + APIGW  │
│                     │         │                     │         │                         │
└─────────────────────┘         └─────────────────────┘         └─────────────────────────┘
      You do this                   Fully automated                 Your infrastructure
```

- Manual trigger only — never runs automatically on push or PR
- You control the AWS account, region, and bucket name
- Terraform state + code archived in S3 for teardown

---

## Prerequisites

1. **Fork** the `config0-hub/iac-ci` repository
2. In your fork, go to **Settings → Secrets and variables → Actions** and add:
   - `AWS_ACCESS_KEY_ID` — IAM access key with permissions to create the resources below
   - `AWS_SECRET_ACCESS_KEY` — corresponding secret key
3. Create a branch for the install:
   ```bash
   git checkout -b <your-username>/install
   ```
4. Go to **Actions** tab → select **"Install iac-ci"** → choose your branch → fill in inputs → **Run workflow**

---

## Workflow Steps

File: `.github/workflows/install.yml`

### Setup

| Step | Name | Description |
|------|------|-------------|
| 1 | Checkout repository | `actions/checkout@v4` — pulls your fork at the selected branch |
| 2 | Configure AWS credentials | `aws-actions/configure-aws-credentials@v4` — uses your repo secrets |
| 3 | Setup Terraform | `hashicorp/setup-terraform@v3` — installs Terraform 1.9.0 |

### Bootstrap

| Step | Name | Description |
|------|------|-------------|
| 4 | Determine bucket name | If not provided, auto-generates: `iac-ci-state-{random5}` |
| 5 | Create S3 state bucket | `terraform apply` in `infra/bootstrap/` — versioning + encryption + public access blocked. **Local state** (ephemeral on runner). |

### ECR

| Step | Name | Description |
|------|------|-------------|
| 6 | Generate backend.tf | `scripts/generate_backend.sh` writes S3 backend config pointing to state bucket |
| 7 | Terraform init (deploy) | Initialize `infra/deploy/` with S3 **remote backend** |
| 8 | Targeted ECR apply | `terraform apply -target=module.ecr` — creates ECR repository before Docker image can be pushed |

### Docker

| Step | Name | Description |
|------|------|-------------|
| 9 | Build + push Docker image | Login to ECR, `docker build` from `docker/Dockerfile`, push with `:$GITHUB_SHA` and `:latest` tags |

### Deploy

| Step | Name | Description |
|------|------|-------------|
| 10 | Full terraform apply | Creates all remaining resources: DynamoDB tables, 11 Lambda functions, Step Function, API Gateway, IAM roles |

### Finalize

| Step | Name | Description |
|------|------|-------------|
| 11 | Archive terraform code to S3 | Zips `infra/bootstrap/` + `infra/deploy/` (with generated `backend.tf`) and uploads to `s3://<bucket>/archive/` |
| 12 | Print summary | Outputs: webhook URL, state bucket name, ECR repo URL, next steps (`register_repo.sh`) |

---

## AWS Resources Created

| Service | Resource | Details |
|---------|----------|---------|
| **S3** | State Bucket | `terraform.tfstate` + terraform code archive. Versioned, AES256 encrypted, public access blocked. |
| **ECR** | Container Registry | Lambda Docker image. Scan on push enabled. Lifecycle: keep 10 images. |
| **DynamoDB** | Settings Table | Per-repo configuration. PK: `trigger_id`. PAY_PER_REQUEST. |
| **DynamoDB** | Confirmations Table | Apply/destroy confirmations. PK: `confirmation_id`. TTL auto-cleanup. |
| **Step Functions** | State Machine | PR command routing, confirmation flow, poll-for-done loop. 13 states. |
| **API Gateway** | HTTP API | `POST /webhook/{trigger_id}`. Routes to `trigger-stepf` Lambda. Auto-deploy stage. |
| **IAM** | 2 Roles | `iac-ci-lambda-role` (11 functions), `iac-ci-stepfunction-role`. Scoped per service. |

### Lambda Functions (x11)

All deployed from the same ECR image with different handlers.

| Function | Handler | Description |
|----------|---------|-------------|
| `trigger-stepf` | `src.webhook.handler.handler` | Webhook receiver, starts Step Function |
| `parse-command` | `src.command.handler.handler` | Parse PR comment into action + folders |
| `post-confirmation` | `src.confirmation.post_handler.handler` | Post apply/destroy confirmation prompt |
| `check-confirmation` | `src.confirmation.check_handler.handler` | Check if user confirmed |
| `confirmation-expired` | `src.confirmation.expired_handler.handler` | Update PR comment on expiry |
| `validate-and-build` | `src.package.handler.handler` | Clone, validate, build payload (512MB) |
| `build-cost-query` | `src.package.handler.handler` | Build AWS Cost Explorer query |
| `submit-to-engine` | `src.submit.handler.handler` | POST job payload to engine API |
| `poll-done` | `src.poll.handler.handler` | Check S3 done endpoint |
| `render-pr` | `src.render.handler.handler` | Read order_events, format + post PR comment |
| `render-timeout` | `src.render.timeout_handler.handler` | Post timeout failure comment |

---

## Terraform Module Structure

Single root module — no multi-stage sequencing required.

```
infra/deploy/                        # single root module
  main.tf                            # provider + module calls
  variables.tf                       # project_name, image_tag, region
  outputs.tf                         # webhook_url, ecr_repo_url
  versions.tf                        # terraform >= 1.5, aws >= 5.0
  backend.tf                         # generated at deploy time

  modules/ecr/                       # ECR repository
    main.tf, variables.tf, outputs.tf

  modules/iac_ci/                    # all iac-ci resources
    main.tf                          # constructed ARN locals
    dynamodb.tf                      # settings + confirmations
    lambdas.tf                       # 11 functions (for_each)
    step_function.tf                 # state machine
    api_gateway.tf                   # HTTP API
    iam.tf                           # roles + policies
    variables.tf, outputs.tf
```

> **Circular dependency solved:** Lambdas need the Step Function ARN (env var + IAM policy) and the Step Function needs Lambda ARNs (state machine definition + IAM policy). Both are constructed from predictable naming patterns (`arn:aws:states:$region:$account:stateMachine:$name`) so neither Terraform resource depends on the other's attributes. No cycle.

---

## Workflow Inputs

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `aws_region` | **yes** | `us-east-1` | AWS region to deploy into |
| `state_bucket_name` | no | `iac-ci-state-{random5}` | S3 bucket for Terraform state (auto-generated if empty) |
| `project_name` | no | `iac-ci` | Project name prefix for all resources |

### Secrets

| Secret | Purpose |
|--------|---------|
| `AWS_ACCESS_KEY_ID` | IAM access key for deployment |
| `AWS_SECRET_ACCESS_KEY` | IAM secret key for deployment |

---

## S3 State Bucket Layout

```
s3://iac-ci-state-{xxxxx}/
  deploy/
    terraform.tfstate              # all resources
  archive/
    iac-ci-{sha}.zip               # terraform code snapshot
```

---

## Teardown

1. **Download the terraform archive from S3:**
   ```bash
   aws s3 cp s3://<bucket>/archive/iac-ci-<sha>.zip .
   unzip iac-ci-<sha>.zip
   ```

2. **Destroy all managed resources:**
   ```bash
   cd infra/deploy
   terraform init
   terraform destroy -auto-approve
   ```

3. **Delete the state bucket** (only unmanaged resource):
   ```bash
   aws s3 rb s3://<bucket> --force
   ```
