"""Discover candidates only from explicit URLs on trusted employer pages."""

import re
from urllib.parse import parse_qs, urlsplit

import httpx
from bs4 import BeautifulSoup

from connectors import ADAPTERS

HOSTS = {
    "jobs.lever.co": "lever",
    "jobs.eu.lever.co": "lever_eu",
    "jobs.ashbyhq.com": "ashby",
    "boards.eu.greenhouse.io": "greenhouse",
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "job-boards.eu.greenhouse.io": "greenhouse",
    "jobs.smartrecruiters.com": "smartrecruiters",
    "apply.workable.com": "workable",
    "jobs.workable.com": "workable",
    "jobs.jobvite.com": "jobvite",
}
API = {
    "api.greenhouse.io": ("greenhouse", "/v1/boards/"),
    "boards-api.greenhouse.io": ("greenhouse", "/v1/boards/"),
    "api.lever.co": ("lever", "/v0/postings/"),
    "api.eu.lever.co": ("lever_eu", "/v0/postings/"),
    "api.ashbyhq.com": ("ashby", "/posting-api/job-board/"),
}


def candidate(url):
    try:
        u = urlsplit(url)
    except ValueError:
        return None
    host = u.hostname or ""
    path = u.path.strip("/").split("/")
    kind = HOSTS.get(host)
    board = path[0]
    if host in API:
        kind, prefix = API[host]
        if not u.path.startswith(prefix):
            return None
        board = u.path[len(prefix) :].split("/")[0]
    elif kind == "greenhouse" and board == "embed":
        board = parse_qs(u.query).get("for", [""])[0]
    elif (
        host.endswith(".workable.com")
        and host.split(".")[0] not in ("www", "api", "support", "help", "jobs", "apply")
        and board == "jobs"
    ):
        kind, board = "workable", host.split(".")[0]
    elif host == "app.teamtailor.com":
        return None
    elif host.endswith((".teamtailor.com", ".recruitee.com", ".myworkdayjobs.com")):
        kind = host.split(".")[-2]
        board = host.split(".")[0]
    if kind in ("teamtailor", "recruitee") and board in (
        "www",
        "api",
        "app",
        "support",
        "cdn",
        "assets",
    ):
        return None
    if kind == "workable" and board == "j":
        return None
    if (
        kind
        and re.fullmatch(r"[\w.-]+", board)
        and board not in (".", "..", "embed", "jobs", "job", "postings")
    ):
        return kind, board
    return None


def detect(url, html=""):
    soup = BeautifulSoup(html, "html.parser")
    urls = [
        url,
        *[
            tag.get(k, "")
            for tag in soup.find_all(True)
            for k in ("href", "src", "data-src", "data-url", "content", "data-api")
        ],
    ]
    for tag in soup.find_all("script"):
        urls.extend(
            re.findall(
                r"""(?:https?:)?//[^\s"'<>()]+""",
                (tag.string or "")
                .replace(r"\/", "/")
                .replace(r"\u002F", "/")
                .replace(r"\u002f", "/"),
            )
        )
    return sorted({pair for link in urls if (pair := candidate(link))})


def failure(exc, status):
    if isinstance(exc, httpx.ProxyError) or status == 407:
        return "proxy_blocked"
    if isinstance(exc, httpx.TimeoutException):
        return "timeout"
    if isinstance(exc, httpx.TransportError):
        return "network_error"
    if (
        status == 503
        and isinstance(exc, httpx.HTTPStatusError)
        and "upstream connect error" in exc.response.text[:200]
    ):
        return "upstream_error"
    if "robots" in str(exc).lower() and isinstance(exc, ValueError):
        return "robots_denied"
    if status in (401, 403):
        return "access_denied"
    if status == 429:
        return "rate_limited"
    if status in (404, 410):
        return "board_not_found"
    if status and 300 <= status < 400:
        return "redirect"
    if status == 400:
        return "invalid_request"
    if isinstance(exc, httpx.HTTPStatusError):
        return "http_error"
    return "malformed"


def record(e, outcome, stamp, error=None, count=None):
    e.checked = stamp
    e.error = error
    e.outcome = outcome
    e.last_count = count
    if outcome in ("active", "empty"):
        e.verification = "connected"
        e.verified_at = stamp
    elif outcome in ("board_not_found", "invalid_identifier"):
        e.verification = "unavailable"
    elif outcome == "unsupported":
        e.verification = "unsupported"
    else:
        e.verification = "lead"


async def discover(e, feed):
    if e.source == "teamtailor" and not e.identifier and e.careers:
        e.identifier = urlsplit(e.careers).hostname
    if e.source and (e.identifier or e.source not in ADAPTERS):
        return
    if not e.careers:
        return
    found = detect(e.careers)
    if not found:
        u = urlsplit(e.careers)
        if u.scheme != "https" or not u.hostname or u.username:
            raise ValueError("Expected trusted HTTPS careers URL")
        from discovery_helpers import html_page
        from public_web import PublicWeb

        response = await PublicWeb(feed.client, 10, feed).fetch(e.careers)
        html_page(response)
        found = detect(str(response.url), response.text)
        if not found and re.search(r'["\']JobPosting["\']', response.text):
            found = [("generic", str(response.url))]
    supported = [x for x in found if x[0] in ADAPTERS]
    options = supported or found
    if len(options) > 1:
        raise ValueError(f"Ambiguous boards: {options}")
    if options:
        e.source, e.identifier = options[0]
