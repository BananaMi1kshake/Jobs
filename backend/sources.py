"""Public feeds. The caller supplies the common normalizer through Feed.job."""

import os
import re
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode, urljoin
from xml.etree import ElementTree as ET

from public_web import PublicWeb, origin


def array(data):
    if not isinstance(data, list):
        raise TypeError("Expected an array")
    return data


def parts(*values):
    return " · ".join(dict.fromkeys(str(x) for x in values if x))


def xml(text):
    if re.search(r"<!DOCTYPE|<!ENTITY", text, re.IGNORECASE):
        raise ValueError("Unsafe XML")
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("Malformed XML") from exc


def site(board):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", board) or ".." in board:
        raise ValueError("Invalid identifier")
    return board


def web(feed, limit=24):
    return PublicWeb(feed.client, limit, feed)


async def teamtailor(feed, board):
    feed.complete = False  # no guarantee RSS includes older jobs
    host = site(board)
    if "." not in host:
        host += ".teamtailor.com"
    url = f"https://{host}/jobs.rss"
    client = web(feed)
    jobs = []
    while url:
        response = await client.fetch(url)
        records, nxt = rss_page(feed, response.text)
        jobs.extend(records)
        url = (
            urljoin(str(response.url), nxt.attrib["href"]) if nxt is not None else None
        )
        if url and origin(url) != origin(str(response.url)):
            raise ValueError("Unexpected feed host")
    return jobs


async def widget(feed, url, field):
    client = web(feed)
    records = []
    while url:
        response = await client.fetch(url)
        data = response.json()
        records.extend(array(data[field]))
        nxt = data.get("next") or (data.get("links") or {}).get("next")
        if nxt:
            nxt = urljoin(url, nxt)
            if origin(nxt) != origin(url):
                raise ValueError("Unexpected widget host")
        url = nxt
    if data.get("total", len(records)) != len(records):
        raise ValueError("Incomplete board")
    return records


async def workable(feed, board):
    feed.complete = False
    records = await widget(
        feed,
        f"https://apply.workable.com/api/v1/widget/accounts/{site(board)}?details=true",
        "jobs",
    )
    feed.raw_count = len(records)
    return workable_records(feed, records)


def workable_records(feed, records):
    jobs = []
    grouped = {}
    for row in records:
        grouped.setdefault(row["shortcode"], []).append(row)
    for variants in grouped.values():
        j = variants[0]
        if len(variants) > 1:
            if any(
                any(
                    v.get(k) != j.get(k)
                    for k in ("title", "description", "url", "application_url")
                )
                for v in variants
            ):
                raise ValueError("Conflicting Workable records")
            locations = [loc for v in variants for loc in (v.get("locations") or [v])]
            j = {**j, "locations": locations, "variants": variants}
        locs = sorted(
            parts(x.get("city"), x.get("region") or x.get("state"), x.get("country"))
            for x in j.get("locations") or []
        )
        jobs.append(
            feed.job(
                j,
                key=j["shortcode"],
                title=j["title"],
                url=j["url"],
                apply=j.get("application_url"),
                original=j.get("description"),
                department=j.get("department"),
                employment=j.get("employment_type"),
                published=j.get("published_on"),
                location=parts(
                    *(locs or [j.get("city"), j.get("state"), j.get("country")]),
                    "Remote" if j.get("telecommuting") else None,
                ),
            )
        )
    return jobs


async def recruitee(feed, board):
    if "." in board:
        raise ValueError("Use the Recruitee tenant slug")
    records = await widget(
        feed, f"https://{site(board)}.recruitee.com/api/offers/", "offers"
    )
    return recruitee_records(feed, records)


