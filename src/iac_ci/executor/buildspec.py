"""
Buildspec parser and validator.

Parses a CodeBuild-inspired buildspec dict/YAML into a validated
``BuildSpec`` object.  Supports both the new standard format and the
legacy Lambda format (``{"prebuild": {"cmds": [...]}, ...}``).
"""

import copy
import yaml
from dataclasses import dataclass, field
from typing import Dict, List, Optional

VALID_PHASES = ("pre_build", "build", "post_build", "finalize")
VALID_ON_FAILURE = ("ABORT", "CONTINUE")


@dataclass
class PhaseSpec:
    """Specification for a single build phase."""

    name: str
    commands: List[str] = field(default_factory=list)
    on_failure: str = "ABORT"

    def __post_init__(self):
        self.on_failure = self.on_failure.upper()
        if self.on_failure not in VALID_ON_FAILURE:
            raise ValueError(
                f"on-failure for phase '{self.name}' must be one of "
                f"{VALID_ON_FAILURE}, got '{self.on_failure}'"
            )


@dataclass
class EnvSpec:
    """Environment specification section of a buildspec."""

    variables: Dict[str, str] = field(default_factory=dict)
    parameter_store: Dict[str, str] = field(default_factory=dict)
    secrets_manager: Dict[str, str] = field(default_factory=dict)
    s3: Optional[Dict[str, str]] = None


@dataclass
class BuildSpec:
    """Parsed and validated buildspec."""

    version: str = "1.0"
    env: EnvSpec = field(default_factory=EnvSpec)
    phases: Dict[str, PhaseSpec] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict) -> "BuildSpec":
        """Parse a raw dict into a validated BuildSpec.

        Handles three input shapes:
        1. Standard format  – ``{"version": "1.0", "env": {...}, "phases": {...}}``
        2. Legacy Lambda    – ``{"prebuild": {"cmds": [...]}, "build": {"cmds": [...]}}``
        3. YAML string      – parsed first, then dispatched to (1) or (2)
        """
        if isinstance(raw, str):
            raw = yaml.safe_load(raw)

        raw = copy.deepcopy(raw)

        if _is_legacy_lambda(raw):
            raw = _convert_legacy_lambda(raw)

        return _parse_standard(raw)

    def get_phase(self, name: str) -> Optional[PhaseSpec]:
        return self.phases.get(name)

    def phase_names(self) -> List[str]:
        """Return phase names in execution order."""
        return [p for p in VALID_PHASES if p in self.phases]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _is_legacy_lambda(raw: dict) -> bool:
    """Detect the legacy Lambda command format."""
    return any(k in raw for k in ("prebuild", "postbuild")) or (
        "build" in raw and isinstance(raw.get("build"), dict) and "cmds" in raw["build"]
    )


def _convert_legacy_lambda(raw: dict) -> dict:
    """Convert legacy ``{"prebuild": {"cmds": [...]}}`` to standard."""
    mapping = {
        "prebuild": "pre_build",
        "build": "build",
        "postbuild": "post_build",
    }
    phases = {}
    for old_key, new_key in mapping.items():
        section = raw.get(old_key)
        if section and isinstance(section, dict):
            cmds = section.get("cmds", [])
            if cmds:
                phases[new_key] = {"commands": cmds}

    env_vars = raw.get("env_vars", {})
    env_section = {"variables": env_vars} if env_vars else {}

    return {
        "version": "1.0",
        "env": env_section,
        "phases": phases,
    }


def _parse_standard(raw: dict) -> BuildSpec:
    """Parse the standard buildspec dict."""
    version = str(raw.get("version", "1.0"))

    # --- env ---
    env_raw = raw.get("env", {})
    env = EnvSpec(
        variables={str(k): str(v) for k, v in env_raw.get("variables", {}).items()},
        parameter_store={
            str(k): str(v) for k, v in env_raw.get("parameter-store", {}).items()
        },
        secrets_manager={
            str(k): str(v) for k, v in env_raw.get("secrets-manager", {}).items()
        },
        s3=env_raw.get("s3"),
    )

    # --- phases ---
    phases_raw = raw.get("phases", {})
    phases = {}
    for phase_name in VALID_PHASES:
        section = phases_raw.get(phase_name)
        if not section:
            continue
        commands = section.get("commands", [])
        on_failure = section.get("on-failure", "ABORT")
        if phase_name == "finalize":
            on_failure = "CONTINUE"
        parsed_cmds = []
        for c in commands:
            if isinstance(c, dict):
                parsed_cmds.append(c)
            else:
                parsed_cmds.append(str(c))

        phases[phase_name] = PhaseSpec(
            name=phase_name,
            commands=parsed_cmds,
            on_failure=on_failure,
        )

    return BuildSpec(version=version, env=env, phases=phases)
