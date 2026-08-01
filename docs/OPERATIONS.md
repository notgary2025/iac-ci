# Operations

Use `just update` for a version update and `just teardown` for reverse-order teardown.
Rotate GitHub tokens and webhook secrets in SSM, update the references through `just
register-repo`, then recreate the webhook with `just create-webhook`. Review the
CloudWatch dashboard and alarm SNS topic for failed runs and webhook DLQ messages.
Raw Terraform commands are emergency fallback, not the canonical workflow.
