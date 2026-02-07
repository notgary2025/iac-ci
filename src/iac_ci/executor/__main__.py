"""
CLI entry point for the executor.

Usage::

    python -m iac_ci.executor --spec-b64 <base64-encoded-buildspec>
    python -m iac_ci.executor --spec-file /path/to/buildspec.yaml
"""

import argparse
import base64
import json
import sys

import yaml

from iac_ci.executor.buildspec import BuildSpec
from iac_ci.executor.executor import BuildExecutor


def main():
    parser = argparse.ArgumentParser(
        description="IAC-CI unified build executor"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--spec-b64",
        help="Base64-encoded JSON buildspec",
    )
    group.add_argument(
        "--spec-file",
        help="Path to a YAML/JSON buildspec file",
    )
    parser.add_argument(
        "--working-dir",
        default="/tmp",
        help="Working directory (default: /tmp)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=900,
        help="Build timeout in seconds (default: 900)",
    )
    parser.add_argument(
        "--execution-id",
        help="Execution ID for logging",
    )

    args = parser.parse_args()

    # Load buildspec
    if args.spec_b64:
        raw = json.loads(base64.b64decode(args.spec_b64).decode("utf-8"))
    else:
        with open(args.spec_file, "r") as f:
            raw = yaml.safe_load(f)

    spec = BuildSpec.from_dict(raw)

    executor = BuildExecutor(
        buildspec=spec,
        working_dir=args.working_dir,
        build_timeout=args.timeout,
        execution_id=args.execution_id,
    )

    result = executor.run()

    print(json.dumps(result.to_dict(), indent=2))
    sys.exit(0 if result.status else 1)


if __name__ == "__main__":
    main()
