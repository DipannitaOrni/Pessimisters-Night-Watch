# Integrated release verification

Executed in the build environment:

```
python -m pytest -q
....................................                                     [100%]
36 passed in 2.39s
```

23 Person 2 unit tests and 13 backend tests passed. The backend tests exercise the HTTP Night 0 fixture (including out-of-order delivery), sequencing, concurrency, validation, ledger, hold/freeze/verdict, failed compilation and update, and persistent journal recovery. A new regression checks duplicate deliveries with different received_at timestamps, pending and cached responses, true payload mismatch, original journal preservation and replay. AI tests exercise strict comparisons, nesting, winning reason codes, validation and compiler failures.

The compiler transport was mocked in tests; these are not live LLM tests. The fixture replay script remains available for a running service configured by the authorized API operator. No external API calls, Docker build, public deployment, hidden grader testing or 48-hour uptime tests were performed. No hidden score is claimed.

Use a fresh SQLite journal for this version; earlier journals stored a different compiled-rules format. The old heuristic parser was removed as requested; no automatic local fallback remains. Unseen wording, rate limits and compilation latency remain risks. Verify against varied English rules and actual hosting conditions before submission. Confirm the separate Participant Guidelines, which were not included in the original problem archive.
