"""Terraform plan diff formatting."""

from __future__ import annotations

from typing import Any

from src.common.serialization import b64_decode
from src.render.formatters.base import BaseFormatter


class TfPlanFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})

        add = data.get("add", 0)
        change = data.get("change", 0)
        destroy = data.get("destroy", 0)

        if status == "no_changes":
            plan_b64 = data.get("plan_text_b64", "")
            if plan_b64:
                plan_text = b64_decode(plan_b64)
                body = self.collapsible(
                    "show details",
                    f"```\n{plan_text}\n```",
                )
            else:
                body = self.collapsible(
                    "show details",
                    "No changes. Infrastructure is up-to-date.",
                )
            return f"### 3\ufe0f\u20e3 Plan\n`no changes`\n\n{body}"

        if status == "error":
            return (
                "### 3\ufe0f\u20e3 Plan\n"
                "`error`"
            )

        # Build plan summary
        summary = (
            "\n**\U0001f4ca Plan Summary:**\n"
            f"- \U0001f7e2 **{add} to add**\n"
            f"- \U0001f7e0 **{change} to change**\n"
            f"- \U0001f534 **{destroy} to destroy**"
        )

        # Decode plan text for collapsible diff
        plan_b64 = data.get("plan_text_b64", "")
        if plan_b64:
            plan_text = b64_decode(plan_b64)
            body = self.collapsible(
                "show details",
                f"```diff\n{plan_text}\n```\n{summary}",
            )
            return f"### 3\ufe0f\u20e3 Plan\n\n{body}"

        # No plan text, just show summary
        body = self.collapsible("show details", summary)
        return f"### 3\ufe0f\u20e3 Plan\n\n{body}"
