from app.ai.rule_engine import get_required_facts, get_response_facts
from app.features.facts import calculate_facts
from tests.test_facts import CURRENT, SESSION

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