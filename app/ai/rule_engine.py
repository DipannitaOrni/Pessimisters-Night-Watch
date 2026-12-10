"""Deterministic rule evaluation (Person 2). No LLM here, no I/O.

Public API
----------
get_required_facts(compiled_ruleset, include_event=True) -> set[str]
get_response_facts(compiled_ruleset, facts)              -> dict   (what goes in response["facts"])
evaluate_rules(compiled_ruleset, facts, event=None)      -> dict
"""
from __future__ import annotations

import unicodedata
from typing import Any

from .rule_schema import is_known_keyword

# ---- policy switches: the spec does not spell these two out (see notes) -------
DECISION_POLICY = "severity"   # "severity" (DECLINE>HOLD>APPROVE) | "last" | "first"
REASON_POLICY = "all"          # "all" matched rules' reasons | "winning" decision's rules only
_SEVERITY = {"APPROVE": 0, "HOLD": 1, "DECLINE": 2}

_MISSING = object()


def _jtype(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    return "object"


def _same(a: Any, b: Any) -> bool:
    """Strict JSON equality: same type AND same value (True != 1)."""
    ta, tb = _jtype(a), _jtype(b)
    if ta != tb:
        return False
    if ta == "array":
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if ta == "object":
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    return a == b


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s).lower()


# ---- fact lookup ----------------------------------------------------------
def _lookup(name: str, facts: dict, event: dict | None):
    if not is_known_keyword(name):
        return _MISSING                      # undefined keyword == missing
    if name in facts:
        v = facts[name]
        return _MISSING if v is None else v
    if name.startswith("event.") and event is not None:
        cur: Any = event
        for part in name[6:].split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return _MISSING
        return _MISSING if cur is None else cur
    return _MISSING


# ---- leaf ------------------------------------------------------------------
def evaluate_leaf(cond: dict, facts: dict, event: dict | None = None) -> bool:
    op = cond["op"]
    fv = _lookup(cond["fact"], facts, event)
    if op == "is_missing":
        return fv is _MISSING
    if fv is _MISSING:
        return False                         # every other op: missing -> false
    val = cond.get("value")
    if op == "eq":
        return _same(fv, val)
    if op == "neq":
        return _jtype(fv) == _jtype(val) and not _same(fv, val)
    if op in ("gt", "gte", "lt", "lte"):
        if _jtype(fv) != "number" or _jtype(val) != "number":
            return False
        return {"gt": fv > val, "gte": fv >= val, "lt": fv < val, "lte": fv <= val}[op]
    if op == "in":
        return isinstance(val, list) and any(_same(fv, x) for x in val)
    if op == "not_in":
        return isinstance(val, list) and not any(_same(fv, x) for x in val)
    if op == "contains_any":
        if not isinstance(fv, str) or not isinstance(val, list):
            return False
        hay = _norm(fv)
        return any(isinstance(x, str) and _norm(x) in hay for x in val)
    return False


def evaluate_condition(cond: dict, facts: dict, event: dict | None = None) -> bool:
    if "all" in cond:
        return all(evaluate_condition(c, facts, event) for c in cond["all"])
    if "any" in cond:
        return any(evaluate_condition(c, facts, event) for c in cond["any"])
    if "not" in cond:
        return not evaluate_condition(cond["not"], facts, event)
    return evaluate_leaf(cond, facts, event)


# ---- required / response facts --------------------------------------------
def _collect(cond: dict, out: set) -> None:
    if "all" in cond:
        for c in cond["all"]:
            _collect(c, out)
    elif "any" in cond:
        for c in cond["any"]:
            _collect(c, out)
    elif "not" in cond:
        _collect(cond["not"], out)
    else:
        out.add(cond["fact"])


def get_required_facts(compiled: dict, include_event: bool = True) -> set:
    """Keywords read by ENABLED rules (even rules a `stop` might skip).
    Undefined keywords are dropped: they are always missing."""
    names: set = set()
    for r in compiled.get("rules", []):
        if r.get("enabled", True):
            _collect(r["when"], names)
    names = {n for n in names if is_known_keyword(n)}
    if not include_event:
        names = {n for n in names if not n.startswith("event.")}
    return names


def get_response_facts(compiled: dict, facts: dict) -> dict:
    """The `facts` object of the HTTP response: every feature/built-in read by an
    enabled rule, null when missing. event.* fields are NOT echoed."""
    return {n: facts.get(n) for n in sorted(get_required_facts(compiled, include_event=False))}


# ---- ruleset evaluation ------------------------------------------------------
def evaluate_rules(compiled: dict, facts: dict, event: dict | None = None) -> dict:
    default = compiled.get("default", {"decision": "APPROVE", "reason": "NONE"})
    rules = [r for r in compiled.get("rules", []) if r.get("enabled", True)]
    rules.sort(key=lambda r: (r["priority"], r["id"]))

    matched: list = []
    for r in rules:
        if evaluate_condition(r["when"], facts, event):
            matched.append(r)
            if r["stop"]:
                break

    if not matched:
        return {
            "decision": default["decision"],
            "reason_codes": [default["reason"]] if default.get("reason") else ["NONE"],
            "matched_rules": [],
            "freeze_requested": False,
        }

    if DECISION_POLICY == "last":
        decision = matched[-1]["then"]["decision"]
    elif DECISION_POLICY == "first":
        decision = matched[0]["then"]["decision"]
    else:
        decision = max((m["then"]["decision"] for m in matched), key=_SEVERITY.__getitem__)

    pool = matched if REASON_POLICY == "all" else [m for m in matched if m["then"]["decision"] == decision]
    reasons: list = []
    for m in pool:
        rc = m["then"]["reason"]
        if rc != "NONE" and rc not in reasons:
            reasons.append(rc)
    if not reasons:
        reasons = ["NONE"]

    freeze = decision == "DECLINE" and any(
        m["then"]["decision"] == "DECLINE" and m["then"].get("freeze") for m in matched
    )
    return {
        "decision": decision,
        "reason_codes": reasons,
        "matched_rules": [m["id"] for m in matched],
        "freeze_requested": freeze,
    }
