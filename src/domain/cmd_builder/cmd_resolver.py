"""Safe command resolver registry.

This phase intentionally exposes no mutation command.  Retained apply and
destroy functions fail permanently for direct callers as well.
"""
from dataclasses import dataclass
from src.core.errors import ActionDisabledError
from src.core.models import FolderConfig

@dataclass(frozen=True)
class ResolvedOrder:
    cmds: list[str]
    timeout: int
    execution_target: str
    verb: str
    extra_flags: tuple[str, ...] = ()
    normalize_drift: bool = False

def _safe(verb: str, config: FolderConfig, *, normalize_drift: bool = False) -> ResolvedOrder:
    return ResolvedOrder(["bash ./iac_ci_run.sh"], config.timeout, config.execution_target, verb, config.extra_flags, normalize_drift)

def resolve_plan(config: FolderConfig) -> ResolvedOrder: return _safe("plan", config)
def resolve_drift(config: FolderConfig) -> ResolvedOrder: return _safe("drift", config, normalize_drift=True)
def resolve_validate(config: FolderConfig) -> ResolvedOrder: return _safe("validate", config)
def resolve_report(config: FolderConfig) -> ResolvedOrder: return _safe("report", config)
def resolve_apply(config: FolderConfig) -> ResolvedOrder: raise ActionDisabledError("apply is permanently disabled")
def resolve_destroy(config: FolderConfig) -> ResolvedOrder: raise ActionDisabledError("destroy is permanently disabled")

RESOLVERS = {"plan": resolve_plan, "drift": resolve_drift, "validate": resolve_validate, "report": resolve_report}

def resolve_commands(action: str, folder_config: FolderConfig) -> ResolvedOrder:
    if action in {"apply", "destroy"}:
        return (resolve_apply if action == "apply" else resolve_destroy)(folder_config)
    try:
        return RESOLVERS[action](folder_config)
    except KeyError as error:
        raise KeyError(f"No resolver for action: {action!r}") from error
