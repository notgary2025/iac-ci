"""Drift detection formatting."""

from __future__ import annotations

from typing import Any

from src.common.serialization import b64_decode
from src.render.formatters.base import BaseFormatter


class DriftFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})
        icon = self.status_icon(status)

        if status == "no_drift":
            return f"{icon} **Drift Detection** — No drift detected"

        if status == "drift":
            header = f"{icon} **Drift Detection** — Drift detected!"
            plan_b64 = data.get("plan_text_b64", "")
            if plan_b64:
                plan_text = b64_decode(plan_b64)
                body = self.collapsible(
                    "Show drift details",
                    f"```hcl\n{plan_text}\n```",
                )
                return f"{header}\n\n{body}"
            return header

        return f"{icon} **Drift Detection** — Error"
