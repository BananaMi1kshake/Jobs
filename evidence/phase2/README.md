# Phase 2 evidence and completion report

**Operational acceptance remains blocked.** The registry passed 750 entries. The targets of 150 connected employers, 3,000 distinct vacancies and two successful full live passes remain open.

## What was measured

| Metric | Phase 1.5 | Phase 2 |
| --- | ---: | ---: |
| Employers and leads | 284 | 802 |
| Identifiers validated at least once | 55 | 62 |
| Last board check successful | 55 | 12 |
| Enabled | 43 | 43 |
| Open inventory retained locally | 1,375 | 1,393 |
| Offline automated tests passed | 53 | 89 |

The 12 connected statuses come from prior successful checks of disabled mixed-business employers. One of those feeds was empty. None of the 12 were refreshed successfully during Phase 2. A previously verified board can be classified as a lead after a network failure. There are 776 lead-status rows, 10 unsupported and four unavailable. The broader mixed-business review queue includes 31 rows. No mixed business was automatically approved. Company identity and hiring eligibility are distinct from API validation. No independent count of legally verified companies is claimed.

[Coverage CSV](coverage.csv) · [Coverage JSON](coverage.json) · [Summary by ATS and industry](summary.csv) · [Per-system CSV](systems.csv) · [Per-system JSON](systems.json)

## Network and retrieval

Public GET responses arrived early in the session. Later requests to unrelated public hosts consistently returned HTTP 503 with an upstream connection error. The environment still reported unrestricted access. Root cause is unknown. [Run 8](diagnostics.json) attempted all 43 enabled sources, with 129 HTTP attempts including retries, zero successes, 54.604 seconds elapsed, zero insertions and zero closures. A second successful live pass was impossible. Historical runs 1–7 are retained for comparison.

[Captured public feeds](captures.json) records endpoint, receipt timestamp, original response SHA-256 and parsed role references. Seven real public responses were parsed offline after retrieval. Workable returned one ZeptoLab posting and 20 Homa rows. Twelve Homa rows were additional locations on eight distinct postings. Teamtailor returned five SYBO postings and empty Madbox, Arrowhead and TapNation RSS feeds. Recruitee returned four CrazyGames postings. The 18 unique observations were reconciled into local SQLite with the original observation times, without inferring closures or declaring the later failed checks successful. No synthetic responses were stored. Raw descriptions and original source fields remain local.

[Priority checks](priority.json) includes all nine original Teamtailor and eight Workable employers, two Recruitee companies and three additional candidates. All 22 returned 503 during the later verification attempt. [Recovered checks](recovered-checks.json) records six generic candidates and Panic Button, also blocked. Seven checks were explicitly identified as upstream errors after diagnostic handling was extended. All 72 HTTP 503 outcomes include those seven. The 78 failed-source states also include legacy non-503 failures. See [connector and access limitations](../../PHASE2.md). SmartRecruiters' public API robots rules excluded this client. HeadHunter rejected the anonymous request with HTTP 403. Registered authentication remains untested.

## Employer discovery

[Survey CSV](recovery.csv) · [Survey JSON](recovery.json) · [Seed expansion](../../backend/expansion.csv)

The survey includes all 198 earlier leads plus four unavailable identifiers and nine Teamtailor entries. It retrieved 111 homepages and 92 careers pages among the 198. Retrieval alone cannot confirm ownership. In that group 59 careers pages had no recognized evidence, 29 had structured or linked leads and four yielded ATS candidates. The remaining 106 lacked a usable careers response. Panic Button linked Greenhouse, MachineGames linked a shared Workday tenant and People Can Fly linked SmartRecruiters. Bend Studio linked the Sony Interactive Entertainment parent board. It was not enabled a second time.

Gamefam still linked its old candidate. Voodoo, Sensor Tower and Tripwire Interactive could not be revalidated during the outage. No replacement identifier was established. Old 404 endpoints were not retried. Bungie resolved to a filtered PlayStation page, Metacore redirected to its home page, Obsidian exposed job links, Guerrilla returned 500 and Valve could not be confirmed. No board was inferred solely from a parent relationship.

The 518 additions are leads. Sources include [game Germany](https://www.game.de/en/members/), [FLEGA](https://www.flega.be/members/), public lists of [developers](https://en.wikipedia.org/wiki/List_of_video_game_developers), [indies](https://en.wikipedia.org/wiki/List_of_indie_game_developers) and [publishers](https://en.wikipedia.org/wiki/List_of_video_game_publishers), plus curated industry website references. Wikipedia contributors are credited through the linked lists and per-entry references. Current activity, ownership and hiring remain unconfirmed for these directory leads. 218 entries lack a known official domain. The association survey was interrupted by the outage. No country-specific coverage claim is made for these leads.

## Inventory and eligibility

[Overview CSV](overview.csv) · [Overview JSON](overview.json) · [Function by geography](roles.csv)

The requested commercial, relations, publishing, production and ecosystem categories contain 84 title matches. None received an explicit worldwide or Kazakhstan classification. There are 12 regional, 14 conditional, five remote with unconfirmed eligibility, 44 restricted and nine unknown. The geographic classifier uses source evidence and conservative priority. A remote mention alone is inconclusive. Title categories and language estimates are heuristic. These results do not establish candidate fit, employer hiring permission or absence of suitable jobs.

## Integrity and checks

[Migration and inventory audit](integrity.json) · [Offline replay](replay.json) · [Tests](tests.txt)

All prior vacancy IDs, hashes, discovery dates, last-seen dates and statuses survived. All 1,393 canonical URLs and all 1,393 application URLs were distinct. There were 1,389 hashes and no missing original descriptions. The original database held one profile and zero applications or analyses. Application preservation was also exercised in a synthetic migration test. An isolated replay of the stored inventory inserted 1,393 on its first pass and zero on the second. All repeated observations retained IDs and advanced last-seen timestamps. This checks reconciliation only.

All 53 prior tests and 36 new offline cases passed. Ruff, Alembic drift check, fresh migrations, repeat seed merge and production frontend build passed. Chromium verified current employer and vacancy counts, ATS and function filters, failure diagnostics and mobile width. The Mac instructions were prepared on Linux. Use [the operating guide](../../PHASE2.md) to retry the live checks and regenerate reports on a permitted network.
