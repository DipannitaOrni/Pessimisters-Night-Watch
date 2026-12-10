import asyncio, json
import pytest
from app.ai.rule_engine import (evaluate_leaf, evaluate_rules, get_required_facts,
                                get_response_facts)
from app.ai.compiler import compile_rules, extract_outcome, CompilationFailed, _lint
from app.ai.rule_schema import validate_compiled_rule, SchemaError
import app.ai.rule_engine as eng

L = lambda f, op, v=None: {"fact": f, "op": op, "value": v}

def test_bool_is_not_number():
    assert not evaluate_leaf(L("counterparty.is_new", "eq", 1), {"counterparty.is_new": True})
    assert evaluate_leaf(L("counterparty.is_new", "eq", True), {"counterparty.is_new": True})
    assert not evaluate_leaf(L("f.out_count_10m", "gte", 1), {"f.out_count_10m": True})

def test_missing_semantics():
    assert not evaluate_leaf(L("f.tr_max_60m", "neq", 5), {})
    assert not evaluate_leaf(L("f.tr_max_60m", "not_in", [1]), {"f.tr_max_60m": None})
    assert evaluate_leaf(L("f.tr_max_60m", "is_missing"), {"f.tr_max_60m": None})
    assert evaluate_leaf(L("f.last_memo", "is_missing"), {})
    assert not evaluate_leaf(L("f.last_memo", "is_missing"), {"f.last_memo": ""})   # "" is present
    assert not evaluate_leaf(L("f.nonexistent", "gte", 0), {"f.nonexistent": 5})     # undefined -> missing

def test_not_flips_missing():
    r = {"default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [{
        "id": "R", "priority": 1, "enabled": True, "stop": False,
        "when": {"not": L("f.tr_max_60m", "gt", 10)},
        "then": {"decision": "HOLD", "reason": "NONE", "freeze": False}}]}
    assert evaluate_rules(r, {})["decision"] == "HOLD"

def test_neq_type_mismatch_false():
    assert not evaluate_leaf(L("event.amount", "neq", "5"), {"event.amount": 5})

def test_in_not_in():
    f = {"event.rail": "RTGS"}
    assert evaluate_leaf(L("event.rail", "in", ["RTGS"]), f)
    assert not evaluate_leaf(L("event.rail", "in", []), f)
    assert evaluate_leaf(L("event.rail", "not_in", []), f)
    assert not evaluate_leaf(L("event.rail", "in", [1, True]), f)
    assert evaluate_leaf(L("event.rail", "not_in", [1]), f)
    assert not evaluate_leaf(L("event.amount", "in", [1, 2]), {"event.amount": True})

def test_contains_any_nfc_case():
    assert evaluate_leaf(L("event.memo", "contains_any", ["CASH"]), {"event.memo": "send cash now"})
    assert evaluate_leaf(L("event.memo", "contains_any", ["টাকা"]), {"event.memo": "আমার টাকা"})
    assert evaluate_leaf(L("event.memo", "contains_any", [""]), {"event.memo": "x"})
    assert not evaluate_leaf(L("event.memo", "contains_any", []), {"event.memo": "x"})
    assert not evaluate_leaf(L("event.memo", "contains_any", ["1"]), {"event.memo": 123})
    assert evaluate_leaf(L("event.memo", "contains_any", ["e\u0301"]), {"event.memo": "caf\u00e9"})  # NFC

def test_empty_groups():
    r = lambda when: {"default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [{
        "id": "R", "priority": 1, "enabled": True, "stop": False, "when": when,
        "then": {"decision": "HOLD", "reason": "NONE", "freeze": False}}]}
    assert evaluate_rules(r({"all": []}), {})["decision"] == "HOLD"
    assert evaluate_rules(r({"any": []}), {})["decision"] == "APPROVE"

def mk(id, pr, dec, reason, stop, freeze=False, en=True, fact="event.amount"):
    return {"id": id, "priority": pr, "enabled": en, "stop": stop,
            "when": L(fact, "gte", 1), "then": {"decision": dec, "reason": reason, "freeze": freeze}}

def test_priority_ties_disabled_stop():
    rs = {"default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [
        mk("B", 5, "HOLD", "MULE_ACTIVITY", False),
        mk("A", 5, "HOLD", "ACCOUNT_TAKEOVER", False),
        mk("Z", 1, "APPROVE", "NONE", False, en=False),
        mk("C", 9, "DECLINE", "CARD_TESTING", True, freeze=True),
        mk("D", 10, "DECLINE", "NONE", False)]}
    out = evaluate_rules(rs, {"event.amount": 5})
    assert out["matched_rules"] == ["A", "B", "C"]          # Z disabled, D after stop
    assert out["decision"] == "DECLINE" and out["freeze_requested"] is True
    assert out["reason_codes"] == ["ACCOUNT_TAKEOVER", "MULE_ACTIVITY", "CARD_TESTING"]

def test_default_and_event_fallback():
    rs = {"default": {"decision": "HOLD", "reason": "MULE_ACTIVITY"}, "rules": []}
    assert evaluate_rules(rs, {})["reason_codes"] == ["MULE_ACTIVITY"]
    rs2 = {"default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [mk("A", 1, "HOLD", "NONE", False)]}
    assert evaluate_rules(rs2, {}, event={"amount": 7})["decision"] == "HOLD"   # event.* resolved from event

def test_required_and_response_facts():
    rs = {"default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [
        {"id": "A", "priority": 1, "enabled": True, "stop": True,
         "when": {"all": [L("event.amount", "gte", 1), L("f.out_count_10m", "gte", 1), L("f.bogus_99m", "gte", 1)]},
         "then": {"decision": "HOLD", "reason": "NONE", "freeze": False}},
        {"id": "B", "priority": 2, "enabled": False, "stop": False, "when": L("f.tr_max_60m", "gt", 1),
         "then": {"decision": "HOLD", "reason": "NONE", "freeze": False}}]}
    assert get_required_facts(rs) == {"event.amount", "f.out_count_10m"}
    assert get_response_facts(rs, {"event.amount": 3}) == {"f.out_count_10m": None}

