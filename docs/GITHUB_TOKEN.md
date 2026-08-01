# GitHub token

Store a minimally scoped GitHub token in SSM Parameter Store and register its path
with `just register-repo`. The token must be able to read PR metadata and create or
update issue comments. Do not place the token in repository configuration or shell
history. Raw Terraform is a fallback only; `just` recipes are canonical.
