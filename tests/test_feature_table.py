"""tests/test_feature_table.py  (Person 3)

One test (or more) for every keyword in the Rule Language keyword table,
plus window boundaries, include-current rules, missing values and a
Night 0 replay. Uses only calculate_facts / calculate_one.
"""
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.features.facts import FEATURES, BUILTINS, calculate_facts, calculate_one

T = datetime.fromisoformat("2026-12-10T23:20:00+06:00")  # "now" for every test


def at(mins_before, secs_before=0):
    """Timestamp string `mins_before` minutes (+ secs) before T."""
    return (T - timedelta(minutes=mins_before, seconds=secs_before)).isoformat()


def cust(cid="C-1", **kw):
    base = {"id": cid, "segment": "SALARIED", "age_band": "26-35",
            "account_age_days": 1000, "last_active_days": 1,
            "avg_monthly_out": 20000, "home_geo": "Rajshahi"}
    base.update(kw)
    return base


_seq = [100]


def ev(type_, ts, cid="C-1", **kw):
    _seq[0] += 1
    return {"seq": _seq[0], "type": type_, "ts": ts, "customer": cust(cid), **kw}


def transfer(ts, acc="A-1", cid="C-1", payee="X-1", amount=1000, first_seen=None, **kw):
    return ev("TRANSFER", ts, cid, account_id=acc, amount=amount, rail="NPSB",
              device_id=kw.pop("device_id", "D-1"), geo=kw.pop("geo", "Dhaka"),
              counterparty={"account_id": payee, "bank": "B", "name": "N",
                            "first_seen": first_seen}, **kw)


def cashout(ts, acc="A-1", cid="C-1", agent="G-1", amount=1000, **kw):
    return ev("MFS_CASHOUT", ts, cid, account_id=acc, amount=amount, agent_id=agent,
              geo=kw.pop("geo", "Dhaka"), **kw)


def card(ts, card_id="K-1", acc="A-1", cid="C-1", amount=500):
    return ev("CARD_TXN", ts, cid, account_id=acc, amount=amount, card_id=card_id,
              merchant={"id": "M-1", "category": "GROCERY", "country": "BD"},
              entry_mode="ONLINE")


def bill(ts, acc="A-1", cid="C-1", amount=500):
    return ev("BILL_PAY", ts, cid, account_id=acc, amount=amount,
              biller_category="ELECTRICITY")


def login(ts, cid="C-1", device="D-1", success=False):
    return ev("LOGIN", ts, cid, device_id=device, geo="Dhaka", success=success)


def F(name, current, history, **session_kw):
    session = {"history": history, "accounts": {"A-1": {"balance": 50000}},
               "confirmed_fraud": set(), **session_kw}
    return calculate_facts(current, session, {name})[name]


def NOW_TRANSFER(**kw):
    return transfer(T.isoformat(), **kw)


# ---------------------------------------------------------------- coverage
KEYWORD_TABLE_FEATURES = {
    "f.agents_90m", "f.bills_20m", "f.card_30m", "f.card_cnt_5m", "f.card_count_10m",
    "f.card_max_120m", "f.card_max_30m", "f.card_txn_15m", "f.cash_count_60m",
    "f.cash_max_45m", "f.cashouts_10m", "f.cp_senders_30m", "f.cust_amt_60m",
    "f.dev_big_60m", "f.dev_fail_30m", "f.dev_people_60m", "f.devices_60m",
    "f.failed_25m", "f.failed_logins_20m", "f.failed_logins_30m",
    "f.failed_logins_45m", "f.failed_logins_60m", "f.last_memo", "f.last_out_memo",
    "f.last_reset_method", "f.mins_since_device_change", "f.mins_since_fail",
    "f.mins_since_login", "f.mins_since_out", "f.mins_since_reset",
    "f.mins_since_sim_swap", "f.new_device", "f.out_cnt_60m", "f.out_count_10m",
    "f.out_count_15m", "f.out_count_20m", "f.out_count_25m", "f.out_count_30m",
    "f.out_new_sum_90m", "f.out_sum_30m_inc", "f.out_sum_15m", "f.out_sum_30m",
    "f.out_sum_60m", "f.out_sum_90m", "f.payers_60m", "f.senders_15m",
    "f.senders_to_cp_60m", "f.small_card_10m", "f.tr_max_60m",
}
KEYWORD_TABLE_BUILTINS = {
    "account.balance", "txn.hour", "txn.geo_is_home", "txn.amount_pct_of_monthly_avg",
    "counterparty.is_new", "counterparty.first_seen_days",
    "counterparty.confirmed_fraud", "counterparty.mins_since_beneficiary_add",
}


