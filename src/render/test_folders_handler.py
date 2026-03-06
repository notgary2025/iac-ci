"""Lambda handler: iac-ci-render-test-folders

Test mode: post resolved folders as a PR comment (engine submission skipped).
"""

from __future__ import annotations

from typing import Any

from src.common.github import GitHubClient, generate_search_tag
from src.common.logging import get_logger
from src.common.ssm import get_github_token

logger = get_logger(__name__)

_CMD_TRUNCATE = 200


def _label_command(cmd: str) -> str:
    """Return a short human-readable label for a shell command."""
    if cmd.startswith("cat > /tmp/_emit.py"):
        return "Write event emitter script"

    # curl-based installs (check before generic patterns)
    if "curl" in cmd and "tofu" in cmd:
        return "Install tofu"
    if "curl" in cmd and "terraform" in cmd:
        return "Install terraform"
    if "curl" in cmd and "tfsec" in cmd:
        return "Install tfsec"
    if "curl" in cmd and "infracost" in cmd:
        return "Install infracost"

    # terraform/tofu operations
    if "init -no-color" in cmd:
        return "Terraform init"
    if "validate -no-color" in cmd:
        return "Validate"
    if "plan -out=" in cmd:
        return "Plan"
    if "plan -detailed-exitcode" in cmd:
        return "Drift check"
    if "show -json" in cmd:
        return "Show plan JSON"
    if "apply -auto-approve" in cmd:
        return "Apply"
    if "destroy -auto-approve" in cmd:
        return "Destroy"

    # tfsec
    if "tfsec ." in cmd and "--format json" in cmd:
        return "tfsec (JSON)"
    if "tfsec ." in cmd:
        return "tfsec (text)"

    # infracost
    if "infracost breakdown" in cmd and "--format json" in cmd:
        return "Infracost (JSON)"
    if "infracost breakdown" in cmd:
        return "Infracost (text)"

    # emit helpers (post_process is the only standalone emit command;
    # init/validate/drift emits are part of compound commands matched above)
    if "_emit.py post_process" in cmd:
        return "Emit events"

    # misc
    if "base64 -d" in cmd:
        return "Decode query"
    if "aws ce get-cost" in cmd:
        return "Cost Explorer query"

    return cmd[:50]


def _truncate_cmd(cmd: str) -> tuple[str, bool]:
    """Truncate a command for display. Returns (display_text, was_truncated)."""
    if len(cmd) <= _CMD_TRUNCATE:
        return cmd, False
    return cmd[:_CMD_TRUNCATE] + "...", True


def _build_command_section(idx: int, order: dict[str, Any]) -> str:
    """Build the per-order command details section."""
    folder = order.get("git_folder") or order.get("order_name", "unknown")
    target = order.get("execution_target", "unknown")
    timeout = order.get("timeout", "N/A")
    cmds = order.get("cmds", [])

    lines: list[str] = [
        "---\n",
        f"### Order {idx}: `{folder}` ({target}, {timeout}s)\n",
    ]

    if not cmds:
        lines.append("_No commands resolved._\n")
        return "\n".join(lines)

    lines.append(f"<details><summary>{len(cmds)} commands</summary>\n")
    lines.append("| # | Label | Command |")
    lines.append("|---|-------|---------|")

    # Track which commands need full-text expansion below the table
    expanded: list[tuple[int, str]] = []

    for cmd_idx, cmd in enumerate(cmds, start=1):
        label = _label_command(cmd)
        display, truncated = _truncate_cmd(cmd)
        # Flatten newlines and escape pipes for markdown table cells
        display_flat = display.replace("\n", " ").replace("|", "\\|")
        row = f"| {cmd_idx} | {label} | `{display_flat}` |"
        lines.append(row)

        if truncated:
            expanded.append((cmd_idx, cmd))

    lines.append("")

    # Render full commands outside the table to avoid broken markdown
    for cmd_idx, full_cmd in expanded:
        full_flat = full_cmd.replace("|", "\\|")
        lines.append(
            f"<details><summary>#{cmd_idx} full command</summary>\n\n"
            f"```bash\n{full_flat}\n```\n\n</details>\n"
        )

    lines.append("</details>\n")

    return "\n".join(lines)


def _build_comment(event: dict[str, Any], tag: str) -> str:
    """Build the markdown comment body for test-mode folder resolution."""
    action = event.get("action", "unknown")
    auto_plan = event.get("auto_plan")
    job_payload = event.get("job_payload", {})
    orders = job_payload.get("orders", [])

    trigger = "Auto-plan (PR push)" if auto_plan else "Explicit command"

    lines = [
        "## \U0001f9ea Test Mode: Resolved Commands\n",
        f"**Action:** `{action}`",
        f"**Trigger:** {trigger}",
        f"**Orders:** {len(orders)}\n",
        "| # | Folder | Execution Target | Timeout |",
        "|---|--------|-----------------|---------|",
    ]

    for idx, order in enumerate(orders, start=1):
        folder = order.get("git_folder") or order.get("order_name", "unknown")
        target = order.get("execution_target", "unknown")
        timeout = order.get("timeout", "N/A")
        lines.append(f"| {idx} | `{folder}` | {target} | {timeout}s |")

    lines.append("")

    # Per-order command details
    for idx, order in enumerate(orders, start=1):
        lines.append(_build_command_section(idx, order))

    lines.append("**Note:** Engine submission skipped (test mode).\n")
    lines.append(tag)

    return "\n".join(lines)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entrypoint for iac-ci-render-test-folders."""
    settings = event["settings"]
    webhook_info = event["webhook_info"]

    repo_name = webhook_info["repo_name"]
    pr_number = webhook_info.get("pr_number")
    issue_number = webhook_info.get("issue_number")
    target_number = pr_number or issue_number

    if not target_number:
        return {**event, "render_error": "No PR or issue number"}

    tag = generate_search_tag(repo_name, target_number)
    body = _build_comment(event, tag)

    token = get_github_token(settings["ssm_iac_ci_github_token"])
    gh = GitHubClient(token)

    # Clean up transient status comments
    status_tag = generate_search_tag(repo_name, target_number, suffix="-status")
    gh.cleanup_comments(repo_name, target_number, [status_tag])

    comment_id = gh.delete_and_repost(repo_name, target_number, body, tag)

    logger.info("Test folders comment posted", extra={
        "repo": repo_name,
        "pr_number": target_number,
        "comment_id": comment_id,
    })

    return {**event, "comment_id": comment_id}
