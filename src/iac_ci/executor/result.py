"""
Structured result objects for build execution.

Provides dataclass-based result types that are returned from phase
and full build executions. Both Lambda and CodeBuild produce the
same result shape.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PhaseResult:
    """Result of a single build phase execution."""

    phase: str
    status: bool
    exitcode: int = 0
    failed_command: Optional[str] = None
    failed_message: Optional[str] = None
    duration: float = 0.0

    def to_dict(self):
        d = {
            "phase": self.phase,
            "status": self.status,
            "exitcode": self.exitcode,
            "duration": self.duration,
        }
        if self.failed_command:
            d["failed_command"] = self.failed_command
        if self.failed_message:
            d["failed_message"] = self.failed_message
        return d


@dataclass
class ExecutionResult:
    """Aggregate result of a full build execution across all phases."""

    status: bool = True
    exitcode: int = 0
    phase_results: list = field(default_factory=list)
    failed_message: Optional[str] = None
    duration: float = 0.0

    def to_dict(self):
        d = {
            "status": self.status,
            "exitcode": self.exitcode,
            "duration": self.duration,
            "phase_results": [pr.to_dict() for pr in self.phase_results],
        }
        if self.failed_message:
            d["failed_message"] = self.failed_message
        return d
