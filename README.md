# GameCareer • Phase 2.7.1

**macOS:** [Download the installer](https://raw.githubusercontent.com/BananaMi1kshake/Jobs/v2.7.1/downloads/GameCareer-macOS-2.7.1.zip), unzip it and double-click **Install GameCareer.command**. Open **GameCareer.app** for later launches. See the [Mac guide](MACOS.md) for restore, updates and the native verification checklist.

**Already on 2.7.0?** Double-click **Update GameCareer.command** in your existing folder. Open the updated dashboard and choose **Start first collection**. For later searches choose **Refresh due sources**. Find the app at `~/Applications/GameCareer.app` or use **Reveal app in Finder**.

For development use the [two-server guide](PHASE25.md), [manual analysis workflow](MANUAL.md) and [recovery and search report](evidence/phase25/README.md). HeadHunter automation stays off. The Phase 2 workflow below is for full historical verification and can generate many requests. Use the local guide for normal operation.

Local vacancy collection for international gaming industry job searches. Python 3.12, FastAPI, SQLAlchemy, SQLite, Alembic, HTTPX and Beautiful Soup power the backend. React, TypeScript and Vite provide an editable local dashboard. The public workflow needs no API keys, AI, paid services or hosting. The optional HeadHunter adapter requires registered access.

## Private data and recovery

The repository includes source, migrations, public employer registries, synthetic examples and reviewed historical reports. Live SQLite records, candidate preferences, credentials, applications, personal exports and backups stay outside version control. Store other local working files under an ignored `private/` directory. Review staged changes before publishing, especially changes to existing evidence files. See [restoring an encrypted backup](RESTORE.md) before initializing a new database.

## Earlier full verification on macOS

From the repository root with Homebrew, Python 3.12 and Node 24, run the following. Review the registry before sending public requests to its HTTPS careers links. Import only trusted CSV files.

```sh
brew install python@3.12 node@24
export PATH="$(brew --prefix node@24)/bin:$PATH"
./verify-local.sh
```

The script installs locked frontend dependencies and builds the dashboard, sets up backend/.venv, installs requirements, applies migrations and runs workflow.py. It merges the original seed by exact employer name and adds deduplicated leads from expansion.csv. Existing monitoring choices and existing ATS assignments survive. Blank careers, industry, discovery and website fields can be populated. Each run replaces generated report files. It never deletes a database or clears run history. The default backend/career.db is local and ignored by Git.

The workflow verifies all leads with known sources or careers pages, including disabled entries. It then collects twice against the same set of enabled, connected employers excluding unapproved mixed businesses. A board that fails during collection still gets its second attempt. Check reports even on a nonzero exit. Status 2 means no eligible sources or at least one failed collection check. Status 1 can indicate an integrity error. Discovery failures outside the cohort are recorded separately. A run with only empty feeds cannot demonstrate repeat identity.

Use `./verify-local.sh --dashboard` to launch both servers after a successful workflow. For a separate manual launch, start the API from the repository root.

```sh
cd backend
source .venv/bin/activate
uvicorn api:app --reload
```

In a second terminal from the repository root launch Vite.

```sh
export PATH="$(brew --prefix node@24)/bin:$PATH"
cd frontend
npm run dev
```

Open the local address printed by Vite (default localhost port 5173). The development server proxies /api to 127.0.0.1 port 8000. Refresh after collecting. Check the age and outcome of each source before relying on open roles. Timestamps are UTC.

### Individual commands and tests

From the repository root, these steps install the backend manually. Use one collector or verifier at a time. Back up the idle SQLite database before schema changes.

```sh
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
alembic upgrade head
alembic check
python -m pytest -q
python workflow.py
```

For subsequent commands use backend with its virtual environment activated. The following are live operations except report generation and CSV export.

```sh
python verify.py --employer "Riot Games" --output riot.json
python verify.py --scope enabled --output enabled.json
python verify.py --scope leads --output leads.json
python verify.py --scope all
python collect.py collect
python collect.py collect
python reports.py
python collect.py export ~/gamecareer-registry.csv
sqlite3 -header -column career.db 'SELECT id,status,attempted,successful,failed,retrieved,new,updated,unchanged,prevented,potential,closed FROM runs ORDER BY id DESC LIMIT 2;'
sqlite3 career.db 'SELECT employer_id,canonical,count(*) FROM vacancies GROUP BY employer_id,canonical HAVING count(*)>1;'
```

The last query should return no rows. Standalone collect checks every enabled board, including previously failed boards. Reimport your reviewed changes using `python collect.py import ~/gamecareer-registry.csv`. Unlike the workflow seed merge, this command explicitly applies CSV field values. For a new database you can import registry.csv directly. Recheck unsuccessful board links before enabling. A derivative team page may link to a parent board. Store the board once under its actual owner. Use `python verify.py --employer "Employer name" --activate` only after ownership review. This enables a successful non-mixed board. Verification alone never stores vacancies, closes roles or sets last successful collection.

For candidate setup use the dashboard, or copy `examples/preferences.template.json` to the ignored `preferences.json` in backend, edit it locally and run `python profile_setup.py Personal preferences.json`. Reapplying identical profile content keeps its version. For development generate a new migration using `alembic revision --autogenerate -m "describe change"`, inspect it, then upgrade. Run TypeScript and Vite checks from frontend with `npm ci && npm run build`.

### Understanding the reports

The workflow writes these files to backend/reports. See [the original Phase 1.5 live evidence](evidence/README.md) for the observed run. Results vary as boards change.

- verification.json contains one record per employer including candidate, stage, endpoint, status, validity, count and reason. Null HTTP means no response from that endpoint. Null validity means no feed could be assessed. Empty lists with valid structure succeed. HTTP 401/403 means access denied. Proxy tunnel failures are separate. Board 404/410 means unavailable at this URL. Confirm endpoint and identifier independently. Missing careers data, no recognized board, unsupported ATS, ambiguity, redirects and malformed feeds need different follow-up.
- coverage.csv and coverage.json list every employer. JSON and summary.csv include totals by industry and ATS. checked is the latest check, verified_at the last successful public feed validation, success the last successful ingestion. Historical verification survives transient failures while current connectivity requires a successful latest board check. last_count includes empty feeds. Open counts are database inventory. Mixed businesses are separately tagged and excluded from automatic activation. A positive response proves board access only. Hiring geography and ownership still need review.
- diagnostics.json contains all run and source rows. attempted counts employer checks. requests counts HTTP attempts including retries and pages. responses_ok counts HTTP 2xx even if JSON is malformed. A complete, valid feed is required for source success. retrieved counts returned public records from successful sources. unique_count counts distinct observations stored on that pass. unchanged counts repeat observations. prevented counts redundant rows within a feed. The legacy duplicates field combines unchanged and redundant rows. Null metrics predate the migration.
- repeat.json checks internal IDs and discovery dates, last-seen advancement and stable hashes on unchanged raw records. Status changes on failed sources are errors. It excludes missing and failed records from positive repeat counts.

The seed combines curated industry leads, official employer page links, embedded board metadata and public [SimplifyJobs](https://github.com/SimplifyJobs) vacancy links. Unsupported and historical references are leads. Links and ownership can change. The detector reads static public HTML, script URLs and structured links. It does not execute JavaScript or guess slugs. Public careers discovery follows bounded HTTPS redirects after checking access. Review redirect destinations and replace outdated links in your CSV. Discovered identifiers are retained on network failure. Check backend/registry.csv for provenance.

### Registry and collection

Edit the exported UTF-8 CSV and reimport it. Preserve headers and use exact names as upsert keys. Omitted rows stay in the database. Set enabled to 0 to pause. Reimporting the original seed replaces edits for matching names. Use greenhouse board tokens, lever or lever_eu site names or ashby board slugs, never URLs. Use semicolons within list fields. Verification states are lead (unverified), unsupported (manually verified employer without connector), connected (successful board response) and unavailable (invalid or unavailable source). Transient failures appear separately. A CSV alone cannot establish connectivity.

Export shell variables before starting both processes. DATABASE_URL defaults to sqlite:///career.db. Collector defaults are CONCURRENCY=4, TIMEOUT=20 seconds per HTTP operation, REQUEST_INTERVAL=0.5 seconds between request starts and GRACE_HOURS=72. Run one collector at a time. Avoid editing the registry during a run. No automatic scheduling.

- **connectors.py** implements public GET adapters registered in ADAPTERS. Add an async function accepting a feed and board identifier and returning a complete list of Job objects. Lever uses skip/limit pages, Greenhouse checks the reported total, Ashby consumes the listed jobs array. Transport errors and selected transient statuses get up to three attempts. A Retry-After response ends the check for later manual retry. Access denials are never circumvented.
- **collect.py** writes one result per source. A failed page or malformed record cancels that source's reconciliation. ID within a board and canonical URL within an employer are primary keys for matching. A unique match on identical application link and content hash with nonempty location and description can bridge a board migration. A title alone never suffices. Duplicates count unchanged repeat observations and redundant rows. Updates include raw changes and reopenings. First absence starts the grace period. A later complete success after the grace period must confirm absence before closure. Potential counts newly missing roles. A return reopens a role.
- **models.py** stores raw JSON, source descriptions, normalized text, evidence, hashes, applications, profiles, batches, assessments and diagnostics. Publication uses explicit publication fields only. **geo.py** prioritizes restrictions and conditions over positive signals. Evidence is extracted from location and normalized text. Consult raw JSON for original markup. Results are preliminary, especially for negations, timezone overlap, mixed regions and languages beyond English.
- **api.py** serves GET /api/dashboard. **frontend/src.tsx** filters the returned rows locally. Use only on trusted localhost. Pagination, authentication, long-term history retention controls and parallel writers are outside this version.

### Source references and troubleshooting

[Greenhouse official source](https://github.com/grnhse/greenhouse-api-docs/blob/master/source/includes/job-board/_jobs.md) and [Lever official reference](https://github.com/lever/postings-api) were consulted. [Ashby public posting API](https://developers.ashbyhq.com/docs/public-job-posting-api) was also checked. Ashby workplaceType distinguishes hybrid from remote. All pytest roles are synthetic, served by HTTPX mocks with temporary databases. Never import examples as vacancies.

- For 403 or proxy errors see PHASE2.md and check authorized network settings for boards-api.greenhouse.io, api.lever.co, api.eu.lever.co and api.ashbyhq.com. Respect restrictions. For 404 confirm the employer's current board link. For 429 wait for the indicated interval. Check diagnostics for partial or malformed responses.
- For missing tables check the working directory and DATABASE_URL, then run migrations. For locked SQLite files wait for the other writer. An interrupted run may remain running in history. Start a fresh run after confirming the previous process stopped.
- For a blank dashboard verify the API with `curl -f http://127.0.0.1:8000/api/dashboard`, check Vite and refresh. Empty results with no successful checks tell you nothing about hiring activity.

## Manual assessment design

See [the exchange design](MANUAL.md) for versioned schemas, privacy, validation and staleness.

## Progress and roadmap

- [x] Local migrations, candidate preferences, registry, adapters, collection CLI and diagnostics
- [x] Deterministic geographic triage, manual analysis contracts, dashboard and isolated tests
- [x] Verify API documentation, discover public boards and test the four adapter routes
- [x] Phase 2.5 live recovery, classification audit, editable CVs, manual exchange and application tracking

## Dashboard regression test

Build the frontend and prepare the backend virtual environment at `backend/.venv`. With Python Playwright and Chromium available, run `PYTHONPATH=mac python backend/tests/dashboard_browser.py` from the repository root. It starts the installed server in a temporary home and substitutes a synthetic job board. It checks progress, navigation, automatic vacancy and count refresh, and service reuse. Playwright is a development tool and is absent from the installer.
