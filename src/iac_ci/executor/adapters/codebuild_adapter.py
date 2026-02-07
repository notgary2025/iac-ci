"""
CodeBuild platform adapter.

Two modes:
  **Option A** — Render the standard buildspec dict into native CodeBuild
  YAML and submit via ``start_build(buildspecOverride=...)``.

  **Option B** (recommended) — Generate a thin CodeBuild YAML that just
  runs ``BuildExecutor`` inside the Docker container, giving identical
  behavior to Lambda.
"""

import base64
import json
from typing import Dict, Optional

import yaml

from iac_ci.executor.buildspec import BuildSpec, VALID_PHASES
from iac_ci.executor.logger import ExecutorLogger


class CodeBuildAdapter:
    """Adapt a standard buildspec for CodeBuild execution."""

    def __init__(
        self,
        buildspec: BuildSpec,
        logger: Optional[ExecutorLogger] = None,
    ):
        self.spec = buildspec
        self.logger = logger or ExecutorLogger()

    # ------------------------------------------------------------------
    # Option A: render to native CodeBuild YAML
    # ------------------------------------------------------------------

    def to_codebuild_yaml(self) -> str:
        """Render the buildspec as a native CodeBuild YAML string.

        This produces a ``version: 0.2`` buildspec that CodeBuild can
        execute directly.  SSM parameter-store entries are rendered into
        the ``env.parameter-store`` section so CodeBuild resolves them
        natively.
        """
        doc: dict = {"version": 0.2}

        # env
        env_section: dict = {}
        if self.spec.env.variables:
            env_section["variables"] = dict(self.spec.env.variables)
        if self.spec.env.parameter_store:
            env_section["parameter-store"] = dict(self.spec.env.parameter_store)
        if self.spec.env.secrets_manager:
            env_section["secrets-manager"] = dict(self.spec.env.secrets_manager)
        if env_section:
            doc["env"] = env_section

        # phases
        phases: dict = {}
        for phase_name in VALID_PHASES:
            phase = self.spec.get_phase(phase_name)
            if not phase or not phase.commands:
                continue
            entry: dict = {"commands": list(phase.commands)}
            if phase_name != "finalize":
                entry["on-failure"] = phase.on_failure
            phases[phase_name] = entry

        if phases:
            doc["phases"] = phases

        return yaml.dump(doc, default_flow_style=False, sort_keys=False)

    # ------------------------------------------------------------------
    # Option B: generate wrapper buildspec that runs BuildExecutor
    # ------------------------------------------------------------------

    def to_executor_yaml(
        self,
        executor_package_s3: Optional[str] = None,
    ) -> str:
        """Generate a CodeBuild YAML that runs ``BuildExecutor`` inside
        the Docker container.

        The buildspec dict is base64-encoded and passed as an env var.
        The CodeBuild container installs the executor package and runs it.
        """
        spec_dict = _spec_to_dict(self.spec)
        spec_b64 = base64.b64encode(
            json.dumps(spec_dict).encode()
        ).decode()

        install_cmd = "pip install iac-ci-executor"
        if executor_package_s3:
            install_cmd = f"aws s3 cp {executor_package_s3} /tmp/pkg.zip --quiet && pip install /tmp/pkg.zip"

        doc = {
            "version": 0.2,
            "env": {
                "variables": {
                    "TMPDIR": "/tmp",
                    "BUILDSPEC_B64": spec_b64,
                }
            },
            "phases": {
                "install": {
                    "commands": [install_cmd],
                },
                "build": {
                    "commands": [
                        "python -m iac_ci.executor --spec-b64 $BUILDSPEC_B64",
                    ],
                },
            },
        }

        return yaml.dump(doc, default_flow_style=False, sort_keys=False)

    def get_env_vars_for_override(self) -> list:
        """Return env vars in CodeBuild override format.

        Each entry: ``{"name": str, "value": str, "type": "PLAINTEXT"}``.
        """
        skip = {
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "AWS_SESSION_TOKEN",
        }
        result = []
        for k, v in self.spec.env.variables.items():
            if k in skip or k.startswith("CODEBUILD"):
                continue
            result.append({"name": k, "value": v, "type": "PLAINTEXT"})
        return result


def _spec_to_dict(spec: BuildSpec) -> dict:
    """Serialize a BuildSpec back to a plain dict."""
    env: dict = {}
    if spec.env.variables:
        env["variables"] = dict(spec.env.variables)
    if spec.env.parameter_store:
        env["parameter-store"] = dict(spec.env.parameter_store)
    if spec.env.secrets_manager:
        env["secrets-manager"] = dict(spec.env.secrets_manager)
    if spec.env.s3:
        env["s3"] = dict(spec.env.s3)

    phases: dict = {}
    for pname in VALID_PHASES:
        p = spec.get_phase(pname)
        if not p:
            continue
        entry: dict = {"commands": list(p.commands)}
        if pname != "finalize":
            entry["on-failure"] = p.on_failure
        phases[pname] = entry

    return {"version": spec.version, "env": env, "phases": phases}
