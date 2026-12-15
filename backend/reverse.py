"""Vacancy-first discovery. Third-party listings supply leads, never automatic approvals."""

import argparse
import asyncio
import re
import time
from urllib.parse import urlencode

import httpx

from fit import fit
from leads import domain, normalized
from models import Employer, Session, SourceCheck, now
from public_web import PublicWeb, origin
from recover import inspect
from verify import verify


def suggestions(payload):
    for j in payload["jobs"]:
        if not j.get("expiryDate") or float(j["expiryDate"]) <= time.time():
            continue
        if not re.search(
            r"\b(?:games?|gaming|gamedev|esports)\b",
            j["title"] + " " + j["description"],
            re.IGNORECASE,
        ):
            continue
        if fit(j["title"], j["description"])["level"] not in (
            "direct",
            "transferable",
            "transition",
        ):
            continue
        yield j["companyName"], j["applicationLink"], j["title"], j["expiryDate"]


def lead(db, name, url, website="", careers="", **context):
    origin(url)
    for x in (website, careers):
        if x:
            origin(x)
    if not normalized(name):
        raise ValueError("Missing employer")
    employers = db.query(Employer).all()
    e = next((x for x in employers if normalized(x.name) == normalized(name)), None)
    if not e:
        if website and any(domain(website) == domain(x.website) for x in employers):
            raise ValueError("Domain collision")
        e = Employer(
            name=name,
            source_url=url,
            website=website,
            careers=careers,
            discovery="vacancy-first",
            industries="Pending review",
            decision="pending",
            business="unclassified",
            enabled=False,
        )
        db.add(e)
        db.flush()
    db.add(
        SourceCheck(
            employer_id=e.id,
            details=dict(
                **context,
                stage="vacancy lead",
                url=url,
                website=website,
                careers=careers,
                checked=str(now()),
            ),
        )
    )
    return e


async def review(name, site, careers):
    origin(site)
    if careers:
        origin(careers)
    with Session() as db:
        e = db.query(Employer).filter_by(name=name).one()
        if (
            e.enabled
            or e.verified_at
            or e.decision == "reject"
            or e.business == "gambling"
        ):
            raise ValueError("Only pending leads")
    async with httpx.AsyncClient(timeout=15) as client:
        evidence = await inspect(
            client, {"name": name, "website": site, "careers": careers}
        )
    with Session.begin() as db:
        e = db.query(Employer).filter_by(name=name).one()
        db.add(SourceCheck(employer_id=e.id, details=evidence))
        if not evidence.get("jobs") or e.enabled:
            return evidence
        e.website = site
        e.careers = evidence["jobs"]
        options = evidence["candidates"]
        if not options and evidence["schema"]:
            options = [("generic", e.careers)]
        if len(options) != 1:
            return evidence
        system, board = options[0]
        if (
            db.query(Employer)
            .filter(
                Employer.id != e.id,
                Employer.source == system,
                Employer.identifier == board,
            )
            .first()
        ):
            return evidence
        e.source, e.identifier = system, board
    return await verify(name=name, activate=False)


async def search(query):
    url = "https://himalayas.app/jobs/api/search?" + urlencode({"q": query})
    async with httpx.AsyncClient(timeout=15) as client:
        data = (await PublicWeb(client).fetch(url)).json()
    print("Himalayas https://himalayas.app • employer leads only")
    with Session.begin() as db:
        for name, link, title, expiry in suggestions(data):
            e = lead(
                db,
                name,
                link,
                title=title,
                source="Himalayas",
                search=url,
                expiry=expiry,
            )
            print(e.id, e.name, e.verification, title, link)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--search")
    group.add_argument("--review", nargs=2, metavar=("EMPLOYER", "TRUSTED_SITE"))
    p.add_argument("--careers", default="")
    a = p.parse_args()
    if a.search:
        asyncio.run(search(a.search))
    else:
        print(asyncio.run(review(*a.review, a.careers)))
