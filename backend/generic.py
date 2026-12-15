"""Bounded public JobPosting discovery. Partial evidence never closes a vacancy."""

import json
import os
import re
from datetime import UTC, datetime
from urllib.parse import urldefrag, urljoin

from bs4 import BeautifulSoup

from discovery_helpers import html_page
from public_web import origin
from sources import parts, web, xml

JOB_PATH = re.compile(
    r"/(?:vacancies|vacancy|jobs?|careers?|positions|openings|vacancies|вакансии)/[^/?#]+",
    re.IGNORECASE,
)


def objects(data):
    if isinstance(data, list):
        for item in data:
            yield from objects(item)
    elif isinstance(data, dict):
        if "JobPosting" in str(data.get("@type", "")).split("/")[-1] and (
            data.get("@type")
            in (
                "JobPosting",
                "https://schema.org/JobPosting",
                "http://schema.org/JobPosting",
            )
            or isinstance(data.get("@type"), list)
            and "JobPosting" in data["@type"]
        ):
            yield data
        for field in ("@graph", "itemListElement", "item", "mainEntity"):
            yield from objects(data.get(field))


def structured(feed, soup, url, detail):
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.string or "")
        except ValueError:
            continue
        for j in objects(data):
            if j.get("validThrough"):
                try:
                    expires = datetime.fromisoformat(j["validThrough"])
                    if expires.tzinfo is None:
                        expires = expires.replace(tzinfo=UTC)
                    if expires < datetime.now(UTC):
                        continue
                except (TypeError, ValueError):
                    continue
            link = j.get("url") or (url if detail else None)
            desc = j.get("description")
            if (
                not link
                or not j.get("title")
                or not isinstance(desc, str)
                or len(BeautifulSoup(desc, "html.parser").get_text(strip=True)) < 60
            ):
                continue
            link = urldefrag(urljoin(url, link))[0]
            if origin(link) != origin(url) or (not detail and link == url):
                continue
            locs = j.get("jobLocation") or []
            places = []
            for loc in locs if isinstance(locs, list) else [locs]:
                addr = loc.get("address", loc) if isinstance(loc, dict) else loc
                if isinstance(addr, dict):
                    places.append(
                        parts(
                            *(
                                str(addr.get(k) or "")
                                for k in (
                                    "addressLocality",
                                    "addressRegion",
                                    "addressCountry",
                                    "name",
                                )
                            )
                        )
                    )
                else:
                    places.append(str(addr))
            req = j.get("applicantLocationRequirements") or []
            for area in req if isinstance(req, list) else [req]:
                places.append(area.get("name") if isinstance(area, dict) else str(area))
            salary = j.get("baseSalary")
            ident = j.get("identifier")
            if isinstance(ident, dict):
                ident = ident.get("value")
            yield feed.job(
                j,
                key=ident or link,
                title=j["title"],
                url=link,
                original=desc,
                location=parts(
                    *places,
                    "Remote" if j.get("jobLocationType") == "TELECOMMUTE" else None,
                ),
                employment=str(j.get("employmentType") or ""),
                salary=salary if isinstance(salary, dict) else str(salary or ""),
                currency=salary.get("currency") if isinstance(salary, dict) else None,
                published=j.get("datePosted"),
            )


async def generic(feed, board):
    feed.complete = False
    client = web(feed, int(os.getenv("PAGE_LIMIT", "14")))
    depth = int(os.getenv("PAGE_DEPTH", "1"))
    base = origin(board)
    queue = [(board, 0)]
    seen = set()
    found = {}
    feed.leads = []
    while queue and client.left > 0:
        url, level = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            r = await client.fetch(url, site=base)
            if url.endswith(".xml"):
                paths = [
                    t.text
                    for t in xml(r.text).findall("{*}url/{*}loc")
                    if t.text and JOB_PATH.search(t.text)
                ]
            else:
                soup = html_page(r)
                for j in structured(
                    feed, soup, str(r.url), level > 0 or bool(JOB_PATH.search(board))
                ):
                    found[j.canonical] = j
                paths = [
                    a["href"]
                    for a in soup.select("a[href]")
                    if "nofollow" not in a.get("rel", [])
                    and (
                        JOB_PATH.search(urljoin(url, a["href"]))
                        or re.fullmatch(
                            r"view (job|role)|job details|next|see position",
                            a.get_text(strip=True),
                            re.IGNORECASE,
                        )
                    )
                ]
                if level == 0 and depth > 0 and not paths and not found:
                    paths.extend(
                        client.rules[base].site_maps() or [base + "/sitemap.xml"]
                    )
            for link in paths:
                target = urldefrag(urljoin(url, link))[0]
                if target in seen or origin(target) != base:
                    continue
                if len(queue) < 200 and level < depth:
                    queue.append(
                        (target, level if target.endswith(".xml") else level + 1)
                    )
                if len(feed.leads) < 100:
                    feed.leads.append(target)
        except (ValueError, KeyError, TypeError) as exc:
            if level == 0:
                raise
            feed.leads.append(f"{url}: {exc}")
    feed.leads = [x for x in feed.leads if x not in found]
    if not found:
        raise ValueError(
            f"No verified JobPosting data ({len(feed.leads)} candidate links)"
        )
    return list(found.values())
