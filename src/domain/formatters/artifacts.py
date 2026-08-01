"""Pure markdown rendering for bounded execution artifacts."""
from __future__ import annotations

import json
import re
from typing import Any


def section(title: str, text: str, language: str = "") -> str:
    body = f"```{language}\n{text}\n```" if text else "No artifact was produced."
    return f"### {title}\n<details>\n<summary>show details</summary>\n\n{body}\n</details>"


def initialize(text: str) -> str:
    return section("1️⃣ Initialize", _decorate_init(text))


def validate(text: str) -> str:
    clean = _strip_ansi(text)
    heading = "✅ **Configuration is valid**" if "success!" in clean.lower() or "configuration is valid" in clean.lower() else "❌ **Validation failed**"
    return f"### 2️⃣ Validate\n{heading}\n\n" + section("Details", clean)


def _decorate_init(text: str) -> str:
    result = []
    for line in _strip_ansi(text).splitlines():
        if "Initializing the backend" in line:
            result.append("🔧 " + line)
        elif "Initializing provider plugins" in line:
            result.append("🔌 " + line)
        elif "- Installing" in line or "- Using" in line:
            result.append("📦 " + line.strip("- "))
        elif "successfully initialized" in line.lower():
            result.append("✅ " + line)
        else:
            result.append(line)
    return "\n".join(result)


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])", "", text)


def plan(text: str) -> str:
    text = _strip_ansi(text)
    matches = re.search(r"Plan:\s*(\d+) to add, (\d+) to change, (\d+) to destroy", text)
    summary = "Plan summary unavailable."
    if matches:
        add, change, destroy = matches.groups()
        summary = f"📊 Plan Summary: {add} to add, {change} to change, {destroy} to destroy"
    highlighted = "\n".join(("+ 🟢 " + line if line.strip().startswith("+ resource") else "- 🔴 " + line if line.strip().startswith("- resource") else "! 🟠 " + line if line.strip().startswith(("~ resource", "# resource")) else line) for line in text.splitlines())
    return section("3️⃣ Plan", f"{summary}\n\n{highlighted}", "diff")


def tfsec(text: str) -> str:
    try:
        payload = json.loads(text)
        findings = payload.get("results", payload.get("findings", []))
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
    if outcome.get("credential_expired"):
        return f"## IaC CI: `{folder}`\n\n❌ Credentials expired while the folder run was executing."
    if outcome.get("succeeded") is False or outcome.get("status") == "failed":
        return f"## IaC CI: `{folder}`\n\n❌ Folder execution failed: {outcome.get('error', 'unknown error')}"
    parts = [f"## IaC CI: `{folder}`", initialize(artifacts.get("init.txt", "")), validate(artifacts.get("validate.txt", "")), plan(artifacts.get("plan.txt", "")), tfsec(artifacts.get("tfsec.json", "")), infracost(artifacts.get("infracost.json", ""))]
    return "\n\n".join(parts)


def summary(outcomes: list[dict[str, Any]]) -> str:
    rows = ["## IaC CI Summary", "| Folder | Drift Check | Security | Cost |", "| --- | --- | --- | --- |"]
    for outcome in outcomes:
        status = outcome.get("status", "succeeded" if outcome.get("succeeded") else "unknown")
        drift = "drift detected" if status == "drift" else ("failed" if status in {"failed", "infrastructure_error"} else "clear")
        security = outcome.get("security", "not run" if status in {"failed", "infrastructure_error"} else "clear")
        cost = outcome.get("cost", "n/a" if status in {"failed", "infrastructure_error"} else "available")
        rows.append(f"| {outcome.get('folder', 'unknown')} | {drift} | {security} | {cost} |")
    return "\n".join(rows)
