"""
Phase orchestration engine.

Runs build phases in order: pre_build → build → post_build → finalize.
The ``finalize`` phase always runs, even when earlier phases fail.
Each phase respects its ``on-failure`` setting (ABORT or CONTINUE).
"""

from time import time
from typing import Dict, Optional

from iac_ci.executor.buildspec import BuildSpec, PhaseSpec, VALID_PHASES
from iac_ci.executor.logger import ExecutorLogger
from iac_ci.executor.result import ExecutionResult, PhaseResult
from iac_ci.executor.shell_runner import ShellRunner


class PhaseRunner:
    """Orchestrate execution of buildspec phases."""

    def __init__(
        self,
        shell_runner: ShellRunner,
        logger: Optional[ExecutorLogger] = None,
        build_expire_at: Optional[int] = None,
    ):
        self.shell = shell_runner
        self.logger = logger or ExecutorLogger()
        self.build_expire_at = build_expire_at

    def run_phases(self, spec: BuildSpec) -> ExecutionResult:
        """Execute all phases defined in *spec*.

        Returns an ``ExecutionResult`` aggregating per-phase outcomes.
        """
        t0 = time()
        result = ExecutionResult()
        aborted = False

        ordered = [p for p in VALID_PHASES if p != "finalize"]

        for phase_name in ordered:
            phase_spec = spec.get_phase(phase_name)
            if not phase_spec:
                continue

            if aborted:
                self.logger.debug(
                    f"Skipping phase '{phase_name}' due to earlier ABORT"
                )
                continue

            pr = self._run_single_phase(phase_spec)
            result.phase_results.append(pr)

            if not pr.status:
                result.status = False
                result.exitcode = pr.exitcode
                result.failed_message = pr.failed_message

                if phase_spec.on_failure == "ABORT":
                    self.logger.debug(
                        f"Phase '{phase_name}' failed with on-failure=ABORT, "
                        f"skipping remaining phases"
                    )
                    aborted = True

        # finalize always runs
        finalize_spec = spec.get_phase("finalize")
        if finalize_spec:
            self.logger.debug("Running finalize phase (always-run)")
            pr = self._run_single_phase(finalize_spec)
            result.phase_results.append(pr)
            # finalize failure does NOT override a prior success
            if not pr.status and result.status:
                result.status = False
                result.exitcode = pr.exitcode
                result.failed_message = pr.failed_message

        result.duration = time() - t0
        return result

    def _run_single_phase(self, phase: PhaseSpec) -> PhaseResult:
        """Execute a single phase and return its result."""
        self.logger.debug(f"--- Phase: {phase.name} ---")
        t0 = time()

        if not phase.commands:
            return PhaseResult(
                phase=phase.name,
                status=True,
                exitcode=0,
                duration=time() - t0,
            )

        run_result = self.shell.run_commands(
            phase.commands,
            build_expire_at=self.build_expire_at,
        )

        return PhaseResult(
            phase=phase.name,
            status=run_result["status"],
            exitcode=run_result["exitcode"],
            failed_command=run_result.get("failed_command"),
            failed_message=run_result.get("failed_message"),
            duration=time() - t0,
        )
