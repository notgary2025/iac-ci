"""tfsec security scan formatting."""

from __future__ import annotations

from typing import Any

from src.common.serialization import b64_decode
from src.render.formatters.base import BaseFormatter

_SEVERITY_ICONS = {
    "CRITICAL": "\U0001f534",
    "HIGH": "\U0001f534",
    "MEDIUM": "\U0001f7e0",
    "LOW": "\U0001f7e1",
}


class TfsecFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})

        if status == "pass":
            return "### 4\ufe0f\u20e3 Security Scan\n\u2705 **No issues found**"

        findings = data.get("findings", [])
        severity_counts = data.get("severity_counts", {})

        # Summary line with emoji icons
        parts = []
        for sev in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
            count = severity_counts.get(sev, 0)
            if count:
                icon = _SEVERITY_ICONS[sev]
                parts.append(f"{icon} {count} {sev}")
        summary = ", ".join(parts) if parts else f"{len(findings)} issue(s)"

        # Raw tfsec output (preferred) or findings table
        tfsec_text_b64 = data.get("tfsec_text_b64")
        if tfsec_text_b64:
            raw_text = b64_decode(tfsec_text_b64)
            body = self.collapsible(
                "show details",
                f"```\n{raw_text}\n```",
            )
        elif findings:
            rows = ["| Severity | Rule | Description | Location |", "| --- | --- | --- | --- |"]
            for f in findings:
                rows.append(
                    f"| {f.get('severity', '?')} "
                    f"| {f.get('rule_id', '?')} "
                    f"| {f.get('description', '')[:80]} "
                    f"| `{f.get('location', '?')}` |"
                )
            table = "\n".join(rows)
            body = self.collapsible("show details", table)
        else:
            return f"### 4\ufe0f\u20e3 Security Scan\n{summary}"

        return f"### 4\ufe0f\u20e3 Security Scan\n{summary}\n\n{body}"
