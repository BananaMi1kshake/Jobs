# GameCareer Phase 2

[Results and limitations](evidence/phase2/README.md) · [Original baseline](evidence/README.md) · [Manual analysis contracts](MANUAL.md)

## Run on a Mac

Use Homebrew and a trusted checkout. From the repository root, these commands install dependencies, migrate SQLite, merge the two seed files, verify sources, run two passes on the same enabled and successfully verified cohort, and start both development servers on success.

```sh
brew install python@3.12 node@24
./verify-local.sh --dashboard
```

The workflow makes public network requests. Only load trusted registry and careers links. Previously disabled sources stay disabled. To inspect reports after failed verification or run the servers independently see [the main README](README.md). A successful subset cannot demonstrate that every configured source works. Compare eligible, enabled and successful counts.

Manual backend steps from the root follow. Back up an idle database first. Keep the same DATABASE_URL for migration, API, collection and reporting. No setup command clears an existing database.

```sh
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
alembic upgrade head
python prepare.py
alembic check
python -m pytest -q
```

Use the backend directory and active virtual environment for the remaining commands. To retry live verification and explicitly activate individual reviewed boards, first inspect the official careers links, identifiers and outcomes.

```sh
python verify.py --scope enabled --output enabled.json
python verify.py --employer "Homa" --output homa.json
python verify.py --employer "Homa" --activate
python workflow.py
python reports.py
python replay.py
```

Only use --activate after checking ownership. Existing unclassified, mixed or rejected employers are gated by the review policy. replay.py performs two offline passes from current open rows in a temporary SQLite database. It exercises reconciliation only. It cannot verify networks, parsers or source freshness. A new database starts empty. Reports under backend/reports are regenerated. The committed evidence directory contains separate snapshots.

## Collection operations

```sh
python collect.py collect
python collect.py collect --source teamtailor
python collect.py collect --employer "Riot Games"
python collect.py collect --mode new
python collect.py collect --mode failed
python collect.py collect --mode due
WORKABLE_INTERVAL=1.5 WORKABLE_REFRESH_HOURS=12 CONCURRENCY=3 python collect.py collect --mode due
```

These commands target enabled eligible sources. Unavailable identifiers are skipped until corrected in the registry. A newly verified source has a validation timestamp but no prior successful ingestion. The failed mode selects consecutive failures or a current error. Due uses last collection attempt. An OS file lock next to the SQLite database rejects overlapping collectors on Linux and macOS. Avoid editing, verifying or migrating while collecting. The lock is released on exit. The lock file may remain. Use one host per database.

Default values are CONCURRENCY=4, REQUEST_INTERVAL=0.5 seconds per system, TIMEOUT=20 seconds per HTTP operation, REFRESH_HOURS=24 and GRACE_HOURS=72. Override timing for any adapter with its uppercase name followed by _INTERVAL or _REFRESH_HOURS. Transient requests have at most three attempts with exponential delays. An explicit Retry-After ends the check. Wait before retrying. Source requests and HTTP 2xx totals include robots checks and pagination. A successful source requires normalized records or a validated empty response. The legacy duplicate counter includes unchanged records. The prevented metric counts redundant feed rows, including Workable location variants.

Complete authoritative feeds require two successful absences across the grace period before closure. Errors roll back the source transaction. Teamtailor RSS, Workable widgets, generic pages and HH searches do not establish completeness. Their omissions never close roles. Search results and individual captures never imply a company-wide hiring policy. Distinct posting IDs with identical text can represent separate requisitions. Reuse of a closed URL with a changed identifier and materially different content requires review.

## Source contracts and access

