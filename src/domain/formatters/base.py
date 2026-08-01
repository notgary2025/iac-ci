"""Base formatter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BaseFormatter(ABC):
    """Base class for IaC-specific PR comment formatters."""

    @abstractmethod
    def format(self, event_data: dict[str, Any]) -> str:
        """Format event data into a markdown string."""
        ...

    @staticmethod
    def collapsible(summary: str, body: str) -> str:
        """Wrap content in a collapsible <details> section."""
        return f"<details>\n<summary>{summary}</summary>\n\n{body}\n</details>"

    @staticmethod
    def status_icon(status: str) -> str:
        """Return an emoji icon for a given status."""
        icons = {
            "pass": "&#x2705;",       # green check
            "fail": "&#x274C;",       # red X
            "success": "&#x2705;",
            "error": "&#x274C;",
            "changes": "&#x1F7E1;",   # yellow circle
            "no_changes": "&#x2705;",
            "drift": "&#x1F534;",     # red circle
            "no_drift": "&#x2705;",
            "warning": "&#x26A0;",    # warning
        }
        return icons.get(status, "&#x2753;")  # question mark fallback
