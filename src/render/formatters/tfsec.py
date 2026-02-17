"""tfsec security scan formatting."""

from __future__ import annotations

from typing import Any

from src.render.formatters.base import BaseFormatter


class TfsecFormatter(BaseFormatter):
    def format(self, event_data: dict[str, Any]) -> str:
        status = event_data.get("status", "error")
        data = event_data.get("data", {})
        icon = self.status_icon(status)

        if status == "pass":
            return f"{icon} **Security Scan** — No issues found"

        findings = data.get("findings", [])
        severity_counts = data.get("severity_counts", {})

        # Summary line
        parts = []
        for sev in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
            count = severity_counts.get(sev, 0)
            if count:
                parts.append(f"{count} {sev}")
        summary = ", ".join(parts) if parts else f"{len(findings)} issue(s)"
        header = f"{icon} **Security Scan** — {summary}"

        if not findings:
            return header

        # Build findings table
        rows = ["| Severity | Rule | Description | Location |", "| --- | --- | --- | --- |"]
        for f in findings:
            rows.append(
                f"| {f.get('severity', '?')} "
                f"| {f.get('rule_id', '?')} "
                f"| {f.get('description', '')[:80]} "
                f"| `{f.get('location', '?')}` |"
            )
        table = "\n".join(rows)
        body = self.collapsible(f"Show {len(findings)} finding(s)", table)
        return f"{header}\n\n{body}"
