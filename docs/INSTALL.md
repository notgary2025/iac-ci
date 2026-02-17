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
│  Add AWS creds      │ run     │  Terraform + Docker  │  your   │  DynamoDB + 11 Lambdas  │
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
2. In your fork, go to **Settings → Secrets and variables → Actions** and add your onboarding credentials (see [Credentials for Onboarding](#credentials-for-onboarding) below)
3. Create a branch for the install:
   ```bash
   git checkout -b <your-username>/install
   ```
4. Go to **Actions** tab → select **"Install iac-ci"** → choose your branch → fill in inputs → **Run workflow**

---

## Workflow Steps

File: `.github/workflows/install.yml`

```mermaid
flowchart TD
    subgraph SETUP["Setup"]
        S1["1. Checkout repo"] --> S2["2. Configure AWS creds"] --> S3["3. Setup Terraform"]
    end
    subgraph BOOTSTRAP["Bootstrap"]
        S4["4. Determine bucket name"] --> S5["5. Create S3 state bucket"]
    end
    subgraph ECR["ECR"]
        S6["6. Generate backend.tf"] --> S7["7. Terraform init"] --> S8["8. Targeted ECR apply"]
    end
    subgraph DOCKER["Docker"]
        S9["9. Build + push image to ECR"]
    end
    subgraph DEPLOY["Deploy"]
        S10["10. Full terraform apply"]
    end
    subgraph FINALIZE["Finalize"]
        S11["11. Archive TF code to S3"] --> S12["12. Print summary"]
    end
    SETUP --> BOOTSTRAP --> ECR --> DOCKER --> DEPLOY --> FINALIZE
```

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

| Function | Purpose |
|----------|---------|
| `trigger-stepf` | Webhook receiver, starts Step Function |
| `parse-command` | Parse PR comment into action + folders |
| `post-confirmation` | Post apply/destroy confirmation prompt |
| `check-confirmation` | Check if user confirmed |
| `confirmation-expired` | Update PR comment on expiry |
| `validate-and-build` | Clone, validate, build payload |
| `build-cost-query` | Build AWS Cost Explorer query |
| `submit-to-engine` | POST job payload to engine API |
| `poll-done` | Check S3 done endpoint |
| `render-pr` | Format + post PR comment |
| `render-timeout` | Post timeout failure comment |

---

## Workflow Inputs

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `aws_region` | **yes** | `us-east-1` | AWS region to deploy into |
| `state_bucket_name` | no | `iac-ci-state-{random5}` | S3 bucket for Terraform state (auto-generated if empty) |

### Credentials for Onboarding

These are GitHub Actions repository secrets used **only** during the one-time install workflow. They are **not** stored in SSM Parameter Store or Secrets Manager — they exist solely as GitHub repo secrets to give the workflow access to your AWS account during setup.

| Repository Secret | Purpose |
|-------------------|---------|
| `AWS_ACCESS_KEY_ID` | IAM access key for deployment |
| `AWS_SECRET_ACCESS_KEY` | IAM secret key for deployment |

> **Recommended:** After installation completes, disable or deactivate these IAM credentials. They are not needed for day-to-day operation — only for the initial install (and any future re-deploys).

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
