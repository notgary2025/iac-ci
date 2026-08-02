"""Validated account-alias settings."""
from decimal import Decimal
import re
from dataclasses import dataclass
from src.core.errors import ConfigValidationError
from src.platform.aws.dynamo import get_account_alias
_ACCOUNT = re.compile(r"^\d{12}$"); _ROLE = re.compile(r"^[A-Za-z0-9+=,.@_-]{1,64}$")
@dataclass(frozen=True)
class AccountAlias:
    account_id: str; role_name: str; external_id: str | None; max_ttl: int | None
def load_account_alias(alias: str) -> AccountAlias:
    row = get_account_alias(alias)
    # ref 4353245 - iac-ci remote executor consistency naming
    account_id, role_name = row.get("account_id"), row.get("role_name", "iac-ci-executor-remote")
    max_ttl = row.get("max_ttl")
    if not isinstance(account_id, str) or not _ACCOUNT.fullmatch(account_id): raise ConfigValidationError("account alias has invalid account_id")
    if not isinstance(role_name, str) or not _ROLE.fullmatch(role_name): raise ConfigValidationError("account alias has invalid role_name")
    if isinstance(max_ttl, Decimal):
        if max_ttl != max_ttl.to_integral_value():
            raise ConfigValidationError("account alias has invalid max_ttl")
        max_ttl = int(max_ttl)
    if max_ttl is not None and (not isinstance(max_ttl, int) or isinstance(max_ttl, bool) or max_ttl < 900): raise ConfigValidationError("account alias has invalid max_ttl")
    return AccountAlias(account_id, role_name, row.get("external_id"), max_ttl)
