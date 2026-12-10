# Deployment checklist and submission

1. Create a Git repository in this folder: `git init`, `git add .`, `git commit -m "Implement Night Watch backend"`. Push to a repository you control; share access as directed by the organizers. No secrets in commits.
2. Choose a host that supports Docker or Python ASGI. Python build command: `pip install -r requirements.txt`. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1` (on a POSIX host). Set `PORT=8000` if the platform does not supply it. Docker uses the included entrypoint.
3. If using a compiler API, enter its key/model/base URL as environment variables in the hosting settings. Never include secrets in the public repo. The integrated compiler has no local fallback; nonempty enabled rules require a working configured compiler. Mock tests do not prove live API availability.
4. Optional persistent journal: create a writable directory, mount durable storage, and configure `NIGHTWATCH_DB`. Never scale horizontally with this architecture.
5. Enable HTTPS via provider ingress. Test `curl https://YOUR_HOST/health`, and run `python scripts/replay_night0.py https://YOUR_HOST` from a different network.
6. Verify latency with the actual configured compiler. The grader allows 8 seconds per request, 90 seconds initial readiness and expects 48-hour uptime. Free-host sleep/cold starts after readiness can cause failures.
7. Submit the actual HTTPS base URL, GitHub repo and explanation video. Problem statement deadline: December 10, 2026, 10 PM Bangladesh time; evaluation ends December 12, 10 PM. Participant Guidelines not in the provided archive; obtain them separately.

## Video outline

Explain in this order: two endpoints; sequence ordering + concurrent workers; rule compiler vs deterministic evaluator; indexed feature history; ledger reservations/freeze/analyst verdict; test results and honest remaining limitations. Demonstrate the practice-night out-of-order delivery and final balance.
