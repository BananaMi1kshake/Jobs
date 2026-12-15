# GameCareer recovery and search quality

Measurements from 15 December 2026 UTC, using the environment clock. [Local guide](../../PHASE25.md) · [Manual intake and exchange](../../MANUAL.md)

**Zero new automatic discoveries met both the professional and explicit geographic criteria.** Three of 44 new listings matched the career rules. The Licensing and Retail Manager, Scout Lead and Community Manager roles all advertised other locations. Four existing Xsolla postings explicitly listed Almaty. Lever supplied all four. A separate manual benchmark check found a worldwide business development opportunity at Favo Games. It remains outside the automatic count.

## Recovery and activation

[Live results by source](network.json) · [Activation attempts](activation.json) · [Monitoring priorities](priority.json) · [Integrity](integrity.json)

The previous run failed on 43 sources after 129 attempts. Matching upstream connection errors across unrelated services suggest a shared gateway issue. No root cause was established. All 43 previously failing sources recovered during each of the following two live runs. These runs completed before the interruption. Resuming development required no repeated employer requests.

| Run | Passed | Failed / skipped | HTTP attempts / 2xx | Raw | Unique | New | Updated | First missing | Closed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 9 | 59 | 0 / 0 | 77 / 76 | 1,457 | 1,431 | 44 | 4 | 6 | 0 |
| 10 | 59 | 0 / 0 | 77 / 76 | 1,457 | 1,431 | 0 | 0 | 0 | 0 |

Every final source check returned 200. Each run had one non-2xx intermediate request. Its precise cause was not captured. Both runs included 45 complete feeds and 14 partial feeds. Workable reported 59 rows representing 33 postings. All 1,431 repeat observations were unchanged. Six earlier records remain potentially closed pending the grace period. Their IDs are 95, 171, 654, 959, 963 and 1307. All 1,437 stored records have distinct canonical and application URLs. Distinct URLs can still represent similar positions.

The pre-migration backup remains private at backend/reports/baseline25.db. SQLite integrity and foreign keys passed. The comparison checked employer IDs and names, vacancy IDs, employer associations, first discovery and original text, plus all pre-existing columns of the other recorded tables. Zero missing or changed rows on those checks. No applications or analyses existed at baseline.

Of 21 eligible disabled candidates, 16 passed and were activated. ZeptoLab, CrazyGames, Homa, SYBO, Madbox, TapNation and Arrowhead had previously returned valid responses. Team17, Snowprint, IO Interactive, Embark, Coffee Stain, Rebellion, Raw Fury, PlaytestCloud and Jagex newly passed. Four feeds were empty at verification. Stunlock returned HTTP 500. Hello Games, Firaxis, Facepunch and Gaijin yielded links without validated JobPosting data. The shared d3t identifier remained out of scope. Twelve previously verified mixed or pending employers stayed disabled. No HH requests were needed.

The resulting 803 records include one new pending Yodo1 lead. Of 71 historically validated recruitment sources, 59 were enabled and refreshed. The benchmark independently corroborated eight employer brands, four represented in the registry. Legal identity verification across the full registry remains unmeasured. Priority scores favor candidate segments and observed commercial roles, followed by remote evidence, connector support, careers links and prior verification. Tags are research heuristics. They do not establish hiring eligibility.

## Search effectiveness

[CSV by system and segment](yield.csv) · [Detailed employer results and four direct links](effectiveness.json)

| System | Refreshed employers | Open listings | Specific listings | Relevant | Relevant yield | Relevant and explicit | New |
|---|---:|---:|---:|---:|---:|---:|---:|
| Greenhouse | 22 | 884 | 878 | 34 | 3.85% | 0 | 1 |
| Lever | 10 | 363 | 336 | 38 | 10.47% | 4 | 0 |
| Lever EU | 2 | 25 | 25 | 4 | 16.00% | 0 | 0 |
| Ashby | 9 | 98 | 97 | 8 | 8.16% | 0 | 0 |
| Workable | 5 | 33 | 32 | 1 | 3.03% | 0 | 24 |
| Teamtailor | 9 | 24 | 24 | 2 | 8.33% | 0 | 19 |
| Recruitee | 2 | 4 | 4 | 0 | 0% | 0 | 0 |
| Total | 59 | 1,431 | 1,396 | 87 | 6.08% | 4 | 44 |

Raw counts cover the last run. Unique includes historical records. Fresh means last seen during the latest successful source check in the latest run within 48 hours of report generation. All 1,431 open listings met that test. Title rules separate 35 general invitations from 1,396 apparent specific postings. A listing in a feed cannot guarantee a funded opening. Yield divides by all open listings. Explicit relevant yield was 4/363 for Lever and 4/1,431 overall. Useful share divides the relevant explicit count by the overall relevant explicit count. Each employer contributes once to its primary segment. New means absent from the baseline with no manual or exclusion evidence. Personal prior knowledge beyond recorded evidence cannot be inferred.

The 87 matches comprise 49 direct, 15 transferable and 23 transition possibilities. Of these, 78 were restricted, four were Kazakhstan-compatible, one conditional and four remote unconfirmed. None was explicitly worldwide. No genuine manual postings, saved or applied vacancies or imported assessments were created. All 1,431 active listings await review. All synthetic interactions used separate temporary databases.

