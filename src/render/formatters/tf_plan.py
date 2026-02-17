"""Terraform plan diff formatting."""

from __future__ import annotations

from typing import Any

from src.common.serialization import b64_decode
from src.render.formatters.base import BaseFormatter


class TfPlanFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})

        icon = self.status_icon(status)
        add = data.get("add", 0)
        change = data.get("change", 0)
        destroy = data.get("destroy", 0)

        header = f"{icon} **Terraform Plan** — {add} to add, {change} to change, {destroy} to destroy"

        if status == "no_changes":
            return f"{icon} **Terraform Plan** — No changes detected"

        if status == "error":
            return f"{icon} **Terraform Plan** — Error running plan"

        # Decode plan text for collapsible diff
        plan_b64 = data.get("plan_text_b64", "")
        if plan_b64:
            plan_text = b64_decode(plan_b64)
            diff = self.collapsible(
                "Show plan output",
                f"```hcl\n{plan_text}\n```",
            )
            return f"{header}\n\n{diff}"

        return header
