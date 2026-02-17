"""Parse PR comment text into a Command dataclass.

Grammar:
    <action> iac-ci <target> [<args>...]

Examples:
    plan iac-ci terraform/vpc, terraform/rds
    apply iac-ci terraform/vpc
    destroy iac-ci terraform/vpc
    report iac-ci -all
    report iac-ci costs all_prod_rds
    eval iac-ci drift terraform/vpc
    eval iac-ci drift -all
    exec iac-ci pipeline update_irsa_argocd
    confirm apply abc123
    confirm destroy abc123
"""

from __future__ import annotations

from src.common.models import Command


class ParseError(Exception):
    """Raised when a comment does not match the command grammar."""


def parse_command(text: str) -> Command:
    """Parse a PR comment into a Command.

    Raises ParseError if the text is not a valid command.
    """
    text = text.strip()
    tokens = text.split()

    if len(tokens) < 2:
        raise ParseError(f"Too few tokens: {text!r}")

    # --- confirm is a special case (no iac-ci namespace) ---
    if tokens[0].lower() == "confirm":
        return _parse_confirm(tokens)

    # --- all other commands require 'iac-ci' as second token ---
    if tokens[1].lower() != "iac-ci":
        raise ParseError(f"Expected 'iac-ci' as second token, got {tokens[1]!r}")

    action = tokens[0].lower()
    rest = tokens[2:]

    if action == "plan":
        return _parse_folder_command("plan", rest)
    elif action == "apply":
        return _parse_folder_command("apply", rest)
    elif action == "destroy":
        return _parse_folder_command("destroy", rest)
    elif action == "report":
        return _parse_report(rest)
    elif action == "eval":
        return _parse_eval(rest)
    elif action == "exec":
        return _parse_exec(rest)
    else:
        raise ParseError(f"Unknown action: {action!r}")


def _parse_confirm(tokens: list[str]) -> Command:
    """Parse: confirm <action> <confirmation_id>"""
    if len(tokens) != 3:
        raise ParseError(
            f"confirm requires exactly 2 arguments: confirm <action> <id>"
        )
    confirm_action = tokens[1].lower()
    if confirm_action not in ("apply", "destroy"):
        raise ParseError(
            f"Can only confirm apply or destroy, got {confirm_action!r}"
        )
    return Command(
        action="confirm",
        confirm_action=confirm_action,
        confirmation_id=tokens[2],
    )


def _parse_folder_command(action: str, rest: list[str]) -> Command:
    """Parse folder-based commands: plan, apply, destroy."""
    if not rest:
        raise ParseError(f"{action} requires at least one folder")

    # apply/destroy cannot use -all
    if action in ("apply", "destroy") and "-all" in rest:
        raise ParseError(f"{action} does not support -all")

    folders = _parse_folder_list(rest)
    if not folders:
        raise ParseError(f"{action} requires at least one folder")

    return Command(action=action, folders=folders)


def _parse_report(rest: list[str]) -> Command:
    """Parse report commands:
        report iac-ci <folder1>, <folder2>, ...
        report iac-ci -all
        report iac-ci costs <report_name>
    """
    if not rest:
        raise ParseError("report requires arguments")

    if rest[0] == "-all":
        return Command(action="report", all_flag=True)

    if rest[0].lower() == "costs":
        if len(rest) < 2:
            raise ParseError("report costs requires a report name")
        return Command(action="costs", report_name=rest[1])

    folders = _parse_folder_list(rest)
    return Command(action="report", folders=folders)


def _parse_eval(rest: list[str]) -> Command:
    """Parse eval commands:
        eval iac-ci drift <folder1>, ...
        eval iac-ci drift -all
    """
    if not rest:
        raise ParseError("eval requires a subcommand")

    if rest[0].lower() != "drift":
        raise ParseError(f"Unknown eval subcommand: {rest[0]!r}")

    args = rest[1:]
    if not args:
        raise ParseError("eval drift requires folders or -all")

    if args[0] == "-all":
        return Command(action="drift", all_flag=True)

    folders = _parse_folder_list(args)
    return Command(action="drift", folders=folders)


def _parse_exec(rest: list[str]) -> Command:
    """Parse exec commands:
        exec iac-ci pipeline <pipeline_name>
    """
    if not rest:
        raise ParseError("exec requires a subcommand")

    if rest[0].lower() != "pipeline":
        raise ParseError(f"Unknown exec subcommand: {rest[0]!r}")

    if len(rest) < 2:
        raise ParseError("exec pipeline requires a pipeline name")

    return Command(action="pipeline", pipeline_name=rest[1])


def _parse_folder_list(tokens: list[str]) -> list[str]:
    """Parse comma-separated folder list from tokens.

    Handles both:
        ["terraform/vpc,", "terraform/rds"]
        ["terraform/vpc", ",", "terraform/rds"]
        ["terraform/vpc,terraform/rds"]
    """
    # Join all tokens and split on commas
    raw = " ".join(tokens)
    parts = [p.strip().rstrip(",").lstrip(",") for p in raw.split(",")]
    folders = [p.strip() for p in parts if p.strip()]
    return folders