| Registry source | Identifier and public mechanism | Constraints |
| --- | --- | --- |
| greenhouse, lever, lever_eu, ashby | [Existing API contracts](README.md) | Existing feed format and pagination checks remain in place. |
| teamtailor | A verified tenant slug or explicit public careers hostname. Parse jobs.rss and same-origin next links, GUID, description, location, department and publication date. | [Teamtailor API](https://docs.teamtailor.com/) requires authentication. This adapter only reads advertised public RSS. The posting link is the application entry point. Some feeds may be truncated or unavailable. |
| workable | Public account slug. Use [the public widget](https://apply.workable.com/api/v1/widget/accounts/zeptolab?details=true) with details. | No access to [customer APIs](https://workable.readme.io/reference/getting-started). Group repeated locations only for a matching shortcode, title, description and links. Preserve all variants. Verify a parent account before attributing its vacancies to a studio. |
| recruitee | Tenant slug for the [public offers feed](https://docs.recruitee.com/reference/offers-1). | Follow explicit same-origin next links. Preserve description and requirements. Completeness assumes the public offers list covers listed jobs. |
| smartrecruiters | [Posting API](https://developers.smartrecruiters.com/docs/posting-api) investigated. | [API robots policy](https://api.smartrecruiters.com/robots.txt) disallowed this client. No connector or workaround. |
| generic | Trusted HTTPS careers URL as the identifier. | Require [JobPosting](https://schema.org/JobPosting) JSON-LD, title, a posting URL and at least 60 characters of readable description. Explicit links alone remain leads. Skip known expired postings. Only same-origin detail links and bounded XML sitemap entries. No JavaScript execution. |
| hh | Numeric HeadHunter employer ID. | Requires an authorized token and application identification. Never use presence on hh.kz to determine eligibility. |

Generic checks use PAGE_DEPTH=1, PAGE_LIMIT=14 logical requests including robots and redirects, and PAGE_INTERVAL=0.5 seconds. HTTP retries have separate bounds. Follow public HTTPS links only. Respect robots exclusions, page indexing directives, challenges, authentication and errors. The collector does not solve CAPTCHAs. Check site terms before use. Store private configuration outside Git.

### HeadHunter

Read the [official documentation](https://api.hh.ru/openapi/redoc) and [OpenAPI specification](https://api.hh.ru/openapi/specification/public). Register your application through [dev.hh.ru](https://dev.hh.ru/), obtain permitted OAuth access for the requested methods and confirm applicable usage terms. Supply HH_TOKEN as a bearer token via a secure environment setting and HH_USER_AGENT as your registered application name/version with contact information. Do not paste credentials into source files, reports or chat. Anonymous requests may be refused or challenged. This implementation stops without credentials. Ordinary collection needs neither setting when HH is disabled.

```sh
python hh_search.py --area 40 --output hh-kazakhstan.json
python hh_search.py --area 40 --area 16 --area 97 --output hh-regional.json
python hh_search.py --remote --query 'gamedev OR game development OR геймдев' --output hh-remote.json
```

Confirm current area IDs in the HH areas dictionary before use. Repeat --area to choose markets. Use --employer with an official numeric ID to narrow the query. The API search window is capped at 2,000 results. Requests fetch individual public details, preserve Russian Unicode, pay, workplace and employment fields, dates and URLs. Review files can contain arbitrary employers and remain outside the production inventory. For monitored collection configure a reviewed employer with source hh and numeric identifier. That mode retrieves employer vacancies without title filtering. No authenticated HH result was available in this run.

## Discovery and business review

- registry.csv retains the Phase 1.5 seed and expansion.csv adds sourced leads. prepare.py merges them, assigns candidate routes and known parent relationships, and refreshes deterministic geographic evidence. Leadership, ownership and active hiring are not inferred from a directory. Blank domains mean unknown. The parent field never supplies a child board.
- leads.py accepts CSV with name, website, industries, discovery, source_url and optional parent and careers. Its directory function takes approved HTML, CSS selectors for records, names and links, a source URL, segment and source kind. Use it for permitted publisher portfolios, accelerator lists, associations, conferences, investment portfolios and job directories. Pass rows to merge in a database transaction. Exact normalized name and domain collisions are returned for manual review. Explicit subsidiaries can share a domain. Never replace a curated registry with scraped data.
- recover.py surveys official websites and one explicit careers link. DISCOVERY_CONCURRENCY defaults to 8. The output is append-only JSONL. Check results before editing the exported registry. Supported hosted pages and embedded board URLs can identify a candidate. Discovery alone does not validate a source. Multiple boards or shared owner pages require human review.
- To add or repair a source, export the registry, edit the matching row, keep it disabled until ownership is reviewed, and import it. Do not retry a known dead URL without changed evidence. Discovery and verification timestamps are separate from collection. SourceCheck and Review preserve check and decision history. Historical results from Phase 1.5 remain in the original evidence files.

```sh
python recover.py --original
python recover.py --employer "Hello Games"
python collect.py export ~/gamecareer-registry.csv
# After editing the exported file
python collect.py import ~/gamecareer-registry.csv
python verify.py --employer "Hello Games"
```

Use `python policy.py --help` to review one employer or use --vacancy with its internal vacancy ID to record a separate assessment. Supply the exact employer name, one of video_games, technology, mixed, gambling or unclassified, a decision (approve, reject or pending), a reason and an evidence reference. Approving requires a classified non-gambling business. Primary gambling is excluded. A successful verified source is required for activation. Pending and rejected decisions block collection. Vacancy decisions are separate historical annotations and never overwrite the job or application. The word gaming alone never triggers exclusion.

The dashboard shows current source outcomes and the latest retained inventory. Counts by title, script or language and geography are preliminary. Categories are mutually exclusive. Contradiction warnings do not establish eligibility. The included evidence reports distinguish observed network results, stored inventory and offline replay. No AI integration or automated application workflow was added.
