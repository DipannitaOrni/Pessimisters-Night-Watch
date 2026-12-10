"""features/facts.py  (Person 3)

calculate_facts(event, session, required_facts) -> {fact_name: value or None}

Assumed session shape (confirm with P1/P4):
  session["history"]         earlier processed events, seq order, full payloads
  session["accounts"]        {account_id: {"balance": int}}   (available balance)
  session["confirmed_fraud"] set of payee account ids
"""
from .history import (
    compute_feature, days_since_dhaka, dhaka_hour, get_path, parse_ts,
)

OUT = ["TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"]
MONEY_OUT = set(OUT)


# ---------- filters ----------
def _is_int(a):
    return isinstance(a, int) and not isinstance(a, bool)


def _failed(e):
    return e.get("success") is False


def _ok(e):
    return e.get("success") is True


def _big(e):
    return _is_int(e.get("amount")) and e["amount"] >= 10000


def _small(e):
    return _is_int(e.get("amount")) and e["amount"] <= 100


def _new_payee(e):
    return get_path(e, "counterparty.first_seen") is None


def S(types, key, window, agg, field=None, cur=False, flt=None):
    return {"types": types, "key": key, "window": window, "agg": agg,
            "field": field, "include_current": cur, "filter": flt}


# ---------- feature table: keyword -> spec ----------
FEATURES = {
    # MFS cash-outs
    "f.agents_90m": S(["MFS_CASHOUT"], "account_id", 90, "distinct", "agent_id", cur=True),
    "f.cashouts_10m": S(["MFS_CASHOUT"], "account_id", 10, "count"),
    "f.cash_count_60m": S(["MFS_CASHOUT"], "customer.id", 60, "count"),
    "f.cash_max_45m": S(["MFS_CASHOUT"], "account_id", 45, "max", "amount"),
    # bills
    "f.bills_20m": S(["BILL_PAY"], "account_id", 20, "count"),
    # cards
    "f.card_cnt_5m": S(["CARD_TXN"], "card_id", 5, "count"),
    "f.card_count_10m": S(["CARD_TXN"], "card_id", 10, "count"),
    "f.card_txn_15m": S(["CARD_TXN"], "card_id", 15, "count"),
    "f.card_30m": S(["CARD_TXN"], "card_id", 30, "count"),
    "f.card_max_30m": S(["CARD_TXN"], "card_id", 30, "max", "amount"),
    "f.card_max_120m": S(["CARD_TXN"], "card_id", 120, "max", "amount", cur=True),
    "f.small_card_10m": S(["CARD_TXN"], "card_id", 10, "count", flt=_small),
    # payee-side (transfers)
    "f.cp_senders_30m": S(["TRANSFER"], "counterparty.account_id", 30, "distinct", "account_id", cur=True),
    "f.senders_15m": S(["TRANSFER"], "counterparty.account_id", 15, "distinct", "account_id", cur=True),
    "f.senders_to_cp_60m": S(["TRANSFER"], "counterparty.account_id", 60, "distinct", "account_id", cur=True),
    "f.payers_60m": S(["TRANSFER"], "counterparty.account_id", 60, "distinct", "account_id"),
    # account-side money
    "f.out_cnt_60m": S(OUT, "account_id", 60, "count"),
    "f.out_sum_30m_inc": S(OUT, "account_id", 30, "sum", "amount", cur=True),
    "f.out_new_sum_90m": S(["TRANSFER"], "account_id", 90, "sum", "amount", flt=_new_payee),
    "f.tr_max_60m": S(["TRANSFER"], "account_id", 60, "max", "amount"),
    # customer-side
    "f.cust_amt_60m": S(["TRANSFER", "LOGIN"], "customer.id", 60, "sum", "amount"),
    "f.failed_25m": S(["LOGIN"], "customer.id", 25, "count", flt=_failed),
    "f.devices_60m": S(["LOGIN"], "customer.id", 60, "distinct", "device_id"),
    # device-side
    "f.dev_big_60m": S(["TRANSFER", "MFS_CASHOUT"], "device_id", 60, "count", flt=_big),
    "f.dev_fail_30m": S(["LOGIN"], "device_id", 30, "count", flt=_failed),
    "f.dev_people_60m": S(["LOGIN", "TRANSFER"], "device_id", 60, "distinct", "customer.id"),
    # latest-value features
    "f.last_memo": S(["TRANSFER"], "account_id", None, "latest", "memo"),
    "f.last_out_memo": S(["TRANSFER", "MFS_CASHOUT"], "account_id", None, "latest", "memo"),
    "f.last_reset_method": S(["PASSWORD_RESET"], "customer.id", None, "latest", "method"),
    "f.new_device": S(["DEVICE_CHANGE"], "customer.id", None, "latest", "new_device_id"),
    # minutes-since features
    "f.mins_since_device_change": S(["DEVICE_CHANGE"], "customer.id", None, "mins_since"),
    "f.mins_since_fail": S(["LOGIN"], "customer.id", None, "mins_since", flt=_failed),
    "f.mins_since_login": S(["LOGIN"], "customer.id", None, "mins_since", flt=_ok),
    "f.mins_since_out": S(OUT, "account_id", None, "mins_since"),
    "f.mins_since_reset": S(["PASSWORD_RESET"], "customer.id", None, "mins_since"),
    "f.mins_since_sim_swap": S(["SIM_SWAP"], "customer.id", None, "mins_since"),
}

