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

def b64_file(path):
    if os.path.exists(path):
        return base64.b64encode(open(path, "rb").read()).decode()
    return ""

mode = sys.argv[1] if len(sys.argv) > 1 else ""
rc = int(sys.argv[2]) if len(sys.argv) > 2 else 0
path = sys.argv[3] if len(sys.argv) > 3 else ""

if mode == "init":
    evt = {"event_type": "tf_init", "status": "pass" if rc == 0 else "fail"}
    if path:
        evt["init_text_b64"] = b64_file(path)
    emit("tf_init", evt)

elif mode == "validate":
    evt = {"event_type": "tf_validate", "status": "pass" if rc == 0 else "fail"}
    # Include raw text output
    validate_text = b64_file("/tmp/_validate.txt")
    if validate_text:
        evt["validate_text_b64"] = validate_text
    if rc != 0:
        errors = []
        try:
            vdata = json.load(open(path))
            for d in vdata.get("diagnostics", []):
                errors.append(d.get("detail", d.get("summary", "")))
        except Exception as e:
            errors.append(f"Failed to parse validation output: {e}")
        evt["errors"] = errors
    emit("tf_validate", evt)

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
            evt = {"event_type": "tfsec",
                "status": "pass" if not results else "warning",
                "severity_counts": sev_counts, "findings": findings}
            tfsec_text = b64_file("/tmp/_tfsec.txt")
            if tfsec_text:
                evt["tfsec_text_b64"] = tfsec_text
            emit("tfsec", evt)
        except Exception as e:
            emit("tfsec", {"event_type": "tfsec", "status": "error", "error": str(e)})

    # infracost
    if os.path.exists("infracost.json"):
        try:
            data = json.load(open("infracost.json"))
            evt = {"event_type": "infracost", "status": "success",
                "monthly_cost": data.get("totalMonthlyCost", "N/A")}
            infracost_text = b64_file("/tmp/_infracost.txt")
            if infracost_text:
                evt["infracost_text_b64"] = infracost_text
            emit("infracost", evt)
        except Exception as e:
            emit("infracost", {"event_type": "infracost", "status": "error", "error": str(e)})
'''
    return f"cat > /tmp/_emit.py << 'EMIT_EOF'\n{script.strip()}\nEMIT_EOF"


def _normalize_version(version: str) -> str:
    """Ensure version has 3 parts (e.g. '1.8' -> '1.8.0')."""
    parts = version.split(".")
    while len(parts) < 3:
        parts.append("0")
    return ".".join(parts)


def _tf_install_cmds(folder_config: FolderConfig) -> list[str]:
    """Download and install tofu or terraform binary."""
    binary = folder_config.binary
    version = _normalize_version(folder_config.runtime_version)
    if binary == "tofu":
        url = f"https://github.com/opentofu/opentofu/releases/download/v{version}/tofu_{version}_linux_amd64.tar.gz"
        return [
            f"curl -L -s {url} -o /tmp/{binary}.tar.gz"
            f" && cd /tmp && tar xfz {binary}.tar.gz"
            f" && mv /tmp/{binary} /usr/local/bin/{binary}"
            f" && chmod 755 /usr/local/bin/{binary}",
        ]
    else:
        url = f"https://releases.hashicorp.com/terraform/{version}/terraform_{version}_linux_amd64.zip"
        return [
            f"curl -L -s {url} -o /tmp/{binary}.zip"
            f" && cd /tmp && python3 -m zipfile -e {binary}.zip ."
            f" && mv /tmp/{binary} /usr/local/bin/{binary}"
            f" && chmod 755 /usr/local/bin/{binary}",
        ]


def _tfsec_install_cmd() -> str:
    """Download and install tfsec binary."""
    return (
        "curl -L -s https://github.com/aquasecurity/tfsec/releases/download/v1.28.10/tfsec-linux-amd64"
        " -o /usr/local/bin/tfsec && chmod 755 /usr/local/bin/tfsec"
    )


def _infracost_install_cmd() -> str:
    """Download and install infracost binary."""
    return (
        "curl -L -s https://github.com/infracost/infracost/releases/download/v0.10.39/infracost-linux-amd64.tar.gz"
        " -o /tmp/infracost.tar.gz && cd /tmp && tar xfz infracost.tar.gz"
        " && mv /tmp/infracost-linux-amd64 /usr/local/bin/infracost && chmod 755 /usr/local/bin/infracost"
    )


def resolve_plan(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve plan action into concrete commands."""
    b = folder_config.binary
    return ResolvedOrder(
        cmds=[
            # 0. Write event emitter script
            _emit_setup_cmd(),
            # 1. Download + install tofu/terraform
            *_tf_install_cmds(folder_config),
            # 2. Download + install tfsec
            _tfsec_install_cmd(),
            # 3. Download + install infracost
            _infracost_install_cmd(),
            # 4. Init -> emit tf_init event
            f"{b} init -no-color 2>&1 | tee /tmp/_init.txt; rc=${{PIPESTATUS[0]}}; "
            f"python3 /tmp/_emit.py init $rc /tmp/_init.txt; true",
            # 5. Validate -> emit tf_validate event (non-fatal)
            f"{b} validate -no-color 2>&1 | tee /tmp/_validate.txt; "
            f"{b} validate -json -no-color > /tmp/_validate.json 2>&1; rc=$?; "
            f"python3 /tmp/_emit.py validate $rc /tmp/_validate.json; true",
            # 6. Plan + show JSON
            f"{b} plan -out=plan.out -no-color 2>&1 | tee /tmp/_plan.txt",
            f"{b} show -json plan.out > plan.json",
            # 7. tfsec: raw text first, then JSON (non-fatal)
            "tfsec . --no-color 2>/dev/null | tee /tmp/_tfsec.txt || true",
            "tfsec . --format json --out tfsec.json --no-color 2>/dev/null || true",
            # 8. infracost: raw text first, then JSON (non-fatal)
            "infracost breakdown --path . 2>/dev/null | sed '/^Errors:/,/^$/d' | tee /tmp/_infracost.txt || true",
            "infracost breakdown --path . --format json --out-file infracost.json 2>/dev/null || true",
            # 9. Post-process: emit plan/tfsec/infracost events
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
            *_tf_install_cmds(folder_config),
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
            *_tf_install_cmds(folder_config),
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
            *_tf_install_cmds(folder_config),
            f"{b} init -no-color",
            # Plan with -detailed-exitcode, capture exit code and emit drift event
            f"{b} plan -detailed-exitcode -no-color; rc=$?; "
            f"python3 /tmp/_emit.py drift $rc; exit $rc",
        ],
        timeout=folder_config.timeout,
        execution_target="codebuild",
    )


def resolve_report(folder_config: FolderConfig) -> ResolvedOrder:
    """Resolve report action — same commands as plan, but runs on Lambda (no CodeBuild)."""
    order = resolve_plan(folder_config)
    return ResolvedOrder(
        cmds=order.cmds,
        timeout=min(order.timeout, 600),
        execution_target="lambda",
    )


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
