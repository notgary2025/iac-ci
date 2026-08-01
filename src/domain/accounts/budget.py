"""Execution and role-credential budget calculations."""
from src.core.errors import BudgetUnmintableError
def compute_budget(dispatch: int, queue_estimate: int, install: int, commands: int, upload: int, finalize: int) -> int:
    values = (dispatch, queue_estimate, install, commands, upload, finalize)
    if any(value < 0 for value in values): raise ValueError("budget components must be non-negative")
    return sum(values)
def compute_ttl(budget: int, role_max: int) -> int:
    ceiling = min(role_max, 3600)
    if budget > ceiling: raise BudgetUnmintableError("execution budget exceeds role credential horizon")
    return max(900, budget)