def test_every_table_feature_is_implemented_and_nothing_extra():
    assert set(FEATURES) == KEYWORD_TABLE_FEATURES


def test_every_builtin_is_implemented():
    assert set(BUILTINS) == KEYWORD_TABLE_BUILTINS


@pytest.mark.parametrize("name", [
    "f.out_count_5m", "f.out_count_60m", "f.out_sum_10m", "f.failed_logins_10m",
    "f.failed_logins_90m", "f.risk_score", "txn.risk", "account.limit", "something",
])
def test_undefined_names_are_missing(name):
    hist = [transfer(at(1)), login(at(1))]
    assert F(name, NOW_TRANSFER(), hist) is None


# ---------------------------------------------------------------- windows
@pytest.mark.parametrize("n", [10, 15, 20, 25, 30])
def test_out_count_window_boundaries(n):
    hist = [
        transfer(at(n, 1)),           # t-W-1s: outside
        cashout(at(n)),               # t-W exactly: inside
        card(at(1)),                  # inside
        bill(at(0)),                  # == t: inside
    ]
    assert F(f"f.out_count_{n}m", NOW_TRANSFER(), hist) == 3


@pytest.mark.parametrize("n", [20, 30, 45, 60])
def test_failed_logins_window_boundaries(n):
    hist = [
        login(at(n, 1)),                       # outside
        login(at(n)),                          # boundary, inside
        login(at(2), success=True),            # success: not counted
        login(at(1), cid="C-2"),               # other customer
    ]
    assert F(f"f.failed_logins_{n}m", NOW_TRANSFER(), hist) == 1


def test_failed_25m_boundaries():
    hist = [login(at(25, 1)), login(at(25)), login(at(3))]
    assert F("f.failed_25m", NOW_TRANSFER(), hist) == 2


@pytest.mark.parametrize("name,w", [
    ("f.card_cnt_5m", 5), ("f.card_count_10m", 10),
    ("f.card_txn_15m", 15), ("f.card_30m", 30),
])
def test_card_counts(name, w):
    cur = card(T.isoformat(), card_id="K-1")
    hist = [
        card(at(w, 1)),                  # outside
        card(at(w)),                     # boundary
        card(at(1)),
        card(at(1), card_id="K-2"),      # other card
    ]
    assert F(name, cur, hist) == 2
    # current event never counts
    assert F(name, cur, []) == 0


def test_card_count_missing_when_current_has_no_card():
    assert F("f.card_30m", NOW_TRANSFER(), [card(at(1))]) is None


def test_events_after_current_ts_ignored():
    future = transfer((T + timedelta(minutes=1)).isoformat())
    assert F("f.out_count_10m", NOW_TRANSFER(), [future]) == 0


# ---------------------------------------------------------------- cash-outs
def test_agents_90m_includes_current_and_distinct():
    cur = cashout(T.isoformat(), agent="G-3")
    hist = [
        cashout(at(90, 1), agent="G-9"),   # outside
        cashout(at(90), agent="G-1"),
        cashout(at(10), agent="G-1"),      # duplicate agent
        cashout(at(5), agent="G-2"),
        cashout(at(5), acc="A-2", cid="C-2", agent="G-7"),  # other account
    ]
    assert F("f.agents_90m", cur, hist) == 3     # G-1, G-2, G-3(current)
    assert F("f.agents_90m", cashout(T.isoformat(), agent="G-1"), hist) == 2


def test_agents_90m_types_differ():
    cur = cashout(T.isoformat(), agent="1")
    hist = [cashout(at(1), agent=1)]
    assert F("f.agents_90m", cur, hist) == 2


def test_agents_90m_on_transfer_counts_only_history():
    hist = [cashout(at(1), agent="G-1")]
    assert F("f.agents_90m", NOW_TRANSFER(), hist) == 1


def test_cashouts_10m():
    hist = [cashout(at(10, 1)), cashout(at(10)), cashout(at(2)),
            cashout(at(2), acc="A-2", cid="C-2"), transfer(at(1))]
    assert F("f.cashouts_10m", cashout(T.isoformat()), hist) == 2


