"""English ruleset -> compiled ruleset (Person 2).

LLM is used ONLY here (SESSION_START / RULES_UPDATE). Everything the desk says
rigidly (decision, reason, freeze, stop) is cross-checked deterministically, and
numbers / quoted strings are linted against the text, with one retry on failure.

    compiled = await compile_rules(ruleset)

Raises CompilationFailed if any enabled rule cannot be compiled. Disabled
rules keep their never-matching placeholders. The caller retains the previous
ruleset (or the initial default) on failure.
Person 1 maps CompilationFailed -> HTTP 422 {"error":"COMPILATION_FAILED"}.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from typing import Awaitable, Callable, Optional

import httpx
from dotenv import load_dotenv

from .prompts import SYSTEM_PROMPT, build_user_prompt
from .rule_schema import (SchemaError, never_matches, normalize_rule,
                          validate_compiled_rule)

log = logging.getLogger("nightwatch.compiler")

load_dotenv()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "anthropic")        # anthropic | openai
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")                  # for openai-compatible hosts
BUDGET_S = float(os.getenv("COMPILE_BUDGET_S", "6.0"))        # whole request limit is 8 s

LLMFn = Callable[[str, str], Awaitable[str]]                  # (system, user) -> text


class CompilationFailed(Exception):
    pass


# ----------------------------------------------------------------------------
# LLM transport
# ----------------------------------------------------------------------------
_client: Optional[httpx.AsyncClient] = None


def _http() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(BUDGET_S, connect=3.0))
    return _client


async def default_llm(system: str, user: str) -> str:
    if not LLM_API_KEY:
        raise RuntimeError("LLM_API_KEY not set")
    if not LLM_MODEL:
        raise RuntimeError("LLM_MODEL not set")
    if LLM_PROVIDER == "anthropic":
        r = await _http().post(
            (LLM_BASE_URL or "https://api.anthropic.com") + "/v1/messages",
            headers={"x-api-key": LLM_API_KEY, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": LLM_MODEL, "max_tokens": 1200, "temperature": 0,
                  "system": system, "messages": [{"role": "user", "content": user}]},
        )
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"])
    # OpenAI-compatible (OpenAI, Groq, OpenRouter, Gemini-compat, ...)
    r = await _http().post(
        (LLM_BASE_URL or "https://api.openai.com/v1") + "/chat/completions",
        headers={"Authorization": f"Bearer {LLM_API_KEY}"},
        json={"model": LLM_MODEL, "temperature": 0,
              "messages": [{"role": "system", "content": system},
                           {"role": "user", "content": user}]},
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


# ----------------------------------------------------------------------------
# Deterministic cross-check of the rigid outcome words (Rule Language §1.7)
# ----------------------------------------------------------------------------
def _clean(text: str) -> str:
    return text.replace("\u2019", "'").replace("\u2018", "'").lower()


_REASONS = [
    (r"as an? account takeover", "ACCOUNT_TAKEOVER"),
    (r"as mule activity", "MULE_ACTIVITY"),
    (r"as an? social engineering scam|as a social engineering scam", "SOCIAL_ENGINEERING_SCAM"),
    (r"as card testing", "CARD_TESTING"),
    (r"as an? dormant reactivation|as a dormant reactivation", "DORMANT_REACTIVATION"),
    (r"with no fraud reason", "NONE"),
]


def extract_outcome(text: str) -> dict:
    """Best-effort deterministic read of the outcome. A key is present only when
    the text gives exactly one unambiguous candidate."""
    t = _clean(re.sub(r'"[^"\n]*"', " ", text.replace("\u201c", '"').replace("\u201d", '"')))
    out: dict = {}
    dec = {d for d, pat in (("APPROVE", r"\bapprove it\b"), ("HOLD", r"\bhold it\b"),
                            ("DECLINE", r"\bdecline it\b")) if re.search(pat, t)}
    if len(dec) == 1:
        out["decision"] = dec.pop()
    rs = {code for pat, code in _REASONS if re.search(pat, t)}
    if len(rs) == 1:
        out["reason"] = rs.pop()
    out["freeze"] = bool(re.search(r"freeze the account", t))
    stop = bool(re.search(r"(don't|do not|doesn't|never) check any further rules", t))
    cont = bool(re.search(r"keep checking the rest", t))
    if stop != cont:
        out["stop"] = stop
    return out


def _lint(text: str, rule: dict) -> Optional[str]:
    """Return a problem description, or None. Cheap guards against dropped numbers/strings."""
    # Inspect actual condition values, not arbitrary JSON substrings. Window
    # lengths and fixed feature filters may be encoded by a keyword rather
    # than a comparison value. This is a guard, not a semantic proof.
    strings, numbers = set(), set()

    def visit(c):
        if "all" in c or "any" in c:
            for child in c.get("all", c.get("any", [])):
                visit(child)
        elif "not" in c:
            visit(c["not"])
        else:
            fact = c["fact"]
            vals = c.get("value")
            for v in vals if isinstance(vals, list) else [vals]:
                if type(v) is int:
                    numbers.add(v)
                elif isinstance(v, str):
                    strings.add(v)
                    if fact == "event.customer.age_band":
                        numbers.update(map(int, re.findall(r"\d+", v)))
            numbers.update(map(int, re.findall(r"(?<!\d)\d+(?=m(?:_|$))", fact)))
            if fact == "f.small_card_10m":
                numbers.add(100)
            if fact == "f.dev_big_60m":
                numbers.add(10000)

    visit(rule["when"])
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    for value in re.findall(r'"([^"\n]*)"', text):
        if value not in strings:
            return f'the quoted value "{value}" from the text does not appear in your JSON'
    unquoted = re.sub(r'"[^"\n]*"', " ", text)
    # Explicit numeric thresholds and window lengths must survive compilation.
    for n in set(re.findall(r"(?<![\w.])-?\d+(?![\w.])", unquoted)):
        if int(n) not in numbers:
            return f"the number {n} from the text does not appear in your JSON"
    return None


def _parse_json(raw: str) -> dict:
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    i, j = raw.find("{"), raw.rfind("}")
    if i < 0 or j < i:
        raise ValueError("no JSON object in LLM output")
    return json.loads(raw[i:j + 1])


# ----------------------------------------------------------------------------
# One rule
# ----------------------------------------------------------------------------
_cache: dict = {}   # rule text -> compiled body {"when","then","stop"}


async def compile_rule_text(text: str, llm: LLMFn, deadline: float) -> dict:
    if text in _cache:
        return _cache[text]
    want = extract_outcome(text)
    feedback: Optional[str] = None
    last_err: Exception = RuntimeError("no attempt made")
    for attempt in range(2):
        remaining = deadline - time.monotonic()
        if remaining < 0.8:
            break
        try:
            raw = await asyncio.wait_for(llm(SYSTEM_PROMPT, build_user_prompt(text, feedback)), remaining)
            body = _parse_json(raw)
            body.setdefault("then", {})
            for k in ("decision", "reason", "freeze"):      # deterministic outcome wins
                if k in want:
                    body["then"][k] = want[k]
            if "stop" in want:
                body["stop"] = want["stop"]
            body["then"].setdefault("freeze", False)
            validate_compiled_rule(body)
            body = normalize_rule(body)
            problem = _lint(text, body)
            if problem:
                raise SchemaError(problem)
            _cache[text] = body
            return body
        except Exception as e:                                # noqa: BLE001
            last_err = e
            feedback = f"{type(e).__name__}: {e}"
            log.warning("compile attempt %d failed: %s", attempt + 1, feedback)
    raise CompilationFailed(str(last_err))


# ----------------------------------------------------------------------------
# Whole ruleset
# ----------------------------------------------------------------------------
async def compile_rules(ruleset: dict, llm: Optional[LLMFn] = None,
                        budget_s: Optional[float] = None) -> dict:
    """ruleset = {"version","default","rules":[{id,priority,enabled,text}]}
    -> {"version","default","rules":[{id,priority,enabled,when,then,stop}]}"""
    if not isinstance(ruleset, dict) or "rules" not in ruleset:
        raise CompilationFailed("ruleset is not an object with rules")
    llm = llm or default_llm
    deadline = time.monotonic() + (BUDGET_S if budget_s is None else budget_s)
    sem = asyncio.Semaphore(10)

    async def one(r: dict) -> dict:
        base = {"id": r["id"], "priority": r["priority"], "enabled": bool(r.get("enabled", True))}
        if not base["enabled"]:                               # skipped completely: don't spend an LLM call
            return {**base, "when": never_matches(),
                    "then": {"decision": "APPROVE", "reason": "NONE", "freeze": False}, "stop": False}
        try:
            async with sem:
                body = await compile_rule_text(r["text"], llm, deadline)
            return {**base, **body}
        except Exception as e:                                # noqa: BLE001
            log.error("rule %s could not be compiled: %s", r["id"], e)
            raise CompilationFailed(f"{r['id']}: {e}") from e

    tasks = [asyncio.create_task(one(r)) for r in ruleset["rules"]]
    try:
        rules = await asyncio.gather(*tasks)
    except BaseException:
        # Do not leave sibling LLM requests running after a failed ruleset.
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
    return {"version": ruleset.get("version"),
            "default": ruleset.get("default", {"decision": "APPROVE", "reason": "NONE"}),
            "rules": list(rules)}
