"""Infracost cost estimate formatting."""

from __future__ import annotations

from typing import Any

from src.common.serialization import b64_decode
from src.render.formatters.base import BaseFormatter


class InfracostFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})

        if status == "error":
            return "### 5\ufe0f\u20e3 Cost Analysis\n\u274c **Error**"

        monthly_cost = data.get("monthly_cost", "N/A")

        # Raw infracost output (preferred), legacy diff, or plain summary
        infracost_text_b64 = data.get("infracost_text_b64")
        diff_b64 = data.get("diff_b64", "")

        if infracost_text_b64:
            raw_text = b64_decode(infracost_text_b64)
            body = self.collapsible(
                "show details",
                f"```\n{raw_text}\n```",
            )
            return f"### 5\ufe0f\u20e3 Cost Analysis\n\U0001f4b0 **${monthly_cost}/mo**\n\n{body}"

        if diff_b64:
            diff_text = b64_decode(diff_b64)
            body = self.collapsible(
                "show details",
                f"```\n{diff_text}\n```",
            )
            return f"### 5\ufe0f\u20e3 Cost Analysis\n\U0001f4b0 **${monthly_cost}/mo**\n\n{body}"

        return f"### 5\ufe0f\u20e3 Cost Analysis\n\U0001f4b0 **${monthly_cost}/mo**"