## Professional and geographic audit

[Baseline matrix](baseline.json) · [All 1,393 decisions with evidence](classification.jsonl) · [116 additional review IDs](sample.json)

Every baseline title and description went through the new rules. The review included the 84 former target titles, promoted candidates from the remaining population, Cyrillic fragments, and samples from weak and unrelated groups. The sample supported rule development and cannot estimate unbiased accuracy. English predominated. No Russian-language titles were present. Russian phrases in real descriptions were sparse. Russian titles, responsibilities and geography were additionally tested with synthetic fixtures.

| Old target group | Restricted now | Conditional now | Kazakhstan now | Remote unconfirmed now |
|---|---:|---:|---:|---:|
| Regional (12) | 12 | 0 | 0 | 0 |
| Conditional (14) | 13 | 0 | 1 | 0 |
| Remote unconfirmed (5) | 2 | 0 | 0 | 3 |
| Unknown (9) | 9 | 0 | 0 | 0 |
| Restricted (44) | 43 | 1 | 0 | 0 |

Of the 84 titles, 32 were direct, five transferable, two transition, 24 weak and 21 unrelated. The other 1,309 produced 15 direct, ten transferable and 20 transition flags. These are professional signals before geographic review. The following findings explain material changes.

- IDs 521, 524, 526 and 528 explicitly list Almaty among multiple locations. The first three fell outside the old title buckets. ID 528 had matched UTC inside “outcomes”. Timezone abbreviations now require boundaries. The CIS phrase alone never proves eligibility.
- ID 1186 says “Los Angeles-based preferred” and asks for timezone flexibility. A preference and company headquarters do not mandate residency. ID 497 includes eligibility to work in China. ID 477 explicitly rules out fully remote work. IDs 507 and 707 advertise specific cities despite remote labels. Those two are conservative geographic screens pending clarification.
- IDs 1290, 1306 and 1321 lack explicit country access. An APAC sales territory or conference travel is insufficient. The report preserves matching text from normalized descriptions and advertised locations. Raw metadata and original markup remain local. Separate employer-wide hiring policies were not systematically validated.
- Technical, finance and support functions can mention partnerships or publishing without owning those activities. ID 210 concerns tools and automation. IDs 227, 455 and 1113 surfaced through influencer relationships, commercial portfolio modelling and licensing duties. ID 695 manages platform partnerships. Generic marketing, production and operations remain weak without more evidence.

## Discovery benchmark and source research

[Versioned input](../../backend/benchmark-v1.csv) · [Case outcomes](benchmark.json) · [Public access checks](research.json)

Recall was **1/4 (25%)** across independently observed public listings with an application action, including unsupported sources. The one exact automated match was Xsolla 519, confirmed separately on the hosted job page. Regional variants were excluded. Favo Games advertised “Remote · anywhere”. Yodo1 listed Senior Game Scout as remote. SnoopGame QA listed Business Development Manager on GameDev DOU. The latter two lack confirmed Kazakhstan eligibility in the role evidence. Restricting to employer-controlled pages gives 1/3. No application was attempted. Four cases were unverified, three inaccessible and zero confirmed expired. A blocked candidate domain does not establish employer identity. Absence from a page cannot establish expiration.

| Source | Evidence and decision |
|---|---|
| [Himalayas](https://himalayas.app/terms#api) | Public API terms permit personal use with attribution, original application links and expiry handling. A game publishing search supplied the Yodo1 lead. Only employer lead evidence was stored. No third-party listing was counted as a connected board. |
| [Remotive](https://github.com/remotive-com/remote-jobs-api) | Public API documentation requires attribution and links, describes a 24-hour delay, restricts redistribution and recommends at most four requests per day. An initial documentation path returned 404. No adapter enabled. |
| [Hitmarker](https://hitmarker.net/terms), [Work With Indies](https://www.workwithindies.com/terms), [InGame Job](https://ingamejob.com/en/terms), [Hakken](https://hakken.gg/terms) | Public pages were reachable. Terms restrict automated collection, crawling or bulk extraction. Manual research only. |
| [GameDev DOU](https://gamedev.dou.ua/), [GameJobs.co](https://gamejobs.co/), [Games Jobs Index](https://gamesjobsindex.com/), [WorkinGames](https://workingames.com/terms) | Reachable public indexes. No confirmed automated reuse permission for this workflow. Keep manual. |
| [game Germany](https://www.game.de/en/members/), [FLEGA](https://www.flega.be/members/) | Public membership directories were reachable. Use for identity research. No bulk expansion. Portfolio and conference referrals can use the reviewed lead workflow. |

## Verification

[Test and build output](tests.txt) records 138 passing tests, including the original 89. The full suite initially found a compatibility issue with HTTP 401. The verifier retains the established access-denied outcome and records authentication as a separate diagnostic. The outage simulation exercised two failing systems, two skipped sources, four attempts, no missing status and a successful next run. Live evidence covers recovery from the previous outage. No new live outage was induced.

Chromium on an isolated SQLite copy displayed 1,437 rows, filtered to three direct Kazakhstan matches, exported ID 521, imported a synthetic response, saved the role and marked the assessment stale after a CV edit. No ChatGPT session, paid services or actual application was used.