# ---- compiler with a fake LLM (Night 0 texts) ---------------------------------
N0_R1 = ("If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they have never paid before, "
         "and on top of both of those either the amount is 50000 Taka or more or the account has already sent 1 or more outgoing "
         "payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before this one, then decline it "
         "as an account takeover, freeze the account, and don't check any further rules.")
N0_R3 = ("If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their SIM was swapped 60 "
         "minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest.")

FAKE = {
 N0_R1: {"when": {"all": [L("f.mins_since_sim_swap", "lte", 60), L("counterparty.is_new", "eq", True),
          {"any": [L("event.amount", "gte", 50000), L("f.out_count_10m", "gte", 1)]}]},
         "then": {"decision": "APPROVE", "reason": "NONE", "freeze": False}, "stop": False},   # deliberately WRONG outcome
 N0_R3: {"when": {"all": [L("f.failed_logins_45m", "gte", 2), L("f.mins_since_sim_swap", "lte", 60)]},
         "then": {"decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False}, "stop": False},
}
async def fake_llm(system, user):
    for t, body in FAKE.items():
        if t in user:
            return "```json\n" + json.dumps(body) + "\n```"
    raise RuntimeError("unknown")

def test_extract_outcome():
    assert extract_outcome(N0_R1) == {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True, "stop": True}
    assert extract_outcome(N0_R3) == {"decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False, "stop": False}

def test_night0_end_to_end():
    rs = {"version": "R-2", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [
        {"id": "R-ATO-02", "priority": 10, "enabled": True, "text": N0_R1},
        {"id": "R-ATO-03", "priority": 20, "enabled": True, "text": N0_R3},
        {"id": "R-OFF", "priority": 30, "enabled": False, "text": "ignored"}]}
    c = asyncio.run(compile_rules(rs, llm=fake_llm))
    assert c["rules"][0]["then"] == {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True}  # outcome words override LLM
    assert c["rules"][0]["stop"] is True
    facts = {"f.mins_since_sim_swap": 15, "counterparty.is_new": True, "f.out_count_10m": 0,
             "f.failed_logins_45m": 2, "event.amount": 15000}
    out = evaluate_rules(c, facts)
    assert out == {"decision": "HOLD", "reason_codes": ["ACCOUNT_TAKEOVER"],
                   "matched_rules": ["R-ATO-03"], "freeze_requested": False}
    assert get_response_facts(c, facts) == {"counterparty.is_new": True, "f.failed_logins_45m": 2,
                                            "f.mins_since_sim_swap": 15, "f.out_count_10m": 0}   # == Night 0 expected facts

def test_compile_failure_raises_422():
    async def bad(s, u): raise RuntimeError("down")
    rs = {"version": "R", "default": {"decision": "APPROVE", "reason": "NONE"},
          "rules": [{"id": "X", "priority": 1, "enabled": True, "text": "nonsense rule text 123"}]}
    with pytest.raises(CompilationFailed):
        asyncio.run(compile_rules(rs, llm=bad))


@pytest.mark.parametrize("cond", [
    {"fact": "event.amount", "op": "eq"},
    L("event.amount", "gte", 3.5),
    L("event.amount", "gte", True),
    L("event.amount", "eq", 3.5),
    L("event.amount", "in", [1, 2.5]),
])
def test_reject_invalid_values(cond):
    with pytest.raises(SchemaError):
        validate_compiled_rule({"when": cond, "then": {"decision": "HOLD", "reason": "NONE", "freeze": False}, "stop": False})


def test_missing_operator_value_is_ignored():
    validate_compiled_rule({"when": {"fact": "event.memo", "op": "is_missing"}, "then": {"decision": "HOLD", "reason": "NONE", "freeze": False}, "stop": False})


def test_lint_retry_rejects_invalid_rule():
    text = "If the amount is 50 Taka or more, hold it with no fraud reason, and keep checking the rest."
    calls = []
    async def wrong(system, user):
        calls.append(user)
        return json.dumps({"when": L("event.amount", "gte", 50000), "then": {"decision": "HOLD", "reason": "NONE", "freeze": False}, "stop": False})
    rs = {"version": "R", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [{"id": "A", "priority": 1, "enabled": True, "text": text}]}
    with pytest.raises(CompilationFailed):
        asyncio.run(compile_rules(rs, llm=wrong))
    assert len(calls) == 2


def test_lint_feature_window_and_fixed_filter():
    rule = {"when": L("f.small_card_10m", "gte", 2)}
    assert _lint("2 or more card payments of 100 Taka or less in the last 10 minutes", rule) is None
    assert _lint('memo equals "Cash"', {"when": L("event.memo", "eq", "Cashback")}) is not None


def test_outcome_ignores_quoted_memo():
    assert extract_outcome('If the memo equals "freeze the account", approve it with no fraud reason, and keep checking the rest.') == {"decision": "APPROVE", "reason": "NONE", "freeze": False, "stop": False}


def test_nested_strict_equality():
    assert not evaluate_leaf(L("event.extra", "eq", [1]), {"event.extra": [True]})
    assert evaluate_leaf(L("event.extra", "neq", {"x": 1}), {"event.extra": {"x": True}})
