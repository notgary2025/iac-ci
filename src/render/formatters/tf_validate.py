"""Terraform validate results formatting."""

from __future__ import annotations

from typing import Any

from src.render.formatters.base import BaseFormatter


class TfValidateFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})
        icon = self.status_icon(status)

        if status == "pass":
            return f"{icon} **Validation** — Configuration is valid"

        errors = data.get("errors", [])
        error_list = "\n".join(f"- {e}" for e in errors)
        body = self.collapsible(
            f"Show {len(errors)} validation error(s)",
            error_list,
        )
        return f"{icon} **Validation** — {len(errors)} error(s)\n\n{body}"
