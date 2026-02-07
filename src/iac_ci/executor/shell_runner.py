"""
Shell command execution engine.

Replaces the dual ``_exec_cmd`` / ``_exec_cmd2`` implementations in the
legacy ``ShellOut`` class with a single, clean subprocess-based runner
that works identically on Lambda and CodeBuild.
"""

import os
import subprocess
import uuid
from time import time
from typing import Dict, Optional, Tuple

from iac_ci.executor.logger import ExecutorLogger


class ShellRunner:
    """Execute shell commands with environment and timeout support."""

    def __init__(
        self,
        env: Optional[Dict[str, str]] = None,
        working_dir: str = "/tmp",
        logger: Optional[ExecutorLogger] = None,
    ):
        self.base_env = env if env is not None else os.environ.copy()
        self.working_dir = working_dir
        self.logger = logger or ExecutorLogger()

    def run_command(
        self,
        cmd: str,
        env: Optional[Dict[str, str]] = None,
        cwd: Optional[str] = None,
        timeout: Optional[int] = None,
    ) -> Tuple[int, str]:
        """Run a single shell command.

        Args:
            cmd: Shell command string.
            env: Extra env vars merged on top of ``self.base_env``.
            cwd: Working directory override.
            timeout: Per-command timeout in seconds.

        Returns:
            ``(exitcode, output)`` tuple.
        """
        run_env = dict(self.base_env)
        if env:
            run_env.update(env)

        run_cwd = cwd or self.working_dir
        unique_id = uuid.uuid4().hex[:12]
        output_file = f"/tmp/_exec_{unique_id}.log"

        self.logger.debug(f"$ {cmd}")

        try:
            with open(output_file, "w") as out_fd:
                process = subprocess.Popen(
                    cmd,
                    shell=True,
                    env=run_env,
                    cwd=run_cwd,
                    stdout=out_fd,
                    stderr=subprocess.STDOUT,
                    universal_newlines=True,
                )
                exitcode = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            self.logger.error(f"Command timed out after {timeout}s: {cmd}")
            return 1, f"TIMEOUT after {timeout}s"
        except Exception as exc:
            self.logger.error(f"Command failed to start: {exc}")
            return 1, str(exc)

        output_lines = []
        try:
            with open(output_file, "r") as f:
                for line in f:
                    stripped = line.rstrip()
                    self.logger.debug(stripped)
                    output_lines.append(stripped)
        except Exception:
            pass
        finally:
            try:
                os.remove(output_file)
            except OSError:
                pass

        return exitcode, "\n".join(output_lines)

    def run_commands(
        self,
        commands: list,
        env: Optional[Dict[str, str]] = None,
        cwd: Optional[str] = None,
        timeout: Optional[int] = None,
        build_expire_at: Optional[int] = None,
    ) -> dict:
        """Run a list of commands sequentially.

        Each command may be a plain string or a dict with one key
        (``{"name": "command string"}``).

        Returns:
            ``{"status": bool, "exitcode": int, "failed_message": str|None,
              "failed_command": str|None}``
        """
        status = True
        exitcode = 0
        failed_message = None
        failed_command = None

        for item in commands:
            name = None
            if isinstance(item, dict) and len(item) == 1:
                name, cmd = next(iter(item.items()))
            else:
                cmd = str(item)

            label = name or cmd
            self.logger.debug(f"// executing: {label} //")

            if build_expire_at and int(time()) >= build_expire_at:
                failed_message = "Build expired before command could run"
                failed_command = cmd
                status = False
                exitcode = 1
                break

            exitcode, _ = self.run_command(cmd, env=env, cwd=cwd, timeout=timeout)

            if exitcode not in (0, "0"):
                hashes = "#" * 32
                if name:
                    failed_message = (
                        f"{hashes}\n# FAILED\n action: {name}\n"
                        f" command: {cmd}\n\nexit code: {exitcode}.\n{hashes}"
                    )
                else:
                    failed_message = (
                        f"{hashes}\n# FAILED\n command: {cmd}\n\n"
                        f"exit code: {exitcode}.\n{hashes}"
                    )
                failed_command = cmd
                self.logger.debug(failed_message)
                status = False
                break

        return {
            "status": status,
            "exitcode": exitcode,
            "failed_message": failed_message,
            "failed_command": failed_command,
        }
