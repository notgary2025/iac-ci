"""Lambda handler: iac-ci-render-pr

Read order_events from the engine, format IaC-specific PR comment, post/update.
"""

from __future__ import annotations

from typing import Any

from src.common.github import GitHubClient, generate_search_tag
from src.common.logging import get_logger
from src.common.ssm import get_github_token
from src.render.event_reader import extract_event_by_type, read_events
from src.render.formatters.cost_report import CostReportFormatter
from src.render.formatters.drift import DriftFormatter
from src.render.formatters.infracost import InfracostFormatter
from src.render.formatters.summary import SummaryFormatter
from src.render.formatters.tf_init import TfInitFormatter
from src.render.formatters.tf_plan import TfPlanFormatter
from src.render.formatters.tf_validate import TfValidateFormatter
from src.render.formatters.tfsec import TfsecFormatter

logger = get_logger(__name__)

# Formatter registry
FORMATTERS = {
    "tf_plan": TfPlanFormatter(),
    "tf_init": TfInitFormatter(),
    "tf_validate": TfValidateFormatter(),
    "tfsec": TfsecFormatter(),
    "infracost": InfracostFormatter(),
    "drift": DriftFormatter(),
    "cost_report": CostReportFormatter(),
}

# Order in which event types are rendered
RENDER_ORDER = ["tf_init", "tf_validate", "tf_plan", "tfsec", "infracost", "drift", "cost_report"]


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-render-pr."""
    settings = event["settings"]
    webhook_info = event["webhook_info"]
    trace_id = event.get("trace_id", "")
    action = event.get("action", "plan")
    done_status = event.get("done_status", "unknown")

    repo_name = webhook_info["repo_name"]
    pr_number = webhook_info.get("pr_number")
    issue_number = webhook_info.get("issue_number")
    target_number = pr_number or issue_number

    if not target_number:
        return {**event, "render_error": "No PR or issue number"}

    # Read events from engine's DynamoDB
    grouped_events = read_events(trace_id)

    # Build per-order sections
    order_sections = []
    summary_orders = []

    for order_name, events in sorted(grouped_events.items()):
        if order_name == "_job":
            continue

        section_lines = [f"### `{order_name}`"]
        order_summary = {"order_name": order_name, "status": "success"}

        for event_type in RENDER_ORDER:
            ev = extract_event_by_type(events, event_type)
            if not ev:
                continue

            formatter = FORMATTERS.get(event_type)
            if formatter:
                section_lines.append("")
                section_lines.append(formatter.format(ev))

            # Extract summary data for plan events
            if event_type == "tf_plan":
                data = ev.get("data", {})
                order_summary["add"] = data.get("add", 0)
                order_summary["change"] = data.get("change", 0)
                order_summary["destroy"] = data.get("destroy", 0)
                order_summary["status"] = ev.get("status", "unknown")

        order_sections.append("\n".join(section_lines))
        summary_orders.append(order_summary)

    # Build full comment
    parts = []

    # Header
    parts.append(f"## 🏗️ {action.capitalize()}")

    parts.append("")

    # Summary table (if multiple orders)
    if len(summary_orders) > 1:
        summary_fmt = SummaryFormatter()
        parts.append(summary_fmt.format({
            "orders": summary_orders,
            "action": action,
        }))
        parts.append("")
        parts.append("---")
        parts.append("")

    # Per-order details
    for section in order_sections:
        parts.append(section)
        parts.append("---")
        parts.append("")

    # CI Details footer
    ci_parts = ["## CI Details"]
    head_sha = webhook_info.get("head_sha", "")
    if head_sha:
        ci_parts.append(f"+ `{head_sha[:7]}`")
    sfn_arn = event.get("step_function_execution_arn", "")
    if sfn_arn:
        # Extract region from ARN: arn:aws:states:REGION:ACCOUNT:...
        arn_parts = sfn_arn.split(":")
        region = arn_parts[3] if len(arn_parts) > 3 else "us-east-1"
        sfn_url = f"https://{region}.console.aws.amazon.com/states/home?region={region}#/executions/details/{sfn_arn}"
        ci_parts.append(f"+ [ci pipeline]({sfn_url})")
    if done_status == "succeeded":
        ci_parts.append("+ ✅ SUCCESS")
    elif done_status == "failed":
        ci_parts.append("+ ❌ FAILED")
    else:
        ci_parts.append(f"+ {done_status.upper()}")
    parts.append("\n".join(ci_parts))
    parts.append("")

    # Search tag for idempotent upsert
    tag = generate_search_tag(repo_name, target_number)
    parts.append(f"\n{tag}")

    body = "\n".join(parts)

    # Upsert the comment
    token = get_github_token(settings["ssm_iac_ci_github_token"])
    gh = GitHubClient(token)

    # Clean up transient status comments first
    status_tag = generate_search_tag(repo_name, target_number, suffix="-status")
    gh.cleanup_comments(repo_name, target_number, [status_tag])

    # Post/update the main result comment
    comment_id = gh.delete_and_repost(repo_name, target_number, body, tag)

    logger.info("PR comment posted", extra={
        "repo": repo_name,
        "pr_number": target_number,
        "comment_id": comment_id,
    })

    return {**event, "comment_id": comment_id}
