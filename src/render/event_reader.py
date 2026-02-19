"""Read order_events from the engine's DynamoDB table and group them."""

from __future__ import annotations

import os
from typing import Any

from src.common.dynamo import get_order_events


def read_events(trace_id: str, table_name: str = os.environ.get("ORDER_EVENTS_TABLE_NAME", "order_events")) -> dict[str, list[dict]]:
    """Read all order_events for a trace and group by order_name.

    Returns: {order_name: [event, event, ...]}
    """
    raw_events = get_order_events(trace_id, table_name=table_name)

    grouped: dict[str, list[dict]] = {}
    for ev in raw_events:
        # SK format is "order_name:epoch"
        sk = ev.get("sk", "")
        order_name = sk.rsplit(":", 1)[0] if ":" in sk else ev.get("order_name", "_unknown")
        grouped.setdefault(order_name, []).append(ev)

    return grouped


def extract_event_by_type(
    events: list[dict[str, Any]], event_type: str
) -> dict[str, Any] | None:
    """Find the first event of a given type in an order's event list."""
    for ev in events:
        if ev.get("event_type") == event_type:
            return ev
    return None
