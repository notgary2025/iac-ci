"""Generate the sole command executed by the engine."""
from __future__ import annotations

import shlex
from dataclasses import dataclass

from src.domain.cmd_builder.installers import PINNED_SHA256, bin_dir, render_installer

_SAFE_VERBS = frozenset({"plan", "validate", "report", "drift"})


@dataclass(frozen=True)
class ScriptParams:
    verb: str
    execution_target: str
    binary: str = "tofu"
    binary_version: str = "1.8.0"
    folder: str = "."
    normalize_drift: bool = False
    extra_flags: tuple[str, ...] = ()


def render(params: ScriptParams) -> str:
    """Render the safe, self-contained per-folder runner."""
    if params.verb not in _SAFE_VERBS:
        raise ValueError(f"unsafe verb: {params.verb}")
    command = "plan" if params.verb in {"report", "drift"} else params.verb
    drift = params.normalize_drift or params.verb == "drift"
    detailed = " -detailed-exitcode" if drift else ""
    flags = " ".join(shlex.quote(flag) for flag in params.extra_flags)
    tool, workdir, directory = (shlex.quote(params.binary), shlex.quote(params.folder), shlex.quote(bin_dir(params.execution_target)))
    installers = "\n".join((
        render_installer(params.binary, params.binary_version, params.execution_target, PINNED_SHA256[(params.binary, params.binary_version)]),
        render_installer("tfsec", "1.28.10", params.execution_target, PINNED_SHA256[("tfsec", "1.28.10")]),
        render_installer("infracost", "0.10.39", params.execution_target, PINNED_SHA256[("infracost", "0.10.39")]),
    ))
    return f'''#!/usr/bin/env bash
set -euo pipefail
upload_artifacts() {{
  for name in init.txt validate.txt plan.txt drift.json tfsec.json infracost.json; do
    artifact="${{ARTIFACTS_DIR:-/tmp}}/$name"
    [ -f "$artifact" ] || continue
    variable="ARTIFACT_PUT_URL_${{name^^}}"
    variable="${{variable//./_}}"
    url="${{!variable:-}}"
    [ -n "$url" ] || continue
    curl --fail-with-body --show-error --retry 3 --upload-file "$artifact" "$url"
  done
}}
trap upload_artifacts EXIT
{installers}
export PATH={directory}:$PATH
cd {workdir}
mkdir -p "${{ARTIFACTS_DIR:-/tmp}}"
{tool} init -no-color 2>&1 | tee "${{ARTIFACTS_DIR:-/tmp}}/init.txt"
{tool} validate -no-color 2>&1 | tee "${{ARTIFACTS_DIR:-/tmp}}/validate.txt"
set +e
{tool} {command} -no-color{detailed} {flags} 2>&1 | tee "${{ARTIFACTS_DIR:-/tmp}}/plan.txt"
status=$?
set -e
if [ "$status" -eq 2 ] && [ {str(drift).lower()} = true ]; then
  printf '%s\\n' '{{"drift":true}}' > "${{ARTIFACTS_DIR:-/tmp}}/drift.json"
elif [ "$status" -ne 0 ]; then
  exit "$status"
fi{("\ntfsec . --format json 2>&1 | tee \"${ARTIFACTS_DIR:-/tmp}/tfsec.json\"\ninfracost breakdown --path . --format json 2>&1 | tee \"${ARTIFACTS_DIR:-/tmp}/infracost.json\"" if params.verb == "report" else "")}
'''
