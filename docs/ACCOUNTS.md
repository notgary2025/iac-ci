# Target accounts

Deploy `infra/modules/target-connect` in each target account with the exact hub role
principal and a unique required external ID. Register the account alias using `just
register-account`; its account id, role name, optional external id, and optional TTL
are stored in the settings table. The target policy permits state/lock access and
read-only planning while explicitly denying mutations. Raw Terraform is fallback.
