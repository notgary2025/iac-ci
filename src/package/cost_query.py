"""Build AWS Cost Explorer queries from report config."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from src.common.models import CostReportConfig
from src.common.serialization import b64_encode


def build_cost_explorer_query(report_config: CostReportConfig) -> dict[str, Any]:
    """Build a Cost Explorer GetCostAndUsage query.

    Returns the CLI-compatible JSON structure.
    """
    today = datetime.utcnow().date()
    start_of_month = today.replace(day=1)

    query: dict[str, Any] = {
        "TimePeriod": {
            "Start": start_of_month.isoformat(),
            "End": today.isoformat(),
        },
        "Granularity": "DAILY",
        "Metrics": ["UnblendedCost"],
    }

    # Build filter from tags
    if report_config.filter.tags:
        tag_filters = []
        for key, value in report_config.filter.tags.items():
            tag_filters.append({
                "Tags": {
                    "Key": key,
                    "Values": [value],
                    "MatchOptions": ["EQUALS"],
                }
            })
        if len(tag_filters) == 1:
            query["Filter"] = tag_filters[0]
        else:
            query["Filter"] = {"And": tag_filters}

    # Build group by
    if report_config.group_by:
        query["GroupBy"] = []
        for gb in report_config.group_by:
            if "dimension" in gb:
                query["GroupBy"].append({
                    "Type": "DIMENSION",
                    "Key": gb["dimension"],
                })
            elif "tag" in gb:
                query["GroupBy"].append({
                    "Type": "TAG",
                    "Key": gb["tag"],
                })

    return query


def build_cost_commands(report_config: CostReportConfig) -> list[str]:
    """Build shell commands for a cost report.

    Returns cmds list ready for the engine.
    """
    query = build_cost_explorer_query(report_config)
    query_b64 = b64_encode(json.dumps(query))
    return [
        f"echo '{query_b64}' | base64 -d > /tmp/cost-query.json",
        "aws ce get-cost-and-usage --cli-input-json file:///tmp/cost-query.json > /tmp/cost-result.json",
    ]
