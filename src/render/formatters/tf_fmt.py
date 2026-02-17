"""Terraform fmt results formatting."""

from __future__ import annotations

from typing import Any

from src.render.formatters.base import BaseFormatter


class TfFmtFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})
        icon = self.status_icon(status)

        if status == "pass":
            return f"{icon} **Format Check** — All files formatted correctly"

        files = data.get("files", [])
        file_list = "\n".join(f"- `{f}`" for f in files)
        return (
            f"{icon} **Format Check** — {len(files)} file(s) need formatting\n\n"
            f"{file_list}"
        )
