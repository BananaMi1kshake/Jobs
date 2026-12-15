"""Run-scoped breaker. Require the same upstream signature across independent systems."""

from urllib.parse import urlsplit

import httpx


class Paused(ValueError):
    pass


class Breaker:
    def __init__(self):
        self.failed = set()

    @property
    def opened(self):
        return len(self.failed) >= 2

    def observe(self, response):
        host = response.url.host
        system = next(
            (
                s
                for s in (
                    "lever.co",
                    "greenhouse.io",
                    "workable.com",
                    "ashbyhq.com",
                    "teamtailor.com",
                    "recruitee.com",
                )
                if host == s or host.endswith("." + s)
            ),
            ".".join(host.split(".")[-2:]),
        )
        if (
            response.status_code in (502, 503, 504)
            and "upstream connect error" in response.text[:300].lower()
        ):
            self.failed.add(system)
        elif response.is_success and not self.opened:
            self.failed.discard(system)


def diagnosis(exc, feed):
    from discovery import failure

    if isinstance(exc, Paused):
        return "skipped" if not feed.requests else "interrupted"
    if isinstance(exc, httpx.ConnectError) and any(
        x in str(exc).lower()
        for x in (
            "name resolution",
            "nodename",
            "name or service",
            "getaddrinfo",
            "dns",
        )
    ):
        return "dns"
    if feed.status == 401:
        return "authentication_required"
    if (
        feed.status in (502, 503, 504)
        and isinstance(exc, httpx.HTTPStatusError)
        and "upstream connect error" in exc.response.text[:300].lower()
    ):
        return "upstream_error"
    result = failure(exc, feed.status)
    if result == "http_error":
        return (
            "api_http_error"
            if urlsplit(feed.endpoint or "").hostname
            in (
                "api.lever.co",
                "api.eu.lever.co",
                "boards-api.greenhouse.io",
                "api.ashbyhq.com",
            )
            else "source_http_error"
        )
    return result
