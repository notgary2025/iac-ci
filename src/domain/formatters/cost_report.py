"""AWS Cost Explorer results formatting."""

from __future__ import annotations

from typing import Any

from src.domain.formatters.base import BaseFormatter


class CostReportFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})
        icon = self.status_icon(status)

        if status == "error":
            return f"{icon} **Cost Report** — Error fetching costs"

        total = data.get("total", "N/A")
        period = data.get("period", "")
        delta_day = data.get("delta_day", "")
        delta_week = data.get("delta_week", "")

        header = f"{icon} **Cost Report** — ${total} ({period})"
        lines = [header, ""]

        if delta_day:
            lines.append(f"- Day-over-day: {delta_day}")
        if delta_week:
            lines.append(f"- Week-over-week: {delta_week}")

        # Service breakdown table
        by_service = data.get("by_service", {})
        if by_service:
            lines.append("")
            lines.append("| Service | Cost |")
            lines.append("| --- | --- |")
            for svc, cost in sorted(by_service.items(), key=lambda x: -float(x[1])):
                lines.append(f"| {svc} | ${cost} |")

        return "\n".join(lines)