def test_cash_count_60m_keyed_by_customer():
    hist = [cashout(at(60)), cashout(at(30)), cashout(at(60, 1)),
            cashout(at(5), acc="A-2", cid="C-2")]
    assert F("f.cash_count_60m", NOW_TRANSFER(), hist) == 2


def test_cash_max_45m():
    cur = cashout(T.isoformat(), amount=99999)
    assert F("f.cash_max_45m", cur, []) is None
    hist = [cashout(at(46), amount=50000), cashout(at(45), amount=3000),
            cashout(at(1), amount=2000)]
    assert F("f.cash_max_45m", cur, hist) == 3000   # current excluded


# ---------------------------------------------------------------- bills
def test_bills_20m():
    hist = [bill(at(20)), bill(at(20, 1)), bill(at(0)), card(at(1))]
    assert F("f.bills_20m", bill(T.isoformat()), hist) == 2


# ---------------------------------------------------------------- card max / small
def test_card_max_30m_excludes_current():
    cur = card(T.isoformat(), amount=9000)
    assert F("f.card_max_30m", cur, []) is None
    hist = [card(at(31), amount=8000), card(at(30), amount=400), card(at(2), amount=300)]
    assert F("f.card_max_30m", cur, hist) == 400


def test_card_max_120m_includes_current():
    cur = card(T.isoformat(), amount=9000)
    assert F("f.card_max_120m", cur, []) == 9000
    hist = [card(at(120), amount=12000), card(at(121), amount=99000)]
    assert F("f.card_max_120m", cur, hist) == 12000
    assert F("f.card_max_120m", card(T.isoformat(), amount=10), hist) == 12000


def test_small_card_10m_at_most_100():
    hist = [card(at(1), amount=100), card(at(1), amount=101),
            card(at(1), amount=1), card(at(11), amount=5)]
    assert F("f.small_card_10m", card(T.isoformat(), amount=50), hist) == 2


# ---------------------------------------------------------------- payee side
def _payee_hist(w):
    return [
        transfer(at(w, 1), acc="A-9", cid="C-9", payee="X-1"),   # outside
        transfer(at(w), acc="A-2", cid="C-2", payee="X-1"),
        transfer(at(1), acc="A-2", cid="C-2", payee="X-1"),       # same sender again
        transfer(at(1), acc="A-3", cid="C-3", payee="X-1"),
        transfer(at(1), acc="A-4", cid="C-4", payee="X-2"),       # other payee
    ]


@pytest.mark.parametrize("name,w", [
    ("f.cp_senders_30m", 30), ("f.senders_15m", 15), ("f.senders_to_cp_60m", 60),
])
def test_senders_include_current(name, w):
    cur = NOW_TRANSFER(acc="A-1", payee="X-1")
    assert F(name, cur, _payee_hist(w)) == 3          # A-2, A-3, A-1(current)
    cur2 = NOW_TRANSFER(acc="A-2", cid="C-2", payee="X-1")
    assert F(name, cur2, _payee_hist(w)) == 2          # current already counted
    assert F(name, cur, []) == 1


def test_payers_60m_excludes_current():
    cur = NOW_TRANSFER(acc="A-1", payee="X-1")
    assert F("f.payers_60m", cur, _payee_hist(60)) == 2
    assert F("f.payers_60m", cur, []) == 0


def test_payee_features_missing_on_non_transfer():
    assert F("f.payers_60m", card(T.isoformat()), _payee_hist(60)) is None


# ---------------------------------------------------------------- account money
def test_out_cnt_60m():
    hist = [transfer(at(60)), cashout(at(30)), card(at(10)), bill(at(1)),
            transfer(at(60, 1)), transfer(at(1), acc="A-2", cid="C-2"),
            login(at(1))]
    assert F("f.out_cnt_60m", NOW_TRANSFER(), hist) == 4


@pytest.mark.parametrize("n", [15, 30, 60, 90])
def test_out_sum_n(n):
    hist = [transfer(at(n), amount=100), cashout(at(1), amount=20),
            card(at(1), amount=3), bill(at(n, 1), amount=9999)]
    assert F(f"f.out_sum_{n}m", NOW_TRANSFER(amount=5000), hist) == 123


def test_out_sum_zero_when_none():
    assert F("f.out_sum_30m", NOW_TRANSFER(), []) == 0


def test_out_sum_30m_inc_includes_current():
    hist = [transfer(at(30), amount=100), card(at(31), amount=7)]
    assert F("f.out_sum_30m_inc", NOW_TRANSFER(amount=5000), hist) == 5100
    assert F("f.out_sum_30m_inc", NOW_TRANSFER(amount=5000), []) == 5000