# window families: only the listed N exist; any other N is missing (None)
for _n in (10, 15, 20, 25, 30):
    FEATURES[f"f.out_count_{_n}m"] = S(OUT, "account_id", _n, "count")
for _n in (15, 30, 60, 90):
    FEATURES[f"f.out_sum_{_n}m"] = S(OUT, "account_id", _n, "sum", "amount")
for _n in (20, 30, 45, 60):
    FEATURES[f"f.failed_logins_{_n}m"] = S(["LOGIN"], "customer.id", _n, "count", flt=_failed)


# ---------- built-in facts ----------
def _first_seen(event):
    return get_path(event, "counterparty.first_seen")


def _mins_since_beneficiary_add(event, history):
    cust = get_path(event, "customer.id")
    payee = get_path(event, "counterparty.account_id")
    if cust is None or payee is None:
        return None
    t = parse_ts(event["ts"])
    latest = None
    for h in history:
        if h.get("seq") == event.get("seq") or h.get("type") != "BENEFICIARY_ADD":
            continue
        if get_path(h, "customer.id") != cust:
            continue
        if get_path(h, "beneficiary.account_id") != payee:
            continue
        if parse_ts(h["ts"]) <= t:
            latest = h
    if latest is None:
        return None
    return int((t - parse_ts(latest["ts"])).total_seconds() // 60)


def _builtin(name, event, session, history):
    etype = event.get("type")
    money_out = etype in MONEY_OUT
    is_transfer = etype == "TRANSFER"

    if name == "account.balance":
        if not money_out:
            return None
        acc = (session.get("accounts") or {}).get(event.get("account_id"))
        return acc.get("balance") if isinstance(acc, dict) else acc
    if name == "txn.hour":
        return dhaka_hour(event["ts"]) if money_out else None
    if name == "txn.geo_is_home":
        geo = event.get("geo")
        home = get_path(event, "customer.home_geo")
        if not money_out or geo is None or home is None:
            return None
        return geo == home
    if name == "txn.amount_pct_of_monthly_avg":
        amt = event.get("amount")
        if not money_out or not _is_int(amt):
            return None
        avg = get_path(event, "customer.avg_monthly_out") or 0
        return amt * 100 // max(1, avg)
    if name == "counterparty.is_new":
        return (_first_seen(event) is None) if is_transfer else None
    if name == "counterparty.first_seen_days":
        fs = _first_seen(event)
        if not is_transfer or fs is None:
            return None
        return days_since_dhaka(fs, event["ts"])
    if name == "counterparty.confirmed_fraud":
        if not is_transfer:
            return None
        payee = get_path(event, "counterparty.account_id")
        return payee in (session.get("confirmed_fraud") or set())
    if name == "counterparty.mins_since_beneficiary_add":
        return _mins_since_beneficiary_add(event, history) if is_transfer else None
    raise KeyError(name)


BUILTINS = {
    "account.balance", "txn.hour", "txn.geo_is_home",
    "txn.amount_pct_of_monthly_avg", "counterparty.is_new",
    "counterparty.first_seen_days", "counterparty.confirmed_fraud",
    "counterparty.mins_since_beneficiary_add",
}


# ---------- router ----------
def calculate_one(name, event, session, history=None):
    if history is None:
        history = session.get("history", [])
    if name.startswith("event."):
        return get_path(event, name[len("event."):])
    if name in BUILTINS:
        return _builtin(name, event, session, history)
    spec = FEATURES.get(name)
    if spec is not None:
        return compute_feature(spec, event, history)
    return None  # not in the keyword table -> missing


def calculate_facts(event, session, required_facts):
    history = session.get("history", [])
    return {name: calculate_one(name, event, session, history)
            for name in required_facts}