"""Infracost cost estimate formatting."""

from __future__ import annotations

from typing import Any

from src.render.formatters.base import BaseFormatter


class InfracostFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})
        icon = self.status_icon(status)

        if status == "error":
            return f"{icon} **Cost Estimate** — Error running infracost"

        monthly_cost = data.get("monthly_cost", "N/A")
        header = f"{icon} **Cost Estimate** — ${monthly_cost}/mo"

        diff_b64 = data.get("diff_b64", "")
        if diff_b64:
            from src.common.serialization import b64_decode
            diff_text = b64_decode(diff_b64)
            body = self.collapsible(
                "Show cost breakdown",
                f"```\n{diff_text}\n```",
            )
            return f"{header}\n\n{body}"

        return header
