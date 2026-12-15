"""Bounded HTTPS access for trusted public careers pages and feeds."""

import asyncio
import ipaddress
import os
import time
from urllib.parse import urldefrag, urlsplit
from urllib.robotparser import RobotFileParser

AGENT = "GameCareer/2.0 (personal vacancy research)"


def origin(url):
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.port not in (None, 443)
        or "." not in u.hostname
        or u.hostname.endswith((".local", ".internal", ".localhost"))
    ):
        raise ValueError("Expected public HTTPS URL")
    try:
        ip = ipaddress.ip_address(u.hostname)
    except ValueError:
        pass
    else:
        if not ip.is_global:
            raise ValueError("Non-public address")
    return "https://" + u.hostname


class PublicWeb:
    def __init__(self, client, limit=15, feed=None):
        self.client = client
        self.left = limit
        self.rules = {}
        self.feed = feed
        self.last = {}

    async def request(self, url, headers=None):
        if self.left <= 0:
            raise ValueError("Request budget reached")
        self.left -= 1
        if self.feed:
            return await self.feed.request(
                url, headers=headers or {"User-Agent": AGENT}
            )
        return await self.client.get(url, headers=headers or {"User-Agent": AGENT})

    async def fetch(self, url, *, site=None, headers=None):
        for _ in range(5):
            base = origin(url)
            if site and base != site:
                raise ValueError("Redirect outside source")
            if base not in self.rules:
                robots = base + "/robots.txt"
                for _ in range(4):
                    origin(robots)
                    r = await self.request(robots)
                    if not r.is_redirect:
                        break
                    robots = str(r.next_request.url)
                if r.status_code not in (404, 410):
                    r.raise_for_status()
                p = RobotFileParser()
                p.parse(
                    r.text.lstrip("\ufeff").splitlines() if r.status_code == 200 else []
                )
                self.rules[base] = p
            p = self.rules[base]
            if not p.can_fetch("GameCareer", url):
                raise ValueError("Disallowed by robots.txt")
            delay = p.crawl_delay("GameCareer") or float(
                os.getenv("PAGE_INTERVAL", "0.5")
            )
            await asyncio.sleep(
                max(0, self.last.get(base, time.monotonic()) + delay - time.monotonic())
            )
            self.last[base] = time.monotonic()
            r = await self.request(urldefrag(url)[0], headers)
            if r.is_redirect:
                if headers:
                    raise ValueError("Authenticated redirect refused")
                url = str(r.next_request.url)
                continue
            r.raise_for_status()
            if len(r.content) > 10000000:
                raise ValueError("Page exceeds 10 MB")
            if any(
                tag in r.headers.get("X-Robots-Tag", "").lower()
                for tag in ("noindex", "nofollow", "none")
            ):
                raise ValueError("Source opts out of indexing")
            return r
        raise ValueError("Too many redirects")