def recruitee_records(feed, records):
    jobs = []
    for j in records:
        salary = j.get("salary") or {}
        jobs.append(
            feed.job(
                j,
                key=j.get("id") or j["slug"],
                title=j["title"],
                url=j["careers_url"],
                apply=j.get("careers_apply_url"),
                original="\n".join(
                    filter(None, [j.get("description"), j.get("requirements")])
                ),
                department=j.get("department"),
                employment=j.get("employment_type_code"),
                location=parts(
                    j.get("location"),
                    *(x.get("name") for x in j.get("locations") or []),
                    "Hybrid"
                    if j.get("hybrid")
                    else "Remote"
                    if j.get("remote")
                    else None,
                ),
                salary=salary,
                currency=salary.get("currency"),
                published=(j.get("published_at") or "").replace(" UTC", "+00:00"),
            )
        )
    return jobs


async def hh_search(feed, *, employer=None, text=None, areas=(), remote=False):
    feed.complete = False
    token = os.getenv("HH_TOKEN")
    agent = os.getenv("HH_USER_AGENT")
    if not token or not agent:
        raise ValueError("HeadHunter requires HH_TOKEN and HH_USER_AGENT")
    if employer and not employer.isdigit():
        raise ValueError("Expected numeric HH employer")
    headers = {
        "Authorization": "Bearer " + token,
        "HH-User-Agent": agent,
        "User-Agent": agent,
    }
    client = web(feed, 2050)
    params = {"per_page": 100, "area": list(areas)}
    if employer:
        params["employer_id"] = employer
    if text:
        params["text"] = text
    if remote:
        params["work_format"] = "REMOTE"
    base = "https://api.hh.ru/vacancies"
    jobs = {}
    for page in range(20):
        data = (
            await client.fetch(
                base + "?" + urlencode(dict(params, page=page), doseq=True),
                headers=headers,
            )
        ).json()
        if data["page"] != page:
            raise ValueError("Inconsistent HH pagination")
        for row in array(data["items"]):
            key = str(row["id"])
            if not key.isdigit() or key in jobs:
                continue
            j = (await client.fetch(base + "/" + key, headers=headers)).json()
            if str(j["id"]) != key or (
                employer and str(j["employer"]["id"]) != employer
            ):
                raise ValueError("Unrelated HH result")
            if j.get("archived"):
                continue
            salary = j.get("salary") or j.get("salary_range")
            jobs[key] = feed.job(
                j,
                key=key,
                title=j["name"],
                url=j["alternate_url"],
                apply=j.get("apply_alternate_url"),
                original=j["description"],
                location=parts(
                    (j.get("area") or {}).get("name"),
                    (j.get("schedule") or {}).get("name"),
                    *(x.get("name") for x in j.get("work_format") or []),
                ),
                employment=(j.get("employment") or j.get("employment_form") or {}).get(
                    "name"
                ),
                department=(j.get("department") or {}).get("name"),
                published=j.get("published_at"),
                salary=salary,
                currency=(salary or {}).get("currency"),
            )
        if page + 1 >= data["pages"]:
            break
    return list(jobs.values())


async def hh(feed, board):
    return await hh_search(feed, employer=board)


def rss_page(feed, text):
    jobs = []
    root = xml(text)
    channel = root.find("channel")
    if channel is None or not channel.findtext("title") or not channel.findtext("link"):
        raise ValueError("Invalid RSS")
    for item in channel.findall("item"):
        link = item.findtext("link")
        date = item.findtext("pubDate")
        places = [
            parts(*(loc.findtext("{*}" + k) for k in ["name", "city", "country"]))
            for loc in item.findall(".//{*}location")
        ]
        jobs.append(
            feed.job(
                {"rss": ET.tostring(item, encoding="unicode")},
                key=item.findtext("guid") or link,
                title=item.findtext("title"),
                url=link,
                original=item.findtext("description"),
                location=parts(*places, item.findtext("remoteStatus")),
                department=item.findtext("{*}department"),
                published=parsedate_to_datetime(date).isoformat() if date else None,
            )
        )
    nxt = channel.find("{*}link[@rel='next']")
    return jobs, nxt
