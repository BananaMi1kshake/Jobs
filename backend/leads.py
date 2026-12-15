"""Adapters for approved directories, portfolios, event lists and local imports."""

import csv
import json
import re
import unicodedata
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from sqlalchemy import select

from models import Employer, Session, now


def domain(url):
    return (urlsplit(url or "").hostname or "").lower().removeprefix("www.")


def normalized(name):
    s = unicodedata.normalize("NFKC", name).casefold()
    return re.sub(
        r"[^\w]", "", re.sub(r"(?:\s+|,)(?:inc|ltd|gmbh|llc|ug|limited)\.?$", "", s)
    )


def merge(db, rows):
    known = list(db.scalars(select(Employer)))
    names = {normalized(e.name): e for e in known}
    hosts = {domain(e.website): e for e in known if e.website}
    rejected = []
    for row in rows:
        name = row["name"].strip()
        key = normalized(name)
        site = row.get("website", "")
        host = domain(site)
        url = row["source_url"]
        if not key or not domain(url) or (site and not host):
            raise ValueError("Require name and evidence URL")
        parent = row.get("parent")
        if key in names or (host and host in hosts and not parent):
            rejected.append(
                {"name": name, "reason": "Name or domain collision; review separately"}
            )
            continue
        e = Employer(
            name=name,
            website=site,
            careers=row.get("careers"),
            parent=parent,
            industries=row["industries"],
            discovery=row["discovery"],
            source_url=url,
            created=now(),
            business="unclassified",
            enabled=False,
            verification="lead",
        )
        db.add(e)
        names[key] = e
        if host:
            hosts[host] = e
    return rejected


def directory(html, selector, title, website, source_url, segment, kind):
    for card in BeautifulSoup(html, "html.parser").select(selector):
        n = card.select_one(title)
        a = card.select_one(website)
        if n and a and a.get("href", "").startswith(("http://", "https://")):
            yield {
                "name": n.get_text(" ", strip=True),
                "website": a["href"],
                "source_url": source_url,
                "industries": segment,
                "discovery": kind,
            }


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


if __name__ == "__main__":
    import sys

    with Session.begin() as db:
        rejected = merge(db, read(sys.argv[1]))
        print(json.dumps(rejected, ensure_ascii=False, indent=2))
