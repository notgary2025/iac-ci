"""
Unified logger for the executor module.

Works identically on Lambda (print-based) and CodeBuild (stdout).
Follows the same interface as the existing DirectPrintLogger.
"""

import datetime
import sys


class ExecutorLogger:
    """Simple print-based logger that works on both Lambda and CodeBuild."""

    def __init__(self, execution_id=None):
        self.execution_id = execution_id or "executor"

    def _format(self, level, message):
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]
        return f"{ts} - {level} - {self.execution_id} {message}"

    def debug(self, message):
        print(self._format("DEBUG", message), file=sys.stdout)

    def info(self, message):
        print(self._format("INFO", message), file=sys.stdout)

    def warn(self, message):
        print(self._format("WARNING", message), file=sys.stdout)

    def error(self, message):
        print(self._format("ERROR", message), file=sys.stderr)
