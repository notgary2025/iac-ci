"""Multi-folder summary table formatting."""

from __future__ import annotations

from typing import Any

from src.domain.formatters.base import BaseFormatter


class SummaryFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        """Format a multi-folder summary.

        event_data should have:
            orders: [{order_name, status, add, change, destroy}, ...]
            action: str
        """
        orders = event_data.get("orders", [])
        action = event_data.get("action", "plan")

        if not orders:
            return "No orders to summarize."

        lines = [
            f"## {action.capitalize()} Summary",
            "",
            "| Folder | Status | +Add | ~Change | -Destroy |",
            "| --- | --- | --- | --- | --- |",
        ]

        total_add = 0
        total_change = 0
        total_destroy = 0

        for o in orders:
            name = o.get("order_name", "?")
            status = o.get("status", "unknown")
            icon = self.status_icon(status)
            add = o.get("add", 0)
            change = o.get("change", 0)
            destroy = o.get("destroy", 0)
            total_add += add
            total_change += change
            total_destroy += destroy
            lines.append(
                f"| `{name}` | {icon} {status} | {add} | {change} | {destroy} |"
            )

        lines.append(
            f"| **Total** | | **{total_add}** | **{total_change}** | **{total_destroy}** |"
        )

        return "\n".join(lines)
