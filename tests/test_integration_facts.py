from app.ai.rule_engine import get_required_facts, get_response_facts
from app.features.facts import calculate_facts
from tests.test_facts import CURRENT, SESSION
from app.ai.rule_schema import is_known_keyword
from app.features.facts import FEATURES

def test_every_keyword_implemented():
    missing = [k for k in ALL if k.startswith("f.") and k not in FEATURES]
    assert missing == [], missing
    
ALL = (["account.balance", "txn.hour", "txn.geo_is_home", "txn.amount_pct_of_monthly_avg",
        "counterparty.is_new", "counterparty.first_seen_days",
        "counterparty.confirmed_fraud", "counterparty.mins_since_beneficiary_add"]
  + [f"f.{n}" for n in """agents_90m bills_20m card_30m card_cnt_5m card_count_10m card_max_120m
      card_max_30m card_txn_15m cash_count_60m cash_max_45m cashouts_10m cp_senders_30m
      cust_amt_60m dev_big_60m dev_fail_30m dev_people_60m devices_60m failed_25m
      failed_logins_20m failed_logins_30m failed_logins_45m failed_logins_60m
      last_memo last_out_memo last_reset_method mins_since_device_change mins_since_fail
      mins_since_login mins_since_out mins_since_reset mins_since_sim_swap new_device
      out_cnt_60m out_count_10m out_count_15m out_count_20m out_count_25m out_count_30m
      out_new_sum_90m out_sum_30m_inc out_sum_15m out_sum_30m out_sum_60m out_sum_90m
      payers_60m senders_15m senders_to_cp_60m small_card_10m tr_max_60m""".split()])

def test_all_keywords_covered():
    assert len(ALL) == 57
    assert all(is_known_keyword(k) for k in ALL)
    out = calculate_facts(CURRENT, SESSION, set(ALL))
    assert set(ALL) <= set(out)

COMPILED = {
    "version": "R-2",
    "default": {"decision": "APPROVE", "reason": "NONE"},
    "rules": [
        {"id": "R-ATO-02", "priority": 10, "enabled": True,
         "when": {"all": [
             {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
             {"fact": "counterparty.is_new", "op": "eq", "value": True},
             {"any": [{"fact": "event.amount", "op": "gte", "value": 50000},
                      {"fact": "f.out_count_10m", "op": "gte", "value": 1}]}]},
         "then": {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True},
         "stop": True},
        {"id": "R-ATO-03", "priority": 20, "enabled": True,
         "when": {"all": [
             {"fact": "f.failed_logins_45m", "op": "gte", "value": 2},
             {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60}]},
         "then": {"decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False},
         "stop": False},
    ],
}

def test_night0_seq6_contract():
    required = get_required_facts(COMPILED)
    assert required == {"f.mins_since_sim_swap", "counterparty.is_new", "event.amount",
                        "f.out_count_10m", "f.failed_logins_45m"}
    facts = calculate_facts(CURRENT, SESSION, required)
    assert get_response_facts(COMPILED, facts) == {
        "f.mins_since_sim_swap": 15, "counterparty.is_new": True,
        "f.out_count_10m": 0, "f.failed_logins_45m": 2}