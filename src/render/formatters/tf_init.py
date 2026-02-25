"""Terraform init results formatting."""

from __future__ import annotations

from typing import Any

from src.common.serialization import b64_decode
from src.render.formatters.base import BaseFormatter


class TfInitFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})

        init_b64 = data.get("init_text_b64", "")
        if init_b64:
            init_text = b64_decode(init_b64)
            body = self.collapsible(
                "show details",
                f"```\n{init_text}\n```",
            )
        else:
            body = "`pass`" if status == "pass" else "`fail`"

        icon = "\u2705" if status == "pass" else "\u274c"
        return f"### 1\ufe0f\u20e3 Initialize\n{icon} **{status.capitalize()}**\n\n{body}" if init_b64 else f"### 1\ufe0f\u20e3 Initialize\n{icon} **{status.capitalize()}**"
