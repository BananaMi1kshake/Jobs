"""Local manual intake and evidence-preserving reverse discovery."""

import asyncio
import csv
import io
import json
from datetime import date

import httpx
from pydantic import BaseModel, ConfigDict, HttpUrl, TypeAdapter

from connectors import Feed, normalize
from discovery import detect
from discovery_helpers import html_page
from generic import structured
from leads import domain, normalized
from models import Application, Employer, Observation, Vacancy, digest, now
from public_web import PublicWeb, origin

STATUSES = [
    "Not reviewed",
    "Interested",
    "Saved",
    "Applied",
    "Interview",
    "Rejected",
    "Offer",
    "Withdrawn",
    "Not interested",
]
APPLIED = set(STATUSES[3:8])


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employer: str = ""
    title: str = ""
    url: str = ""
    location: str = ""
    description: str = ""
    website: str = ""
    careers: str = ""
    status: str = ""
    applied: str = ""
    notes: str = ""
    reported: bool = False
    extract: bool = False


def parse_entries(text):
    rows = (
        json.loads(text)
        if text.lstrip().startswith(("[", "{"))
        else list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))
    )
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 200:
        raise ValueError("Expected 1–200 entries")
    return [Entry.model_validate(r) for r in rows]


def track(db, v, row):
    if row.status not in STATUSES:
        raise ValueError("Unknown application status")
    if row.url:
        TypeAdapter(HttpUrl).validate_python(row.url)
    a = (
        db.query(Application)
        .filter_by(vacancy_id=v.id)
        .order_by(Application.id.desc())
        .first()
    )
    if not a:
        a = Application(vacancy_id=v.id)
        db.add(a)
    a.status = row.status
    if row.applied:
        a.applied = date.fromisoformat(row.applied)
    if row.url:
        a.url = row.url
    if row.notes:
        a.notes = row.notes
    return a


async def extract(row, transport=None):
    base = origin(row.url)
    if any(
        domain(base) == d or domain(base).endswith("." + d)
        for d in (
            "hh.kz",
            "hh.ru",
            "linkedin.com",
            "hitmarker.net",
            "workwithindies.com",
            "ingamejob.com",
            "hakken.gg",
            "hakken.games",
            "himalayas.app",
            "workingames.com",
            "gamejobs.co",
            "gamesjobsindex.com",
            "dou.ua",
            "remotive.com",
        )
    ):
        raise ValueError("Manual entry only for this domain")
    async with httpx.AsyncClient(timeout=12, transport=transport) as client:
        feed = Feed(client, asyncio.Lock())
        page = await PublicWeb(client, 6, feed).fetch(row.url, site=base)
        jobs = list(structured(feed, html_page(page), str(page.url), True))
        if len(jobs) != 1:
            raise ValueError("Expected one current JobPosting")
        job = jobs[0]
        org = job.raw.get("hiringOrganization") or {}
        name = org.get("name", "") if isinstance(org, dict) else ""
        if (
            not name
            or (row.employer and normalized(name) != normalized(row.employer))
            or (row.title and normalized(job.title) != normalized(row.title))
            or origin(job.url) != base
        ):
            raise ValueError("Posting identity mismatch")
        return job, name, org.get("sameAs")


async def intake(db, row, transport=None):
    job = None
    message = "manual"
    site = row.website
    name = row.employer.strip()
    if row.extract:
        try:
            job, name, official = await extract(row, transport)
            site = site or (
                official
                if isinstance(official, str) and official.startswith("https://")
                else ""
            )
            message = "JobPosting checked"
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ) as err:
            message = str(err)[:260]
    title = job.title if job else row.title.strip()
    if not normalized(name) or not title:
        raise ValueError("Provide employer and title. " + message)
    for link in (site, row.careers):
        if link:
            origin(link)
    key = digest([normalized(name), title.casefold(), row.location])
    manual = normalize(
        {},
        key=key,
        url=row.url or "https://manual.invalid/" + key,
        title=title,
        original=row.description,
        location=row.location,
    )
    if not row.url:
        manual.canonical = "manual:" + key
        manual.url = manual.apply = ""
    data = job or manual
    urls = {manual.canonical, data.canonical}
    v = (
        db.query(Vacancy)
        .filter((Vacancy.canonical.in_(urls)) | (Vacancy.apply.in_(urls)))
        .first()
    )
    if v and normalized(db.get(Employer, v.employer_id).name) != normalized(name):
        raise ValueError("URL already belongs to a different employer")
    employers = db.query(Employer).all()
    e = next((x for x in employers if normalized(x.name) == normalized(name)), None)
    if not e and site and any(domain(site) == domain(x.website) for x in employers):
        raise ValueError("Existing employer domain. Review name before importing.")
    candidates = detect(row.careers or row.url)
    if not e:
        e = Employer(
            name=name,
            website=site,
            careers=row.careers,
            source_url=row.url,
            discovery="vacancy-first",
            industries="Pending review",
            business="unclassified",
            decision="pending",
            enabled=False,
        )
        db.add(e)
        db.flush()
    if not v:
        same = [
            x
            for x in db.query(Vacancy).filter_by(employer_id=e.id)
            if normalized(x.title) == normalized(title)
            and (not row.location or row.location == x.location)
        ]
        if len(same) == 1 and (not row.url or not same[0].url):
            v = same[0]
        elif same and not row.url:
            raise ValueError("Ambiguous job. Supply a URL")
    duplicate = bool(v)
    if v and not v.url and row.url and not job and v.source.startswith("manual:"):
        v.url = manual.url
        v.apply = manual.apply
        v.canonical = manual.canonical
        v.external_id = v.canonical
        v.source = "manual:" + domain(row.url)
    if not v:
        v = Vacancy(
            **data.model_dump(),
            source="manual:" + (domain(row.url) or "local"),
            employer_id=e.id,
            discovered=now(),
            status="open" if job else "unverified",
            verified=now() if job else None,
        )
        v.external_id = data.canonical
        db.add(v)
        db.flush()
    elif job and v.source.startswith("manual:") and not v.verified:
        from models import Analysis, Revision

        db.add(
            Revision(
                vacancy_id=v.id,
                original=v.original,
                raw=v.raw,
                content_hash=v.content_hash,
            )
        )
        db.query(Analysis).filter_by(vacancy_id=v.id).update({"stale": True})
        for k, value in data.model_dump().items():
            setattr(v, k, value)
        v.external_id = data.canonical
        v.verified = now()
        v.status = "open"
    db.add(
        Observation(
            vacancy_id=v.id,
            url=row.url,
            description=row.description,
            verified=bool(job),
            details={
                "employer": name,
                "title": title,
                "website": site,
                "careers": row.careers,
                "candidates": candidates,
                "reported": row.reported,
                "message": message,
            },
        )
    )
    if (
        duplicate
        and v.source.startswith("manual:")
        and not v.verified
        and row.description
        and not v.original
    ):
        from models import Analysis

        v.original = manual.original
        v.description = manual.description
        v.content_hash = normalize(
            {},
            key=key,
            title=v.title,
            url=v.url or "https://manual.invalid/",
            original=v.original,
            location=v.location,
        ).content_hash
        db.query(Analysis).filter_by(vacancy_id=v.id).update({"stale": True})
    if row.status or row.applied:
        if not row.status:
            row.status = "Applied"
        track(db, v, row)
    return {
        "id": v.id,
        "duplicate": duplicate,
        "check": message,
        "candidates": candidates,
    }
