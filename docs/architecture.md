# System design

## Scope and constraints

Based on Problem Statement §§2–14 and Rule Language §§1–2. The grader sends one event at a time or concurrently across and within sessions; every response is synchronous. The event sequence, not delivery order or received_at, determines the state machine order. No callbacks, UI, ML prediction, or external bank connection is required.

```mermaid
flowchart TD
  A[HTTPS grader] --> B[FastAPI /decide]
  B --> C[JSON and schema validation]
  C --> D[Session registry]
  D --> E[Per-session queue and sequence worker]
  E --> F{Event type}
  F -->|Start / rules update| G[English compiler and AST validation]
  F -->|Money out| H[Balance and frozen checks]
  H --> I[Feature engine]
  G --> J[Live compiled rules]
  J --> K[Deterministic AST evaluator]
  I --> K
  K --> L[Hold capacity and freeze]
  F -->|Credits / analyst verdict| M[Ledger mutation]
  L --> M
  M --> N[History and response cache]
  G --> N
  F -->|Other events| N
  N --> O[Optional SQLite journal]
  O --> P[JSON response]
```

## Concurrency and ordering

Each session owns its own next sequence number, pending map, wake event, worker, response cache and ledger. Requests for other sessions can proceed concurrently. Exactly one worker per session applies events, including INTERNAL transfers touching two balances. Requests for a future sequence wait without blocking the ASGI event loop. Once the missing sequence arrives, the worker drains contiguous events; when the oldest pending request has waited `gap_timeout_ms`, the worker advances to the smallest pending sequence. It never waits separately for each of multiple missing slots. A later delivery of a skipped sequence is STALE_SEQ. This choice keeps bursts within the HTTP timeout; the documents give a gap duration but no precise multi-gap scheduling algorithm.

```mermaid
sequenceDiagram
  participant G as Grader
  participant S as Session worker
  G->>S: seq 4
  Note over S: Expecting seq 3; buffer 4
  G->>S: seq 3
  S->>S: Process 3 then 4
  S-->>G: Response for 3
  S-->>G: Response for 4
  G->>S: Duplicate seq 4
  S-->>G: Original cached response
```

Pending identical duplicates share one future; completed duplicates return the stored status/body. Different JSON payloads (canonicalized object key order, excluding received_at) return 409. Unknown additional fields are not used by ordinary decisions, but retained in the identity fingerprint/history; event dotted paths can also read them. Schema errors occur before enqueuing and do not consume sequence slots. 422 does consume the slot and is cached. History includes events regardless of their banking decision, including processed compilation failures; invalid/lost/duplicate deliveries are excluded.

## State model

| Object | Key | Fields / invariant |
|---|---|---|
| Session | session_id | next_seq, rules, default, config; no cross-session state |
| Account | session_id + account_id | available balance, frozen flag; no negative balance from valid outgoing decisions |
| Hold | session_id + seq | Original event, reserved amount; only open holds present |
| Analyst usage | session_id + date-hour in Dhaka | Final HOLD count; never decremented |
| Fraud payee | session_id + payee ID | Confirmed by a FRAUD verdict on an earlier transfer |
| History | session_id + seq | Event envelope and payload, indexed on account/customer/device/card/payee |
| Idempotency cache | session_id + seq | Canonical payload, response status and body |
| Pending | session_id + seq | Payload, arrival monotonic time, shared future |

Persistent mode uses a SQLite WAL event journal with a composite primary key, JSON payload, compiled AST, response status and body. Every processed event is appended in sequence before publishing its response; on restart, the engine replays the journal to reconstruct all state and cached answers. No LLM calls during recovery. Missing gaps are inferred from journal sequence numbers. This is a single-instance design: no distributed locks, replication, or transactional rollback of in-memory state on disk failure. Keep a reliable writable disk; disk failure is treated as an internal server error and is not covered by the grader contract.

## Banking state machine

1. Credit SALARY_CREDIT and REMITTANCE_IN unconditionally.
2. For money out, decline frozen account, then insufficient available funds, without evaluating rules.
3. Collect every referenced feature and built-in across enabled rules (even those that would not be reached due to stop). Compute once at the current event timestamp and pre-transaction balance. Evaluate rules sorted by priority and ascending ID.
4. Convert HOLD to APPROVE with HOLD_CAPACITY_EXCEEDED if analyst capacity is exhausted; matched rule list is unchanged.
5. If final decision is DECLINE and any matched DECLINE rule requests freeze, freeze the account.
6. APPROVE debits and immediately credits INTERNAL recipient. HOLD reserves without crediting recipient; DECLINE leaves balance unchanged. FRAUD releases the reservation, LEGIT captures it and credits INTERNAL recipient if applicable. Duplicate/resolved/non-HOLD references do not move money. FRAUD on a processed transfer confirms its payee irrespective of decision.
7. Append history, persist journal if enabled, and cache final response.

### Unspecified aggregation policy

Organizer clarification: choose the strictest matched decision (`DECLINE > HOLD > APPROVE`), keep all matched IDs in evaluation order, and collect unique reasons only from rules with the winning decision. Use the default only when no rule matches.

## Natural-language compilation

The Person 2 compiler translates enabled rules via the configured LLM, validates them, checks wording and caches validated ASTs by exact text. It raises CompilationFailed on failure. There is no automatic heuristic fallback. The deterministic evaluator is in app/ai/rule_engine.py; no LLM calls are made during transactions.

## Performance

Historical queries use per-key chronological indices and reverse scans with early window cutoff. Complexity per fact is O(relevant recent history), not O(all nights). Last/since queries can stop at the most recent matching row. All state is O(processed events), retained for replay/idempotency. Normal decisions require no network calls; compilation and gap waits are the primary timing risks. Parallel ruleset compilation budget is 6 seconds; if a compiler update follows a gap wait, the combined nominal budget is 7.5 seconds plus overhead. Multiple queued compilations can exceed 8 seconds; measure realistic hosting/provider performance. Socket timeouts and async budget cannot guarantee external API response time.

## Security and production boundary

Simulation has no auth requirement; do not add mandatory API keys to grader routes. The service binds only its two specified endpoints; use HTTPS at host ingress. API credentials remain server-side; customer memos are never sent to AI or executed. AST evaluation does not call eval/exec. The container uses a non-root account. No real banking compliance, rate limiting, distributed durability or formal security certification is claimed; these would require a different production architecture. Avoid rate limits that reject the grader's 30-request bursts.
