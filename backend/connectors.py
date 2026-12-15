import asyncio
import html
import os
import re
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, HttpUrl, TypeAdapter

from generic import generic
from geo import classify
from health import Paused
from models import digest
from sources import hh, recruitee, teamtailor, workable


class Job(BaseModel):
    external_id: str
    title: str
    original: str
    description: str
    location: str
    employment: str | None = None
    department: str | None = None
    url: str
    apply: str
    canonical: str
    salary: dict | list | str | None = None
    currency: str | None = None
    published: datetime | None = None
    raw: dict
    geography: str
    evidence: list[str]
    content_hash: str


def normalize(
    raw,
    *,
    key,
    title,
    url,
    original="",
    location="",
    employment=None,
    department=None,
    apply=None,
    salary=None,
    currency=None,
    published=None,
):
    if not key or not str(title or "").strip():
        raise ValueError("missing job identity")
    for link in [url, apply or url]:
        TypeAdapter(HttpUrl).validate_python(link)
    parts = urlsplit(url)
    query = sorted(
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.startswith("utm_") and k not in ("gh_src", "lever-source")
    )
    canonical = urlunsplit(
        (
            parts.scheme,
            parts.netloc.lower(),
            parts.path.rstrip("/"),
            urlencode(query),
            "",
        )
    )
    text = original or ""
    for _ in range(2):
        if re.search(r"<[a-zA-Z]", text):
            break
        text = html.unescape(text)
    description = (
        BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
        if re.search(r"<[a-zA-Z]", text)
        else text
    )
    location = location or ""
    department = department or None
    employment = employment or None
    geography, evidence = classify(location, description)
    date = datetime.fromisoformat(published) if published else None
    if date and date.tzinfo:
        date = date.astimezone(UTC).replace(tzinfo=None)
    return Job(
        external_id=str(key),
        title=title,
        url=url,
        canonical=canonical,
        apply=apply or url,
        original=original or "",
        description=description,
        location=location,
        employment=employment,
        department=department,
        salary=salary,
        currency=currency,
        published=date,
        raw=raw,
        geography=geography,
        evidence=evidence,
        content_hash=digest(
            [
                title,
                " ".join(description.split()),
                location,
                employment,
                department,
                salary,
                currency,
            ]
        ),
    )


ENDPOINTS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
    "lever": "https://api.lever.co/v0/postings/{board}",
    "lever_eu": "https://api.eu.lever.co/v0/postings/{board}",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{board}",
}


class Feed:
    job = staticmethod(normalize)
    complete = True
    kind = ""

    def __init__(self, client, lock, breaker=None):
        self.breaker = breaker
        self.client = client
        self.requests = self.responses_ok = 0
        self.endpoint = None
        self.lock = lock
        self.status = None

    async def get(self, url, **params):
        return (await self.request(url, params=params)).json()

    async def request(self, url, params=None, headers=None):
        for attempt in range(3):
            async with self.lock:
                await asyncio.sleep(
                    float(
                        os.getenv(
                            self.kind.upper() + "_INTERVAL",
                            os.getenv("REQUEST_INTERVAL", "0.5"),
                        )
                    )
                )
            if self.breaker and self.breaker.opened:
                raise Paused("Probable shared gateway failure")
            self.status = None
            try:
                self.requests += 1
                self.endpoint = str(httpx.URL(url, params=params) if params else url)
                response = await self.client.get(url, params=params, headers=headers)
                self.responses_ok += int(response.is_success)
            except httpx.TransportError as exc:
                if attempt == 2 or isinstance(exc, httpx.ProxyError):
                    raise
            else:
                self.status = response.status_code
                if self.breaker:
                    self.breaker.observe(response)
                if (
                    self.status not in (429, 500, 502, 503, 504)
                    or (self.breaker and self.breaker.opened)
                    or attempt == 2
                    or "retry-after" in response.headers
                ):
                    if headers is None:
                        response.raise_for_status()
                    return response
            await asyncio.sleep(2**attempt)


def rows(data):
    if not isinstance(data, list):
        raise TypeError("expected list")
    return data


async def greenhouse(feed, board):
    data = await feed.get(ENDPOINTS["greenhouse"].format(board=board), content="true")
    jobs = rows(data["jobs"])
    if data["meta"]["total"] != len(jobs):
        raise ValueError("partial Greenhouse feed")
    return [
        normalize(
            j,
            key=j["id"],
            title=j["title"],
            url=j["absolute_url"],
            original=j.get("content"),
            location=(j.get("location") or {}).get("name"),
            department=", ".join(d["name"] for d in j.get("departments") or []),
            published=j.get("first_published"),
            salary=j.get("pay_input_ranges"),
        )
        for j in jobs
    ]


def lever_job(j):
    c = j.get("categories") or {}
    salary = j.get("salaryRange")
    full = "\n".join(
        filter(
            None,
            [
                j.get("description") or j.get("descriptionPlain"),
                *[
                    f"{part.get('text', '')} {part.get('content', '')}"
                    for part in j.get("lists") or []
                ],
                j.get("additional") or j.get("additionalPlain"),
            ],
        )
    )
    return normalize(
        j,
        key=j["id"],
        title=j["text"],
        url=j["hostedUrl"],
        apply=j.get("applyUrl"),
        original=full,
        location=" · ".join(
            filter(
                None,
                [
                    c.get("location"),
                    *(c.get("allLocations") or []),
                    j.get("workplaceType"),
                ],
            )
        ),
        employment=c.get("commitment"),
        department=c.get("department") or c.get("team"),
        salary=salary,
        currency=(salary or {}).get("currency"),
    )


async def lever(feed, board, kind="lever"):
    jobs = []
    ids = set()
    for page in range(500):
        data = rows(
            await feed.get(
                ENDPOINTS[kind].format(board=board),
                mode="json",
                skip=len(jobs),
                limit=100,
            )
        )
        for j in data:
            if j["id"] in ids:
                raise ValueError("unstable Lever pagination")
            jobs.append(lever_job(j))
            ids.add(j["id"])
        if len(data) < 100:
            return jobs
    raise ValueError("pagination limit")


async def ashby(feed, board):
    data = await feed.get(
        ENDPOINTS["ashby"].format(board=board),
        includeCompensation="true",
    )
    jobs = []
    for j in rows(data["jobs"]):
        if j.get("isListed") is False:
            continue
        salary = j.get("compensation")
        jobs.append(
            normalize(
                j,
                key=j.get("id")
                or urlsplit(j["jobUrl"]).path.rstrip("/").split("/")[-1],
                title=j["title"],
                url=j["jobUrl"],
                apply=j.get("applyUrl"),
                original=j.get("descriptionHtml") or j.get("descriptionPlain"),
                location=" · ".join(
                    filter(
                        None,
                        [
                            j.get("location"),
                            *[
                                x.get("location")
                                for x in j.get("secondaryLocations") or []
                            ],
                            j.get("workplaceType")
                            or ("Remote" if j.get("isRemote") else None),
                        ],
                    )
                ),
                employment=j.get("employmentType"),
                department=j.get("department"),
                salary=salary,
                currency=(salary or {}).get("currencyCode"),
                published=j.get("publishedAt"),
            )
        )
    return jobs


async def lever_eu(feed, board):
    return await lever(feed, board, "lever_eu")


ADAPTERS = {
    "generic": generic,
    "teamtailor": teamtailor,
    "workable": workable,
    "recruitee": recruitee,
    "hh": hh,
    "lever_eu": lever_eu,
    "greenhouse": greenhouse,
    "lever": lever,
    "ashby": ashby,
}
