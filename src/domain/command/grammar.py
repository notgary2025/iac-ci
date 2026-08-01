"""Parse the deliberately small, safe ``tf`` comment grammar."""
from src.core.models import Command

class ParseError(ValueError):
    pass

def parse_command(text: str) -> Command:
    tokens = text.strip().split()
    if len(tokens) not in (3, 4) or tokens[0].lower() != "tf":
        raise ParseError("expected: tf <verb> <folder|all> [check-token]")
    verb, target = tokens[1].lower(), tokens[2]
    if verb not in {"plan", "drift", "validate", "report", "apply", "destroy"}:
        raise ParseError(f"unknown verb: {verb!r}")
    if target == "all":
        folders, all_flag = [], True
    else:
        folders, all_flag = _parse_folder_list([target]), False
        if not folders:
            raise ParseError("a folder or all is required")
    return Command(action=verb, folders=folders, all_flag=all_flag,
                   check_token=tokens[3] if len(tokens) == 4 else None)

def _parse_folder_list(tokens: list[str]) -> list[str]:
    raw = " ".join(tokens)
    parts = [part.strip() for part in raw.split(",")]
    if not parts or any(not part or any(char.isspace() for char in part) for part in parts):
        return []
    return parts
