"""Terraform fmt results formatting."""

from __future__ import annotations

from typing import Any

from src.render.formatters.base import BaseFormatter


class TfFmtFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})

        if status == "pass":
            return "### 1\ufe0f\u20e3 Format Check\n`pass`"

        files = data.get("files", [])
        file_list = "\n".join(f"- `{f}`" for f in files)
        body = self.collapsible(
            "show details",
            f"{len(files)} file(s) need formatting\n\n{file_list}",
        )
        return f"### 1\ufe0f\u20e3 Format Check\n`fail`\n\n{body}"
