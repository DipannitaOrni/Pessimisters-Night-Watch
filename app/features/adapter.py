"""Compatibility layer between Person 3's facts engine and the integrated backend.

The backend owns Session and calls:
    History()
    History.append(event)
    History.events.get(seq)
    feature(name, event, session)

The calculation implementation remains in facts.py/history.py.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from .facts import BUILTINS, FEATURES, OUT, calculate_one
from .history import get_path, parse_ts

# Event families consumed by app.engine.
IN = {"SALARY_CREDIT", "REMITTANCE_IN"}
MONEY = set(OUT) | IN

# Compatibility names used by the integrated backend and its tests.
SPECS = FEATURES
dt = parse_ts
get = get_path

A = "account_id"
C = "customer.id"
D = "device_id"
K = "card_id"
P = "counterparty.account_id"


class History:
    """Sequence-ordered event history compatible with app.engine.Session."""

    def __init__(self) -> None:
        self.events: dict[int, dict[str, Any]] = {}
        self.index: dict[tuple[str, type, Any], list[tuple[Any, dict[str, Any]]]] = defaultdict(list)

    def append(self, event: dict[str, Any]) -> None:
        seq = event["seq"]
        # The engine processes events in sequence order and appends each
        # valid, non-duplicate event exactly once.
        self.events[seq] = event
        timestamp = dt(event["ts"])
        for key in (A, C, D, K, P):
            value = get(event, key)
            if value is not None and isinstance(value, (str, int, bool)):
                self.index[(key, type(value), value)].append((timestamp, event))

    def rows(self, event: dict[str, Any], key: str):
        """Return indexed (timestamp, event) rows sharing the event's key."""
        value = get(event, key)
        if value is None or not isinstance(value, (str, int, bool)):
            return []
        return self.index.get((key, type(value), value), [])


def _session_view(session: Any) -> dict[str, Any]:
    """Adapt either the integrated Session object or legacy dict session."""
    if isinstance(session, Mapping):
        return {
            "history": list(session.get("history", [])),
            "accounts": session.get("accounts", {}),
            "confirmed_fraud": session.get("confirmed_fraud", set()),
        }

    history_obj = getattr(session, "history", None)
    events = getattr(history_obj, "events", {})
    if isinstance(events, Mapping):
        history = list(events.values())
    else:
        history = list(events or [])

    return {
        "history": history,
        "accounts": getattr(session, "balances", {}),
        "confirmed_fraud": getattr(session, "fraud_payees", set()),
    }


def feature(name: str, event: dict[str, Any], session: Any):
    """Calculate one fact using the integrated backend's Session object."""
    return calculate_one(name, event, _session_view(session))


__all__ = [
    "History", "MONEY", "IN", "OUT", "feature", "dt", "get",
    "SPECS", "BUILTINS", "FEATURES", "A", "C", "D", "K", "P",
]
