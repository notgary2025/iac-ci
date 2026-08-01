# GitHub webhook

Store the webhook HMAC secret in SSM, then use `just create-webhook` (which invokes
`scripts/create_webhook.sh`) with SSM paths for both secret and GitHub token. The
endpoint is the deploy output plus `/webhook/<trigger-id>`. Events are restricted to
PR/comment activity and webhook signatures are verified. Raw Terraform is fallback;
the `just` recipe is canonical.
