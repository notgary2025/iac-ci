"""Terraform validate results formatting."""

from __future__ import annotations

from typing import Any

from src.common.serialization import b64_decode
from src.render.formatters.base import BaseFormatter


class TfValidateFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})

        validate_b64 = data.get("validate_text_b64", "")

        if status == "pass":
            header = "### 2\ufe0f\u20e3 Validate\n\u2705 **Configuration is valid**"
            if validate_b64:
                validate_text = b64_decode(validate_b64)
                body = self.collapsible(
                    "show details",
                    f"```\n{validate_text}\n```",
                )
                return f"{header}\n\n{body}"
            return header

        errors = data.get("errors", [])
        error_list = "\n".join(f"- {e}" for e in errors)
        details = f"{len(errors)} validation error(s)\n\n{error_list}"
        if validate_b64:
            validate_text = b64_decode(validate_b64)
            details += f"\n\n```\n{validate_text}\n```"
        body = self.collapsible("show details", details)
        return f"### 2\ufe0f\u20e3 Validate\n\u274c **Validation failed**\n\n{body}"
