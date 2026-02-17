# iac-ci Installation Guide

> **GitHub Action `workflow_dispatch` → Terraform → AWS**

---

## How It Works

```mermaid
flowchart LR
    Fork["1. Fork Repo<br><i>Fork iac-ci repo<br>Add AWS credentials<br>to repo settings</i>"]
    GHA["2. GitHub Actions<br><i>workflow_dispatch trigger<br>Terraform + Docker<br>fully automated</i>"]
    AWS["3. Your AWS Account<br><i>S3 state bucket + ECR<br>DynamoDB + 11 Lambdas<br>Step Function + APIGW</i>"]

    Fork -- "create branch,<br>run workflow" --> GHA
    GHA -- "deploys to<br>your account" --> AWS

    style Fork fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style GHA fill:#3d1f00,stroke:#f97316,color:#e2e8f0
    style AWS fill:#003d2b,stroke:#10b981,color:#e2e8f0
```

**Key properties:**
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

    style S1 fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style S2 fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style S3 fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style S4 fill:#0a3544,stroke:#06b6d4,color:#e2e8f0
    style S5 fill:#0a3544,stroke:#06b6d4,color:#e2e8f0
    style S6 fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style S7 fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style S8 fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style S9 fill:#3d1f00,stroke:#f97316,color:#e2e8f0
    style S10 fill:#003d2b,stroke:#10b981,color:#e2e8f0
    style S11 fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style S12 fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
```

---

## AWS Resources Created

```mermaid
graph TB
    subgraph Storage
        S3["S3 State Bucket<br><i>terraform.tfstate + archive</i><br>versioned, AES256 encrypted"]
        ECR["ECR Repository<br><i>Lambda Docker image</i><br>scan on push, keep 10"]
        Settings["DynamoDB Settings<br><i>PK: trigger_id</i><br>per-repo config"]
        Confirm["DynamoDB Confirmations<br><i>PK: confirmation_id</i><br>TTL auto-cleanup"]
    end

    subgraph Compute
        Lambdas["11 Lambda Functions<br><i>single ECR image</i><br>different handlers"]
        SFN["Step Function<br><i>PR command routing</i><br>confirmation + polling"]
    end

    subgraph Ingress
        APIGW["API Gateway<br><i>POST /webhook/{trigger_id}</i><br>HTTP API, auto-deploy"]
    end

    subgraph Security
        IAM["2 IAM Roles<br><i>iac-ci-lambda-role</i><br><i>iac-ci-stepfunction-role</i>"]
    end

    APIGW --> Lambdas
    Lambdas --> SFN
    Lambdas --> Settings
    Lambdas --> Confirm

    style S3 fill:#003d2b,stroke:#10b981,color:#e2e8f0
    style ECR fill:#0a3544,stroke:#06b6d4,color:#e2e8f0
    style Settings fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style Confirm fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style Lambdas fill:#3d1f00,stroke:#f97316,color:#e2e8f0
    style SFN fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style APIGW fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style IAM fill:#3d2b00,stroke:#eab308,color:#e2e8f0
```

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
