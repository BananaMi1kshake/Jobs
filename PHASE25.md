# GameCareer on macOS

For the installed macOS app, use the [Mac installer and guided Restore command](MACOS.md). The instructions below apply to a separate developer checkout.

Use a private local account. The application has no login or multi-user isolation. Keep services on loopback. SQLite, backups, pasted descriptions, CVs and downloaded batches may be sensitive. Do not commit or publish them. The repository contains the code and dated reports. Live records stay in the local database.

## Setup and resume

Run from the repository root. With an existing installation, skip already installed dependencies. Stop writers before the backup. If moving from another machine, copy the idle database securely into backend/career.db before setup. Never replace a populated database.

```sh
brew install python@3.12 node@24
export PATH="$(brew --prefix node@24)/bin:$PATH"
(cd frontend && npm ci && npm run build)
cd backend
umask 077
test -x .venv/bin/python || python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p reports
if test -f career.db; then
  python -c 'import sqlite3,time; sqlite3.connect("file:career.db?mode=ro",uri=True).backup(sqlite3.connect("reports/pre-upgrade-%d.db"%time.time_ns()))'
fi
alembic upgrade head
python prepare.py
python -m pytest -q
alembic check
uvicorn api:app --host 127.0.0.1 --port 8000
```

In another terminal, from the root, run `export PATH="$(brew --prefix node@24)/bin:$PATH"`, then `cd frontend && npm run dev`. Visit http://localhost:5173. Subsequent starts need only the activated backend server and frontend dev command. The profiles endpoint initializes missing CV templates. An empty installation has no live listings until intake or collection.

## Routine collection

Run commands individually from backend with the venv active. Use one writer at a time. Choose only the operation needed.

- `python collect.py collect --mode due` refreshes due employers. `--mode failed` retries recorded failures. A fresh full pass also includes skipped employers.
- `python activate.py` checks eligible disabled candidates with known supported identifiers in priority order. It skips HH, known unavailable identifiers, pending mixed businesses and the ambiguous d3t parent feed. Active and valid empty boards can be enabled. Inspect reports/activation.json.
- `python passes.py` runs the two-pass live stability check when needed. It saves reports/network.json and stops before a second pass on a probable shared outage. Avoid repeating successful checks.
- `python audit.py --baseline reports/baseline25.db` compares against the preserved pre-phase backup offline. On a new machine supply your own pre-collection snapshot with the Phase 2 tables. Use the SQLite backup command above after migrations and before collection. Outputs go to reports/audit. The v1 benchmark observations stay fixed at their evidence date. A later comparison measures overlap with that historical set. Recheck observations and version the dataset before claiming current recall.

The breaker counts matching upstream connection failures on two independent domains within one run. It groups regional Lever endpoints. New requests stop, including pending retries. Calls already sent can finish. Skipped sources have zero attempts and a distinct result. Interrupted sources count as attempted failures. Only complete successful feeds can advance missing status. Default retry delays are one and two seconds, up to three attempts, with no immediate retry on Retry-After. DNS, timeouts, access denials, authentication, rate limits, invalid boards, API and other HTTP errors are separate diagnostic outcomes. The next run starts with a clear breaker. See [Phase 2](PHASE2.md) for adapter coverage, request pacing and collection limits.

## International discovery

1. Use `python reverse.py --search 'game publishing'` for one permitted [Himalayas](https://himalayas.app/api) search page. Results require a gaming signal, professional match and future expiry. Use the supplied Himalayas application link and attribution. The command records lead evidence only. Check availability before acting. Manually sourced vacancies can enter through the dashboard as well.
2. Independently check the employer's identity and trusted website. Run `python reverse.py --review 'Employer name' 'https://example.org/'`, optionally adding `--careers 'https://example.org/careers'`. Replace example values with reviewed public URLs. The inspector follows explicit links, records ATS evidence and verifies a single unambiguous board. Ambiguous, shared and unsupported boards require review. Verification alone keeps new third-party leads disabled.
3. After confirming business scope and source ownership, use `python policy.py 'Employer name' video_games approve 'specific rationale' 'official supporting URL'`. Only a connected employer can become enabled here. Choose pending or reject when appropriate. Mixed businesses require explicit approval. Gambling is excluded.
4. Review [source permissions and findings](evidence/phase25/README.md). Use manual entry where permitted tools are unavailable. No HeadHunter account, tokens, scraping services or AI integrations are required.

Testing used Linux with Python 3.12 and Node 24. The macOS commands were prepared for Homebrew.