def test_out_new_sum_90m_only_new_payees():
    hist = [
        transfer(at(90), amount=100, first_seen=None),
        transfer(at(5), amount=20, first_seen="2025-01-01"),   # known payee
        transfer(at(91), amount=7, first_seen=None),           # outside
        cashout(at(1), amount=999),                            # not a transfer
    ]
    assert F("f.out_new_sum_90m", NOW_TRANSFER(amount=5000), hist) == 100


def test_tr_max_60m():
    cur = NOW_TRANSFER(amount=99999)
    assert F("f.tr_max_60m", cur, []) is None
    hist = [transfer(at(60), amount=700), transfer(at(61), amount=9000),
            cashout(at(1), amount=8000)]
    assert F("f.tr_max_60m", cur, hist) == 700


# ---------------------------------------------------------------- customer side
def test_cust_amt_60m_transfers_only_logins_skipped():
    hist = [transfer(at(60), amount=100), login(at(1)),
            cashout(at(1), amount=999), transfer(at(61), amount=5),
            transfer(at(1), acc="A-2", cid="C-2", amount=77)]
    assert F("f.cust_amt_60m", NOW_TRANSFER(amount=1000), hist) == 100


def test_devices_60m():
    hist = [login(at(60), device="D-1"), login(at(5), device="D-2"),
            login(at(4), device="D-2", success=True), login(at(61), device="D-9"),
            login(at(1), cid="C-2", device="D-8")]
    assert F("f.devices_60m", NOW_TRANSFER(), hist) == 2


# ---------------------------------------------------------------- device side
def test_dev_big_60m_at_least_10000():
    cur = NOW_TRANSFER(device_id="D-1")
    hist = [transfer(at(1), amount=10000, device_id="D-1"),
            cashout(at(1), amount=10001, device_id="D-1"),
            transfer(at(1), amount=9999, device_id="D-1"),
            transfer(at(61), amount=50000, device_id="D-1"),
            transfer(at(1), amount=50000, device_id="D-2")]
    assert F("f.dev_big_60m", cur, hist) == 2


def test_dev_fail_30m():
    cur = login(T.isoformat(), device="D-1")
    hist = [login(at(30), device="D-1"), login(at(1), device="D-1", cid="C-2"),
            login(at(1), device="D-1", success=True), login(at(31), device="D-1"),
            login(at(1), device="D-2")]
    assert F("f.dev_fail_30m", cur, hist) == 2   # different customers still count


def test_dev_people_60m():
    cur = NOW_TRANSFER(device_id="D-1")
    hist = [login(at(5), cid="C-2", device="D-1"),
            transfer(at(5), acc="A-3", cid="C-3", device_id="D-1"),
            login(at(5), cid="C-2", device="D-1"),
            login(at(61), cid="C-9", device="D-1"),
            login(at(5), cid="C-4", device="D-2")]
    assert F("f.dev_people_60m", cur, hist) == 2


def test_device_feature_missing_when_current_has_no_device():
    assert F("f.dev_big_60m", card(T.isoformat()), []) is None


# ---------------------------------------------------------------- latest-value
def test_last_memo():
    cur = NOW_TRANSFER(memo="now")
    assert F("f.last_memo", cur, []) is None
    hist = [transfer(at(500), memo="old"), cashout(at(1), memo="cash")]
    assert F("f.last_memo", cur, hist) == "old"          # cash-outs not counted
    hist.append(transfer(at(1)))                         # latest has no memo
    assert F("f.last_memo", cur, hist) is None
    hist.append(transfer(at(0), memo=""))                # empty string is present
    assert F("f.last_memo", cur, hist) == ""


def test_last_out_memo():
    hist = [transfer(at(5), memo="t"), cashout(at(1), memo="cash")]
    assert F("f.last_out_memo", NOW_TRANSFER(), hist) == "cash"
    hist.append(cashout(at(0), memo=None))
    assert F("f.last_out_memo", NOW_TRANSFER(), hist) is None


def test_last_reset_method():
    hist = [ev("PASSWORD_RESET", at(100), device_id="D-1", method="SMS_OTP"),
            ev("PASSWORD_RESET", at(3), device_id="D-1", method="CALL_CENTER"),
            ev("PASSWORD_RESET", at(1), "C-2", device_id="D-1", method="X")]
    assert F("f.last_reset_method", NOW_TRANSFER(), hist) == "CALL_CENTER"
    assert F("f.last_reset_method", NOW_TRANSFER(), []) is None


