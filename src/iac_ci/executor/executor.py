"""
BuildExecutor — the unified entry point for IAC execution.

Both Lambda and CodeBuild use this class.  It resolves inputs,
runs build phases, and returns a structured ``ExecutionResult``.
"""

import os
from time import time
from typing import Dict, Optional

from iac_ci.executor.buildspec import BuildSpec
from iac_ci.executor.input_resolver import InputResolver
from iac_ci.executor.logger import ExecutorLogger
from iac_ci.executor.phase_runner import PhaseRunner
from iac_ci.executor.result import ExecutionResult
from iac_ci.executor.shell_runner import ShellRunner


class BuildExecutor:
    """Unified execution engine for IAC builds.

    Usage::

        spec = BuildSpec.from_dict(raw_buildspec)
        executor = BuildExecutor(spec)
        result = executor.run()
    """

    def __init__(
        self,
        buildspec: BuildSpec,
        env_overrides: Optional[Dict[str, str]] = None,
        working_dir: str = "/tmp",
        build_timeout: int = 900,
        execution_id: Optional[str] = None,
        boto_session=None,
    ):
        self.spec = buildspec
        self.working_dir = working_dir
        self.build_timeout = build_timeout
        self.execution_id = execution_id

        self.logger = ExecutorLogger(execution_id=execution_id)
        self.input_resolver = InputResolver(
            logger=self.logger,
            boto_session=boto_session,
        )

        # Build the base env: inherit current process env + overrides
        self.env: Dict[str, str] = os.environ.copy()
        if env_overrides:
            self.env.update(env_overrides)

        # Ensure common variables
        self.env.setdefault("TMPDIR", "/tmp")

        # Extend PATH to include the standard binary install dir
        iac_platform = self.env.get("IAC_PLATFORM", "iac-ci")
        bin_dir = f"/tmp/{iac_platform}/bin"
        os.makedirs(bin_dir, exist_ok=True)
        path = self.env.get("PATH", "")
        if bin_dir not in path:
            self.env["PATH"] = f"{bin_dir}:{path}"
            os.environ["PATH"] = self.env["PATH"]

    def run(self) -> ExecutionResult:
        """Execute the full build lifecycle.

        1. Resolve inputs (variables, SSM, secrets, S3).
        2. Run phases in order: pre_build → build → post_build → finalize.
        3. Return structured result.
        """
        t0 = time()
        build_expire_at = int(t0) + self.build_timeout

        self.logger.info(
            f"BuildExecutor starting (timeout={self.build_timeout}s, "
            f"working_dir={self.working_dir})"
        )

        # 1. Resolve inputs
        try:
            self.input_resolver.resolve_all(self.spec, self.env)
        except Exception as exc:
            self.logger.error(f"Input resolution failed: {exc}")
            return ExecutionResult(
                status=False,
                exitcode=1,
                failed_message=f"Input resolution failed: {exc}",
                duration=time() - t0,
            )

        # 2. Create shell runner with resolved env
        shell_runner = ShellRunner(
            env=self.env,
            working_dir=self.working_dir,
            logger=self.logger,
        )

        # 3. Run phases
        phase_runner = PhaseRunner(
            shell_runner=shell_runner,
            logger=self.logger,
            build_expire_at=build_expire_at,
        )

        result = phase_runner.run_phases(self.spec)
        self.logger.info(
            f"BuildExecutor finished: status={result.status}, "
            f"exitcode={result.exitcode}, duration={result.duration:.1f}s"
        )

        return result
