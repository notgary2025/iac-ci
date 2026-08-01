"""Pure markdown rendering for bounded execution artifacts."""
from __future__ import annotations

import json
import re
from typing import Any


def section(title: str, text: str, language: str = "") -> str:
    body = f"```{language}\n{text}\n```" if text else "No artifact was produced."
    return f"### {title}\n<details>\n<summary>show details</summary>\n\n{body}\n</details>"


def plan(text: str) -> str:
    matches = re.search(r"(\d+) to add, (\d+) to change, (\d+) to destroy", text)
    summary = "Plan summary unavailable."
    if matches:
        add, change, destroy = matches.groups()
        summary = f"📊 Plan Summary: {add} to add, {change} to change, {destroy} to destroy"
    return section("3️⃣ Plan", f"{summary}\n\n{text}", "diff")


def tfsec(text: str) -> str:
    try:
        findings = json.loads(text).get("results", [])
        counts: dict[str, int] = {}
        for finding in findings:
            severity = finding.get("severity", "UNKNOWN")
            counts[severity] = counts.get(severity, 0) + 1
        headline = ", ".join(f"{count} {severity}" for severity, count in sorted(counts.items())) or "No issues"
    except json.JSONDecodeError:
        headline = "Scan output was not valid JSON"
    return section("4️⃣ Security Scan", f"{headline}\n\n{text}", "json")


def infracost(text: str) -> str:
    try:
        data = json.loads(text)
        total = data.get("totalMonthlyCost")
        diff = data.get("diffTotalMonthlyCost")
        headline = f"Monthly cost: ${total}/mo" if total is not None else "Monthly cost unavailable"
        if diff is not None:
            headline += f" (change: ${diff}/mo)"
    except json.JSONDecodeError:
        headline = "Cost output was not valid JSON"
    return section("5️⃣ Cost Analysis", f"{headline}\n\n{text}", "json")


def folder_comment(folder: str, outcome: dict[str, Any], artifacts: dict[str, str]) -> str:
    if outcome.get("status") == "infrastructure_error":
        return f"## IaC CI: `{folder}`\n\n❌ Infrastructure error: {outcome.get('error', 'unknown error')}"
    parts = [f"## IaC CI: `{folder}`", section("1️⃣ Initialize", artifacts.get("init.txt", "")), section("2️⃣ Validate", artifacts.get("validate.txt", "")), plan(artifacts.get("plan.txt", "")), tfsec(artifacts.get("tfsec.json", "")), infracost(artifacts.get("infracost.json", ""))]
    return "\n\n".join(parts)


def summary(outcomes: list[dict[str, Any]]) -> str:
    rows = ["## IaC CI Summary", "| Folder | Drift Check | Security | Cost |", "| --- | --- | --- | --- |"]
    for outcome in outcomes:
        status = outcome.get("status", "unknown")
        rows.append(f"| {outcome.get('folder', 'unknown')} | {status} | {status} | {status} |")
    return "\n".join(rows)