def test_new_device():
    hist = [ev("DEVICE_CHANGE", at(50), old_device_id="D-0", new_device_id="D-1"),
            ev("DEVICE_CHANGE", at(10), old_device_id="D-1", new_device_id="D-5")]
    assert F("f.new_device", NOW_TRANSFER(), hist) == "D-5"
    assert F("f.new_device", NOW_TRANSFER(), []) is None


# ---------------------------------------------------------------- minutes-since
@pytest.mark.parametrize("name,make", [
    ("f.mins_since_sim_swap", lambda ts: ev("SIM_SWAP", ts)),
    ("f.mins_since_device_change",
     lambda ts: ev("DEVICE_CHANGE", ts, old_device_id="a", new_device_id="b")),
    ("f.mins_since_reset", lambda ts: ev("PASSWORD_RESET", ts, device_id="D", method="SMS_OTP")),
    ("f.mins_since_fail", lambda ts: login(ts, success=False)),
    ("f.mins_since_login", lambda ts: login(ts, success=True)),
    ("f.mins_since_out", lambda ts: bill(ts)),
])
def test_mins_since_family(name, make):
    cur = NOW_TRANSFER()
    assert F(name, cur, []) is None
    hist = [make(at(300)), make(at(7, 59))]       # latest: 7m59s -> 7
    assert F(name, cur, hist) == 7
    assert F(name, cur, [make(at(0))]) == 0
    assert F(name, cur, [make(at(1000))]) == 1000  # no window cap


def test_mins_since_login_ignores_failed_and_vice_versa():
    hist = [login(at(10), success=True), login(at(2), success=False)]
    assert F("f.mins_since_login", NOW_TRANSFER(), hist) == 10
    assert F("f.mins_since_fail", NOW_TRANSFER(), hist) == 2


def test_mins_since_other_customer_ignored():
    hist = [ev("SIM_SWAP", at(3), "C-2")]
    assert F("f.mins_since_sim_swap", NOW_TRANSFER(), hist) is None


def test_mins_since_out_counts_all_four_kinds_same_account():
    hist = [card(at(9)), transfer(at(4), acc="A-2", cid="C-2")]
    assert F("f.mins_since_out", NOW_TRANSFER(), hist) == 9


# ---------------------------------------------------------------- built-ins
def test_account_balance_money_out_only():
    assert F("account.balance", NOW_TRANSFER(), []) == 50000
    sal = ev("SALARY_CREDIT", T.isoformat(), account_id="A-1", amount=1, source="X")
    assert F("account.balance", sal, []) is None
    assert F("account.balance", login(T.isoformat()), []) is None


def test_txn_hour():
    assert F("txn.hour", NOW_TRANSFER(), []) == 23
    assert F("txn.hour", transfer("2026-12-11T00:59:59+06:00"), []) == 0
    assert F("txn.hour", login(T.isoformat()), []) is None


def test_geo_is_home():
    assert F("txn.geo_is_home", NOW_TRANSFER(geo="Rajshahi"), []) is True
    assert F("txn.geo_is_home", NOW_TRANSFER(geo="rajshahi"), []) is False  # exact match
    assert F("txn.geo_is_home", card(T.isoformat()), []) is None           # no geo
    assert F("txn.geo_is_home", login(T.isoformat()), []) is None          # not money-out


def test_amount_pct_of_monthly_avg():
    assert F("txn.amount_pct_of_monthly_avg", NOW_TRANSFER(amount=15000), []) == 75
    assert F("txn.amount_pct_of_monthly_avg", NOW_TRANSFER(amount=1), []) == 0  # floor
    zero = NOW_TRANSFER(amount=300)
    zero["customer"] = cust(avg_monthly_out=0)
    assert F("txn.amount_pct_of_monthly_avg", zero, []) == 30000   # max(1, 0)


def test_is_new_and_first_seen_days():
    new = NOW_TRANSFER(first_seen=None)
    old = NOW_TRANSFER(first_seen="2026-12-01")
    assert F("counterparty.is_new", new, []) is True
    assert F("counterparty.is_new", old, []) is False
    assert F("counterparty.first_seen_days", new, []) is None
    assert F("counterparty.first_seen_days", old, []) == 9
    assert F("counterparty.first_seen_days", NOW_TRANSFER(first_seen="2026-12-10"), []) == 0
