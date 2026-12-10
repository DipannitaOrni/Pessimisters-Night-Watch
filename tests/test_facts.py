from app.features.facts import FEATURES, calculate_facts

CUST = {"id": "C-113", "segment": "SALARIED", "age_band": "26-35",
        "account_age_days": 1460, "last_active_days": 1,
        "avg_monthly_out": 30000, "home_geo": "Rajshahi"}


def ev(seq, type_, ts, **kw):
    return {"seq": seq, "type": type_, "ts": ts, "customer": CUST, **kw}


HISTORY = [
    ev(2, "LOGIN", "2026-12-10T22:40:00+06:00", device_id="D-1", geo="Dhaka", success=False),
    ev(3, "LOGIN", "2026-12-10T23:03:00+06:00", device_id="D-1", geo="Dhaka", success=False),
    ev(4, "SIM_SWAP", "2026-12-10T23:05:00+06:00"),
    ev(5, "BENEFICIARY_ADD", "2026-12-10T23:08:30+06:00",
       beneficiary={"account_id": "X-771", "bank": "EB", "name": "Rakib"}),
]

CURRENT = ev(6, "TRANSFER", "2026-12-10T23:20:00+06:00",
             account_id="A-113", amount=15000, rail="NPSB", device_id="D-ff02",
             geo="Dhaka", memo="invest bonus",
             counterparty={"account_id": "X-771", "bank": "EB", "name": "Rakib", "first_seen": None})

SESSION = {"history": HISTORY,
           "accounts": {"A-113": {"balance": 80000}},
           "confirmed_fraud": {"X-999"}}


def facts(*names, event=CURRENT, session=SESSION):
    return calculate_facts(event, session, set(names))


def test_leader_example():
    f = facts("f.failed_logins_45m", "f.mins_since_sim_swap", "counterparty.is_new",
              "account.balance", "txn.hour")
    assert f == {"f.failed_logins_45m": 2, "f.mins_since_sim_swap": 15,
                 "counterparty.is_new": True, "account.balance": 80000, "txn.hour": 23}


def test_builtins():
    f = facts("txn.geo_is_home", "txn.amount_pct_of_monthly_avg",
              "counterparty.confirmed_fraud", "counterparty.first_seen_days",
              "counterparty.mins_since_beneficiary_add")
    assert f["txn.geo_is_home"] is False          # Dhaka != Rajshahi
    assert f["txn.amount_pct_of_monthly_avg"] == 50
    assert f["counterparty.confirmed_fraud"] is False
    assert f["counterparty.first_seen_days"] is None
    assert f["counterparty.mins_since_beneficiary_add"] == 11  # 23:08:30 -> 23:20


def test_pct_with_zero_avg():
    cust = {**CURRENT["customer"], "avg_monthly_out": 0}
    cur = {**CURRENT, "customer": cust}
    assert facts("txn.amount_pct_of_monthly_avg", event=cur)["txn.amount_pct_of_monthly_avg"] == 1500000


def test_non_money_or_non_transfer_is_none():
    login = ev(7, "LOGIN", "2026-12-10T23:21:00+06:00", device_id="D-1", geo="Dhaka", success=True)
    f = facts("txn.hour", "account.balance", "counterparty.is_new", event=login)
    assert f == {"txn.hour": None, "account.balance": None, "counterparty.is_new": None}


def test_event_fields_and_unknown():
    f = facts("event.amount", "event.customer.segment", "event.merchant.country",
              "f.out_count_99m", "f.risk_score")
    assert f["event.amount"] == 15000
    assert f["event.customer.segment"] == "SALARIED"
    assert f["event.merchant.country"] is None
    assert f["f.out_count_99m"] is None
    assert f["f.risk_score"] is None


def test_confirmed_fraud_true():
    cur = {**CURRENT, "counterparty": {**CURRENT["counterparty"], "account_id": "X-999"}}
    assert facts("counterparty.confirmed_fraud", event=cur)["counterparty.confirmed_fraud"] is True


def test_table_has_all_windows():
    for n in (10, 15, 20, 25, 30):
        assert f"f.out_count_{n}m" in FEATURES
    for n in (15, 30, 60, 90):
        assert f"f.out_sum_{n}m" in FEATURES
    for n in (20, 30, 45, 60):
        assert f"f.failed_logins_{n}m" in FEATURES
    assert "f.out_count_5m" not in FEATURES

def test_night0_ooo_order():
    # history appended in seq order even though 4 arrived before 3
    f = calculate_facts(CURRENT, SESSION, {
        "f.mins_since_sim_swap", "counterparty.is_new",
        "f.out_count_10m", "f.failed_logins_45m"})
    assert f == {"f.mins_since_sim_swap": 15, "counterparty.is_new": True,
                 "f.out_count_10m": 0, "f.failed_logins_45m": 2}

def test_every_feature_runs_without_error():
    for name in FEATURES:
        facts(name)  # must not raise on a transfer
        facts(name, event=ev(8, "LOGIN", "2026-12-10T23:22:00+06:00",
                             device_id="D-1", geo="Dhaka", success=True))