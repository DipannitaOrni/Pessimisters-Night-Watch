from app.features.history import (
    compute_feature, mins_between, dhaka_hour, days_since_dhaka,
)

OUT = ["TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"]
T = "2026-12-10T23:20:00+06:00"


def ev(seq, type_, ts, **kw):
    return {"seq": seq, "type": type_, "ts": ts, **kw}


def out_count(n):
    return {"types": OUT, "key": "account_id", "window": n,
            "include_current": False, "agg": "count"}


CURRENT = ev(10, "TRANSFER", T, account_id="A-1", amount=500)


def test_window_includes_both_ends():
    hist = [
        ev(1, "TRANSFER", "2026-12-10T23:09:59+06:00", account_id="A-1"),  # t-10m01s: out
        ev(2, "TRANSFER", "2026-12-10T23:10:00+06:00", account_id="A-1"),  # t-10m: in
        ev(3, "TRANSFER", "2026-12-10T23:20:00+06:00", account_id="A-1"),  # == t: in
    ]
    assert compute_feature(out_count(10), CURRENT, hist) == 2


def test_other_account_not_counted():
    hist = [ev(1, "TRANSFER", "2026-12-10T23:15:00+06:00", account_id="A-2")]
    assert compute_feature(out_count(10), CURRENT, hist) == 0


def test_count_empty_is_zero_max_empty_is_none():
    assert compute_feature(out_count(10), CURRENT, []) == 0
    spec = {"types": ["TRANSFER"], "key": "account_id", "window": 60,
            "include_current": False, "agg": "max", "field": "amount"}
    assert compute_feature(spec, CURRENT, []) is None


def test_missing_key_on_current_event_is_none():
    cur = ev(10, "TRANSFER", T, amount=5)  # no account_id
    assert compute_feature(out_count(10), cur, []) is None


def test_include_current():
    spec = {"types": ["CARD_TXN"], "key": "card_id", "window": 120,
            "include_current": True, "agg": "max", "field": "amount"}
    cur = ev(10, "CARD_TXN", T, card_id="K-1", amount=900)
    hist = [ev(1, "CARD_TXN", "2026-12-10T22:30:00+06:00", card_id="K-1", amount=300)]
    assert compute_feature(spec, cur, hist) == 900
    spec["include_current"] = False
    assert compute_feature(spec, cur, hist) == 300


def test_current_event_in_history_not_double_counted():
    hist = [CURRENT]
    assert compute_feature(out_count(10), CURRENT, hist) == 0


def test_mins_since_rounds_down():
    spec = {"types": ["SIM_SWAP"], "key": "customer.id", "window": None,
            "include_current": False, "agg": "mins_since"}
    cur = ev(10, "TRANSFER", T, customer={"id": "C-1"})
    hist = [ev(2, "SIM_SWAP", "2026-12-10T23:00:30+06:00", customer={"id": "C-1"})]
    assert compute_feature(spec, cur, hist) == 19  # 19m30s -> 19
    assert compute_feature(spec, cur, []) is None


def test_failed_logins_filter():
    spec = {"types": ["LOGIN"], "key": "customer.id", "window": 45,
            "include_current": False, "agg": "count",
            "filter": lambda e: e.get("success") is False}
    cur = ev(10, "TRANSFER", T, customer={"id": "C-1"})
    hist = [
        ev(1, "LOGIN", "2026-12-10T22:34:00+06:00", customer={"id": "C-1"}, success=False),
        ev(2, "LOGIN", "2026-12-10T23:03:00+06:00", customer={"id": "C-1"}, success=False),
        ev(3, "LOGIN", "2026-12-10T23:04:00+06:00", customer={"id": "C-1"}, success=True),
    ]
    assert compute_feature(spec, cur, hist) == 1  # 22:34 is outside 45m (window starts 22:35)


def test_distinct_and_sum_and_latest():
    cur = ev(10, "MFS_CASHOUT", T, account_id="A-1", agent_id="G1", amount=100)
    hist = [
        ev(1, "MFS_CASHOUT", "2026-12-10T23:00:00+06:00", account_id="A-1", agent_id="G1", amount=50),
        ev(2, "MFS_CASHOUT", "2026-12-10T23:05:00+06:00", account_id="A-1", agent_id="G2", amount=70, memo="x"),
    ]
    agents = {"types": ["MFS_CASHOUT"], "key": "account_id", "window": 90,
              "include_current": True, "agg": "distinct", "field": "agent_id"}
    assert compute_feature(agents, cur, hist) == 2
    total = {"types": ["MFS_CASHOUT"], "key": "account_id", "window": 30,
             "include_current": False, "agg": "sum", "field": "amount"}
    assert compute_feature(total, cur, hist) == 120
    last_memo = {"types": ["MFS_CASHOUT"], "key": "account_id", "window": None,
                 "include_current": False, "agg": "latest", "field": "memo"}
    assert compute_feature(last_memo, cur, hist) == "x"
    hist.append(ev(3, "MFS_CASHOUT", "2026-12-10T23:10:00+06:00", account_id="A-1", agent_id="G2"))
    assert compute_feature(last_memo, cur, hist) is None  # latest event has no memo


def test_time_helpers():
    assert mins_between("2026-12-10T23:00:00+06:00", "2026-12-10T23:19:59+06:00") == 19
    assert dhaka_hour("2026-12-10T23:20:00+06:00") == 23
    assert dhaka_hour("2026-12-10T17:20:00+00:00") == 23  # UTC input -> Dhaka clock
    assert days_since_dhaka("2026-12-08", "2026-12-10T00:05:00+06:00") == 2