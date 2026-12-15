# GameCareer live verification

The original cloud proxy denied HTTPS CONNECT. After the runtime reported unrestricted access, public GET requests reached all four API hosts. No credentials or workarounds were used. Greenhouse and Lever documentation came from the vendors' public GitHub repositories. Ashby documentation was retrieved from developers.ashbyhq.com.

## What the files show

- [Verification](verification.json) records the discovery pass before final activation. Of 284 employers, 55 boards returned valid feeds, including four empty (Bad Robot Games, Bloxd, Modulate and Second Dinner). 27 employers had unsupported recruitment systems. 107 careers pages yielded no recognized board and 86 entries lacked a known careers page or board. Historical vacancy links provide candidates only. An accessible feed cannot prove company-wide hiring coverage. KRAFTON here covers its Montréal studio.
- Four board addresses returned 404 (Gamefam, Sensor Tower, Tripwire Interactive and Voodoo). Five careers pages required follow-up. Valve, Metacore and Bungie redirected. Guerrilla Games returned 500 and Obsidian Entertainment returned 403. These are discovery issues, separate from collection failures. Unity's old unity3d token also returned 404 during early checks. A public Workday listing now documents Unity as unsupported.
- [Final coverage CSV](coverage.csv), [JSON](coverage.json) and [grouped summary](summary.csv) reflect the final monitoring choices. Verification had 44 enabled. Gamefam and Tripwire Interactive were turned off after their 404s. ESL FACEIT Group was enabled after verifying its embedded board. Twelve connected mixed-business employers remain off for review. No live vacancies from these employers were ingested. Teamtailor has nine leads and Workable eight. Review permitted access and employer ownership before adding connectors.
- [Diagnostics](diagnostics.json) preserves the failed Phase 1 run and successive larger cohorts. Runs 2–3 checked two boards. Runs 4–5 checked 42. Runs 6–7 each checked 43, with 44 successful HTTP requests including pagination. The database was preserved across runs.
- [Repeat comparison](repeat.json) covers runs 6–7. Run 6 added 22 roles to the prior 1,353. Run 7 returned 1,375 unchanged records, zero new, zero updated, zero redundant rows within feeds, zero closures and zero failures. All 1,375 IDs, first-discovery times and content hashes stayed stable and every last-seen time advanced. No actual material change or closure occurred during this pair. Those paths were exercised offline.

| Adapter | Collected boards | Public records per final pass |
| --- | ---: | ---: |
| Greenhouse | 22 | 887 |
| Lever | 10 | 364 |
| Lever EU | 2 | 25 |
| Ashby | 9 | 99 |
| Total | 43 | 1,375 |

SQLite contained 1,375 open rows, distinct canonical and application URLs for every row, and no missing descriptions. There were 1,371 distinct hashes. Some Roblox and Xsolla postings share identical text while retaining separate external IDs and application URLs. These remain distinct postings. No job title or geographic filtering was used.

The SQLite database remains local. Reports contain operational metadata only. Future runs will have different results. Run the following in backend to audit a local database with Python after collection.

```sh
source .venv/bin/activate
python - <<'PY'
from sqlalchemy import text
from models import Session
with Session() as db:
    print(db.execute(text("""SELECT count(*), count(distinct canonical),
        count(distinct apply), count(distinct content_hash),
        sum(coalesce(length(original),0)=0) FROM vacancies WHERE status='open'""")).one())
PY
```
