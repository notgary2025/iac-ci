"""Resolve action + folder config into concrete shell commands for the engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.common.models import FolderConfig, GlobalSettings


@dataclass
class ResolvedOrder:
    """Result of command resolution for a single folder."""

    cmds: list[str]
    timeout: int
    execution_target: str


def _emit_setup_cmd() -> str:
    """Generate a heredoc command that writes the event emitter script to /tmp/_emit.py."""
    script = r'''
import json, os, sys, base64

EVENTS_DIR = os.environ.get("AWS_EXE_SYS_EVENTS_DIR", "")

def emit(name, data):
    if not EVENTS_DIR: return
    with open(os.path.join(EVENTS_DIR, f"{name}.json"), "w") as f:
        json.dump(data, f)

mode = sys.argv[1] if len(sys.argv) > 1 else ""
rc = int(sys.argv[2]) if len(sys.argv) > 2 else 0
path = sys.argv[3] if len(sys.argv) > 3 else ""

if mode == "fmt":
    files = []
    if rc != 0 and path and os.path.exists(path):
        files = [l.strip() for l in open(path).readlines() if l.strip()]
    emit("tf_fmt", {
        "event_type": "tf_fmt",
        "status": "pass" if rc == 0 else "fail",
        "files": files,
    })

elif mode == "validate":
    if rc == 0:
        emit("tf_validate", {"event_type": "tf_validate", "status": "pass"})
    else:
        errors = []
        try:
            vdata = json.load(open(path))
            for d in vdata.get("diagnostics", []):
                errors.append(d.get("detail", d.get("summary", "")))
        except Exception: pass
        emit("tf_validate", {"event_type": "tf_validate", "status": "fail", "errors": errors})

elif mode == "drift":
    # exit code 0 = no drift, 2 = drift detected
    emit("tf_drift", {
        "event_type": "tf_drift",
        "status": "no_drift" if rc == 0 else "drift_detected",
    })

elif mode == "post_process":
    # Plan
    if os.path.exists("plan.json"):
        try:
            plan = json.load(open("plan.json"))
            changes = plan.get("resource_changes", [])
            add = sum(1 for c in changes if "create" in c.get("change",{}).get("actions",[]))
            chg = sum(1 for c in changes if "update" in c.get("change",{}).get("actions",[]))
            dest = sum(1 for c in changes if "delete" in c.get("change",{}).get("actions",[]))
            evt = {"event_type": "tf_plan",
                   "status": "changes" if (add+chg+dest) > 0 else "no_changes",
                   "add": add, "change": chg, "destroy": dest}
            if os.path.exists("/tmp/_plan.txt"):
                evt["plan_text_b64"] = base64.b64encode(open("/tmp/_plan.txt","rb").read()).decode()
            emit("tf_plan", evt)
        except Exception:
            emit("tf_plan", {"event_type": "tf_plan", "status": "error"})

    # tfsec
    if os.path.exists("tfsec.json"):
        try:
            data = json.load(open("tfsec.json"))
            results = data.get("results", []) or []
            sev_counts = {}
            findings = []
            for r in results:
                sev = r.get("severity", "UNKNOWN")
                sev_counts[sev] = sev_counts.get(sev, 0) + 1
                findings.append({"severity": sev, "rule_id": r.get("rule_id",""),
                    "description": r.get("rule_description","")[:80],
                    "location": r.get("location",{}).get("filename","")})
            emit("tfsec", {"event_type": "tfsec",
                "status": "pass" if not results else "warning",
                "severity_counts": sev_counts, "findings": findings})
        except Exception: pass

    # infracost
    if os.path.exists("infracost.json"):
        try:
            data = json.load(open("infracost.json"))
            emit("infracost", {"event_type": "infracost", "status": "success",
                "monthly_cost": data.get("totalMonthlyCost", "N/A")})
        except Exception: pass
'''
    return f"cat > /tmp/_emit.py << 'EMIT_EOF'\n{script.strip()}\nEMIT_EOF"


def resolve_plan(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve plan action into concrete commands."""
    b = folder_config.binary
    return ResolvedOrder(
        cmds=[
            # 0. Write event emitter script
            _emit_setup_cmd(),
            # 1. Init
            f"{b} init -no-color",
            # 2. Fmt check -> emit tf_fmt event
            f"{b} fmt -check -no-color 2>&1 | tee /tmp/_fmt.txt; rc=${{PIPESTATUS[0]}}; "
            f"python3 /tmp/_emit.py fmt $rc /tmp/_fmt.txt; exit $rc",
            # 3. Validate -> emit tf_validate event
            f"{b} validate -json -no-color > /tmp/_validate.json 2>&1; rc=$?; "
            f"python3 /tmp/_emit.py validate $rc /tmp/_validate.json; "
            f"[ $rc -ne 0 ] && {b} validate -no-color; exit $rc",
            # 4. Plan + show JSON
            f"{b} plan -out=plan.out -no-color 2>&1 | tee /tmp/_plan.txt",
            f"{b} show -json plan.out > plan.json",
            # 5. tfsec (non-fatal)
            "tfsec . --format json --out tfsec.json --no-color 2>/dev/null || true",
            # 6. infracost (non-fatal)
            "infracost breakdown --path . --format json --out-file infracost.json 2>/dev/null || true",
            # 7. Post-process: emit plan/tfsec/infracost events
            "python3 /tmp/_emit.py post_process",
        ],
        timeout=folder_config.timeout,
        execution_target="codebuild",
    )


def resolve_apply(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve apply action into concrete commands."""
    b = folder_config.binary
    return ResolvedOrder(
        cmds=[
            f"{b} init -no-color",
            f"{b} apply -auto-approve -no-color",
        ],
        timeout=folder_config.timeout,
        execution_target="codebuild",  # CodeBuild for mutating operations
    )


def resolve_destroy(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve destroy action into concrete commands."""
    b = folder_config.binary
    return ResolvedOrder(
        cmds=[
            f"{b} init -no-color",
            f"{b} destroy -auto-approve -no-color",
        ],
        timeout=folder_config.timeout,
        execution_target="codebuild",
    )


def resolve_drift(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve drift action into concrete commands."""
    b = folder_config.binary
    return ResolvedOrder(
        cmds=[
            # Write event emitter script
            _emit_setup_cmd(),
            f"{b} init -no-color",
            # Plan with -detailed-exitcode, capture exit code and emit drift event
            f"{b} plan -detailed-exitcode -no-color; rc=$?; "
            f"python3 /tmp/_emit.py drift $rc; exit $rc",
        ],
        timeout=folder_config.timeout,
        execution_target="codebuild",
    )


def resolve_report(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve report action — same as plan (full analysis)."""
    return resolve_plan(folder_config)


RESOLVERS = {
    "plan": resolve_plan,
    "apply": resolve_apply,
    "destroy": resolve_destroy,
    "drift": resolve_drift,
    "report": resolve_report,
}


def resolve_commands(
    action: str, folder_config: FolderConfig
) -> ResolvedOrder:
    """Resolve an action into concrete commands for a folder.

    Raises KeyError if action is not supported.
    """
    resolver = RESOLVERS.get(action)
    if not resolver:
        raise KeyError(f"No resolver for action: {action!r}")
    return resolver(folder_config)
