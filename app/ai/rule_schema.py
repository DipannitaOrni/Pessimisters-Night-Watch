"""Compiled-rule structure, keyword table and validation (Person 2).

Compiled rule:
  {"id": str, "when": condition, "then": {"decision","reason","freeze"}, "stop": bool}
condition: {"fact","op","value"} | {"all":[..]} | {"any":[..]} | {"not": cond}
"""
from __future__ import annotations

DECISIONS = {"APPROVE", "HOLD", "DECLINE"}
REASONS = {
    "ACCOUNT_TAKEOVER", "MULE_ACTIVITY", "SOCIAL_ENGINEERING_SCAM",
    "CARD_TESTING", "DORMANT_REACTIVATION", "NONE",
}
OPERATORS = {
    "eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in",
    "contains_any", "is_missing",
}

BUILTIN_FACTS = {
    "account.balance", "txn.hour", "txn.geo_is_home",
    "txn.amount_pct_of_monthly_avg", "counterparty.is_new",
    "counterparty.first_seen_days", "counterparty.confirmed_fraud",
    "counterparty.mins_since_beneficiary_add",
}

FEATURES = {
    "f.agents_90m", "f.bills_20m", "f.card_30m", "f.card_cnt_5m",
    "f.card_count_10m", "f.card_max_120m", "f.card_max_30m", "f.card_txn_15m",
    "f.cash_count_60m", "f.cash_max_45m", "f.cashouts_10m", "f.cp_senders_30m",
    "f.cust_amt_60m", "f.dev_big_60m", "f.dev_fail_30m", "f.dev_people_60m",
    "f.devices_60m", "f.failed_25m",
    *{f"f.failed_logins_{n}m" for n in (20, 30, 45, 60)},
    "f.last_memo", "f.last_out_memo", "f.last_reset_method",
    "f.mins_since_device_change", "f.mins_since_fail", "f.mins_since_login",
    "f.mins_since_out", "f.mins_since_reset", "f.mins_since_sim_swap",
    "f.new_device", "f.out_cnt_60m",
    *{f"f.out_count_{n}m" for n in (10, 15, 20, 25, 30)},
    "f.out_new_sum_90m", "f.out_sum_30m_inc",
    *{f"f.out_sum_{n}m" for n in (15, 30, 60, 90)},
    "f.payers_60m", "f.senders_15m", "f.senders_to_cp_60m",
    "f.small_card_10m", "f.tr_max_60m",
}

EVENT_FIELDS = [
    "event.type", "event.amount", "event.account_id", "event.customer.id",
    "event.customer.segment", "event.customer.age_band",
    "event.customer.account_age_days", "event.customer.last_active_days",
    "event.customer.avg_monthly_out", "event.customer.home_geo", "event.geo",
    "event.device_id", "event.rail", "event.memo",
    "event.counterparty.account_id", "event.counterparty.bank",
    "event.counterparty.name", "event.counterparty.first_seen",
    "event.agent_id", "event.card_id", "event.merchant.id",
    "event.merchant.category", "event.merchant.country", "event.entry_mode",
    "event.biller_category", "event.source", "event.source_country",
    "event.success", "event.old_device_id", "event.new_device_id",
    "event.method", "event.beneficiary.account_id", "event.beneficiary.bank",
    "event.beneficiary.name", "event.ref_seq", "event.verdict",
]

KNOWN_NON_EVENT = BUILTIN_FACTS | FEATURES


class SchemaError(ValueError):
    pass


def is_known_keyword(name: str) -> bool:
    """event.<anything> is addressable; everything else must be in the table."""
    return name.startswith("event.") or name in KNOWN_NON_EVENT


def _check_json_value(v):
    # Rule Language §1.4: all numeric values are whole numbers, with strict
    # JSON types. Do not coerce booleans, strings, or floating-point values.
    if v is None or type(v) in (bool, int, str):
        return
    if isinstance(v, list):
        for x in v:
            _check_json_value(x)
        return
    if isinstance(v, dict) and all(isinstance(k, str) for k in v):
        for x in v.values():
            _check_json_value(x)
        return
    raise SchemaError("value must be JSON with integer numbers")


def _check_cond(c, depth=0):
    if not isinstance(c, dict):
        raise SchemaError(f"condition not an object: {c!r}")
    keys = set(c)
    if keys == {"all"} or keys == {"any"}:
        k = next(iter(keys))
        if not isinstance(c[k], list):
            raise SchemaError(f"{k} must be a list")
        for ch in c[k]:
            _check_cond(ch, depth + 1)
    elif keys == {"not"}:
        _check_cond(c["not"], depth + 1)
    elif keys == {"fact", "op", "value"} or keys == {"fact", "op"}:
        if not isinstance(c["fact"], str) or not c["fact"]:
            raise SchemaError("fact must be a string")
        op = c["op"]
        if op not in OPERATORS:
            raise SchemaError(f"unknown operator {op!r}")
        if op != "is_missing" and "value" not in c:
            raise SchemaError(f"{op} requires a value")
        v = c.get("value")
        if op != "is_missing":
            _check_json_value(v)
        if op in ("in", "not_in") and not isinstance(v, list):
            raise SchemaError(f"{op} needs a list value")
        if op == "contains_any" and not (
            isinstance(v, list) and all(isinstance(x, str) for x in v)
        ):
            raise SchemaError("contains_any needs a list of strings")
        if op in ("gt", "gte", "lt", "lte") and (
            type(v) is not int
        ):
            raise SchemaError(f"{op} needs an integer value")
    else:
        raise SchemaError(f"bad condition keys: {sorted(keys)}")


def validate_compiled_rule(r: dict) -> dict:
    """Raise SchemaError if structurally wrong; return the rule."""
    if not isinstance(r, dict):
        raise SchemaError("rule not an object")
    if "when" not in r or "then" not in r or "stop" not in r:
        raise SchemaError("rule needs when/then/stop")
    _check_cond(r["when"])
    t = r["then"]
    if not isinstance(t, dict):
        raise SchemaError("then must be an object")
    if t.get("decision") not in DECISIONS:
        raise SchemaError(f"bad decision {t.get('decision')!r}")
    if t.get("reason") not in REASONS:
        raise SchemaError(f"bad reason {t.get('reason')!r}")
    if not isinstance(t.get("freeze", False), bool):
        raise SchemaError("freeze must be boolean")
    if not isinstance(r["stop"], bool):
        raise SchemaError("stop must be boolean")
    return r


def normalize_rule(r: dict) -> dict:
    """Canonical form: freeze only on DECLINE, always a bool."""
    t = r["then"]
    freeze = bool(t.get("freeze", False)) and t["decision"] == "DECLINE"
    return {
        "when": r["when"],
        "then": {"decision": t["decision"], "reason": t["reason"], "freeze": freeze},
        "stop": r["stop"],
    }


def never_matches() -> dict:
    """Placeholder condition used for disabled rules."""
    return {"any": []}
