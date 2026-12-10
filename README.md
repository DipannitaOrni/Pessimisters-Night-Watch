# Night Watch — integrated backend

Person 1 backend, original features and ledger, plus Person 2 AI compiler and deterministic evaluator. The organizer's clarified winning-decision reasons and duplicate identity (ignore `received_at`) are implemented.

## Windows PowerShell quick start

Extract into a new directory, open it in VS Code, and run:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Health: http://127.0.0.1:8000/health. The automated tests use mocked LLM transport; no external credentials are necessary for tests. The authorized API operator supplies private provider settings in the deployment environment. `.env.example` is only a template; never commit secrets. With no working compiler, enabled rules fail with HTTP 422 as specified. Do not use multiple workers or service instances. Optional SQLite requires a **new** journal file for this integrated version (prior compiled-list journals are incompatible). In-memory mode loses state on restart.

## Project tree

```text
app/main.py          API
app/engine.py        sequencing, state, ledger and journal
app/features.py      historical features
app/validation.py    validation
app/ai/              Person 2 compiler, prompts, schema, evaluator
fixtures/            organizer sample
scripts/             HTTP replay
tests/              unit and integration tests
docs/               design and deployment
```

After authorized live compiler configuration, run `python scripts/replay_night0.py http://127.0.0.1:8000` against a fresh running service. Deployment, actual external API reliability, and hidden tests are not verified by offline tests. See CHANGELOG_INTEGRATION.md and docs/verification.md.
