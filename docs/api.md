# API contract

Source: Night Watch Problem Statement §§5, 7, 8, 10 and Rule Language §1.8.

## GET /health

HTTP 200 `{"status":"ok"}`. No body or credentials required.

## POST /decide

Content-Type: application/json. Every event uses this one route. Envelope required: `session_id` string, `seq` positive integer, `type` string, `ts` and `received_at` timestamps in `YYYY-MM-DDTHH:MM:SS+06:00`. `received_at` is not used for banking decisions. `seq=1` is SESSION_START. Whole Taka only (positive integers for transactions).

| type | Required additional fields |
|---|---|
| SESSION_START | config |
| SESSION_END | none |
| RULES_UPDATE | rules |
| LOGIN | customer, device_id, geo, success |
| SIM_SWAP | customer |
| DEVICE_CHANGE | customer, old_device_id, new_device_id |
| PASSWORD_RESET | customer, device_id, method |
| BENEFICIARY_ADD | customer, beneficiary |
| TRANSFER | customer, account_id, amount, rail, device_id, geo, counterparty; optional memo |
| MFS_CASHOUT | customer, account_id, amount, agent_id, geo; optional memo |
| CARD_TXN | customer, account_id, amount, card_id, merchant, entry_mode |
| BILL_PAY | customer, account_id, amount, biller_category |
| SALARY_CREDIT | customer, account_id, amount, source |
| REMITTANCE_IN | customer, account_id, amount, source_country |
| ANALYST_VERDICT | ref_seq, verdict |

Customer: `id`, `segment` (STUDENT/SALARIED/BUSINESS/ELDERLY/EXPAT_FAMILY/GENERAL), `age_band` (18-25/26-35/36-45/46-59/60+), `account_age_days`, `last_active_days`, `avg_monthly_out` (nonnegative integers), `home_geo`. Counterparty: account_id, bank, name, first_seen (date or null; key required). Beneficiary: account_id, bank, name. Merchant: id, category, country. Rail: NPSB/BEFTN/RTGS/INTERNAL. Entry mode: ONLINE/POS. Verdict: FRAUD/LEGIT. Success boolean. Memo string, null or absent.

### Example: session start

```json
{
  "session_id": "demo", "seq": 1, "type": "SESSION_START",
  "ts": "2026-12-10T22:30:00+06:00", "received_at": "2026-12-10T22:30:00+06:00",
  "config": {
    "night_start": "2026-12-10T22:30:00+06:00", "night_end": "2026-12-11T04:00:00+06:00",
    "hold_capacity_per_hour": 5, "gap_timeout_ms": 1500,
    "accounts": [{"account_id":"A-1","customer_id":"C-1","balance":80000}],
    "rules": {"version":"R-1","default":{"decision":"APPROVE","reason":"NONE"},"rules":[]}
  }
}
```

Ruleset is complete on start and each update. `rules` array elements have `id`, `priority` integer, `enabled` boolean and `text` English string. Valid rulesets are guaranteed by the problem.

### Normal response (HTTP 200)

Non-money events:

```json
{"decision":"ACK","reason_codes":["NONE"],"matched_rules":[],"actions":[]}
```

Money example (Night 0, seq 6; explanation wording differs and is ungraded):

```json
{
  "decision":"HOLD", "reason_codes":["ACCOUNT_TAKEOVER"],
  "matched_rules":["R-ATO-03"], "actions":[], "balance_after":65000,
  "facts":{"f.mins_since_sim_swap":15,"counterparty.is_new":true,"f.out_count_10m":0,"f.failed_logins_45m":2},
  "explanation":"HOLD due to R-ATO-03; two failed logins and a recent SIM swap."
}
```

Decisions: APPROVE, HOLD, DECLINE, ACK. Fraud reasons: ACCOUNT_TAKEOVER, MULE_ACTIVITY, SOCIAL_ENGINEERING_SCAM, CARD_TESTING, DORMANT_REACTIVATION, NONE. System reasons: ACCOUNT_FROZEN, INSUFFICIENT_FUNDS, HOLD_CAPACITY_EXCEEDED. Freeze action: `{"type":"FREEZE","account_id":"A-1"}`. `facts` excludes event.* and unreferenced/disabled-rule facts; missing values are null. `balance_after` and `explanation` are money-event fields.

### Error response

All have `{"error":"CODE"}`.

| Status | Code | When |
|---|---|---|
| 400 | MALFORMED_JSON | Invalid JSON / not object |
| 400 | MISSING_FIELD | Required key absent or non-nullable field null |
| 400 | INVALID_FIELD | Wrong type, invalid timestamp, enum or value |
| 400 | UNKNOWN_TYPE | Unrecognized event type |
| 400 | UNKNOWN_SESSION | Session not initialized |
| 400 | UNKNOWN_ACCOUNT | Money source or INTERNAL destination not configured |
| 409 | PAYLOAD_MISMATCH | Existing sequence with different payload |
| 409 | STALE_SEQ | Sequence already skipped |
| 422 | COMPILATION_FAILED | Ruleset could not be compiled (start/update only) |

400 errors do not modify or consume sequence. 422 consumes sequence; initial failure leaves configured default active, update failure preserves previous rules. Retry identical event to get original response; do not reuse a session ID for another night.
