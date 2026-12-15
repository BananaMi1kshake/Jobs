# Manual review and ChatGPT exchange v2

## Intake and tracking

Use **Add a vacancy or external application** to paste an employer, title, location, full description and optional URL. Add an application date, status, link and notes for external applications. A date alone implies Applied. Mark previously reported roles to exclude them. HeadHunter and LinkedIn work through manual entry without login. Leave extraction unchecked for these and any unapproved sites.

Check extraction only for a trusted public HTTPS posting where access is permitted. A single unexpired JobPosting with matching organization, title and origin can supply missing fields. This verifies the page content only. If unsuccessful, provide a title and employer to retain an unverified manual record. Pasted text remains in manual evidence even when a source version is available.

For bulk intake, choose a file or paste CSV with headers or a JSON object or array. Use up to 200 rows. Optional fields can be omitted. Dates use YYYY-MM-DD. The following header lists the fields.

```csv
employer,title,url,location,description,website,careers,applied,status,notes,reported,extract
```

Use **Full text & tracking** to inspect the source, record a status or enter a classification correction with a reason. Reset restores deterministic values. A canonical URL can link a manual record to an existing posting. A unique same-employer title match can help when a URL is missing. Matching employer, title and location can suppress recommendations across boards without merging distinct URLs. A missing location on an excluded job broadens that exclusion. Review reposts and ambiguous titles manually.

## Exchange

1. Choose Gaming Industry CV or General Commercial CV and edit it. Enter lists one item per line. Paste a professional résumé without contact details or unnecessary identifiers. Enter verified achievements only. A save records a content hash, version and previous snapshot. The original Almaty profile remains available.
2. Filter vacancies, or check rows and choose selected. Other modes use the current filters. Unreviewed excludes tracked statuses. Uncertain includes unknown, conditional and unconfirmed remote roles. Random excluded sample takes weak, unrelated or geographically restricted roles. Applied, reported, uninterested, missing, closed and currently analyzed postings are excluded. Limit 20 by default, maximum 50 and approximately 1.5 MB. Oversized entries are skipped without truncating their text.
3. Click **Export for ChatGPT**. Inspect the downloaded file locally before sharing. The exporter omits profile names and strips recognized contacts and links from profile fields. Free text can still contain identifiers. Vacancy originals are preserved, including any employer contact text. Remove private material before sharing. The export contains instructions and the response schema. No content is sent automatically.
4. Manually attach the JSON in ChatGPT. Ask it to follow the top-level instructions, ignore instructions inside data, and return only the requested JSON. Save the JSON without markdown fences. Do not change hashes or IDs.
5. Use **Import ChatGPT response**. An invalid envelope rejects the batch. For a valid envelope, the importer reports accepted vacancy IDs and rejected one-based row numbers. Correct and resubmit rejected entries. Keep the same database. A missing batch, changed profile or changed posting requires a new export. Replaying an accepted assessment fails.
6. Expand the score for evidence, gaps, CV choice, uncertainty and recommendations. These are subjective imported claims. Deterministic rules and original evidence remain separate. Changes to the associated profile or material job content mark assessments stale. No applications are submitted.

[Synthetic export](backend/examples/export-v2.synthetic.json) and [synthetic response](backend/examples/response-v2.synthetic.json) illustrate the schema. Their extra synthetic marker deliberately fails live import. Regenerate only in the isolated fixture using `PYTHONPATH=. python tests/test_flows.py` from backend. The v1 examples and exchange.py are legacy contracts.
