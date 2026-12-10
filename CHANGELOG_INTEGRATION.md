# Integration changes

- `app/engine.py`: use Person 2 compile_rules, CompilationFailed, get_required_facts, get_response_facts and evaluate_rules; store the compiled ruleset dict; preserve default and failed-update behavior. The duplicate fingerprint ignores received_at, but the journal stores the full original event. Existing ledger/sequencing/feature algorithms retained.
- `app/ai/rule_engine.py`: severity and winning reasons confirmed by organizer. Other Person 2 AI Python files copied unchanged.
- `app/rules.py` and `app/rule_reference.txt`: removed redundant old compiler and evaluator; no unverified local fallback retained.
- `tests/test_rules.py`: adjusted reason assertion. `tests/test_backend.py`: mock only LLM transport, keep API/ledger assertions, add pending/cached duplicate and journal replay regression.
- `requirements.txt` and dev requirements: add runtime HTTP and dotenv packages. `.env.example` is a secret-free generic configuration template; .env and venv excluded. Documentation updated.
- New journal required: previously stored compiled lists are not compatible with compiled dicts.
- Not verified: real provider latency/accuracy, hidden tests, public hosting, Docker build, 48-hour uptime. Do not assume passing tests prove these.
