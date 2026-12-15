"""Inspect one home and one explicit careers page per registry entry. Never enable a candidate."""

import asyncio
import json
import os
import re
from pathlib import Path
from urllib.parse import urljoin

import httpx

from discovery import detect
from discovery_helpers import html_page
from models import now
from public_web import PublicWeb


def links(soup, url):
    for a in soup.select("a[href]"):
        if "nofollow" in a.get("rel", []):
            continue
        text = a.get_text(" ", strip=True)
        if len(text) < 65 and re.search(
            r"\b(careers?|jobs|work with us|join (?:us|the team|our team)|vacancies|вакансии|карьера|работа|open positions|karriere)\b",
            text,
            re.IGNORECASE,
        ):
            link = urljoin(url, a["href"])
            if link.startswith("https:"):
                yield link


async def inspect(client, row):
    out = {
        "name": row["name"],
        "checked": str(now()),
        "website": row["website"],
        "careers": row.get("careers"),
        "candidates": [],
    }
    web = PublicWeb(client, 18)
    home_link = None
    for stage in ["home", "jobs"]:
        u = row["website"] if stage == "home" else row.get("careers") or home_link
        if not u:
            continue
        try:
            r = await web.fetch(u)
            soup = html_page(r)
            url = str(r.url)
            out[stage] = url
            out[stage + "_title"] = soup.title.get_text(strip=True)[:120]
            if stage == "home":
                home_link = next(links(soup, url), None)
                out["home_link"] = home_link
            else:
                out["candidates"] = detect(url, r.text)
                out["schema"] = bool(re.search('"JobPosting"', r.text))
                out["job_links"] = list(
                    dict.fromkeys(
                        urljoin(url, t["href"])
                        for t in soup.select("a[href]")
                        if re.search(
                            r"/(?:vacancies|jobs|careers|positions|job|openings)/[^/?#]{3,}",
                            t["href"],
                        )
                        and "nofollow" not in t.get("rel", [])
                    )
                )[:4]
                out["reason"] = (
                    "candidate"
                    if out["candidates"]
                    else "structured or linked leads"
                    if out["schema"] or out["job_links"]
                    else "No supported board or posting evidence"
                )
        except (ValueError, httpx.HTTPError) as exc:
            out[stage + "_error"] = (str(exc) or type(exc).__name__).splitlines()[0][
                :220
            ] or type(exc).__name__
    out.setdefault(
        "reason",
        out.get("jobs_error") or out.get("home_error") or "No explicit careers link",
    )
    return out


async def recover(rows, path):
    sem = asyncio.Semaphore(int(os.getenv("DISCOVERY_CONCURRENCY", "8")))
    async with httpx.AsyncClient(timeout=12) as client:

        async def task(row):
            async with sem:
                result = await inspect(client, row)
                with path.open("a") as f:
                    print(json.dumps(result, ensure_ascii=False), file=f)

        await asyncio.gather(*(task(row) for row in rows))


if __name__ == "__main__":
    import argparse

    from sqlalchemy import select

    from models import Employer, Session

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--original", action="store_true", help="Repeat Phase 1.5 lead survey"
    )
    parser.add_argument("--employer")
    parser.add_argument("--output", default="reports/recovery.jsonl")
    args = parser.parse_args()
    if args.original:
        baseline = json.loads(Path("../evidence/coverage.json").read_text())[
            "employers"
        ]
        rows = [
            r
            for r in baseline
            if r["verification"] in ("lead", "unavailable")
            or r["source"] == "teamtailor"
        ]
    else:
        with Session() as db:
            rows = [
                {"name": e.name, "website": e.website, "careers": e.careers}
                for e in db.scalars(select(Employer))
                if (e.website or e.careers)
                and (
                    e.name == args.employer
                    if args.employer
                    else e.verification == "lead"
                )
            ]
    dest = Path(args.output)
    dest.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(recover(rows, dest))
