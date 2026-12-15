"""Verify a source without writing vacancies or inferring closures."""

import argparse
import asyncio
import json
import os
import re
from pathlib import Path

import httpx
from sqlalchemy import select

from connectors import ADAPTERS, Feed
from discovery import discover, record
from health import Breaker, diagnosis
from models import Employer, Session, SourceCheck, now
from policy import eligible
from writers import writer


async def check(e, feed, activate=False):
    outcome = reason = count = valid = diagnostic = None
    stage = "discovery"
    try:
        if e.verification == "unavailable" and not getattr(
            feed, "retry_invalid", False
        ):
            return {
                "employer": e.name,
                "source": e.source,
                "identifier": e.identifier,
                "outcome": "known_unavailable",
                "reason": e.error,
                "checked": e.checked,
                "enabled": e.enabled,
                "format_valid": None,
                "stage": "skipped",
                "endpoint": None,
                "http": None,
                "count": None,
            }
        if e.business == "gambling" or e.decision == "reject":
            return {
                "employer": e.name,
                "outcome": "excluded",
                "format_valid": None,
                "enabled": False,
                "stage": "skipped",
            }
        await discover(e, feed)
        if not e.source:
            outcome = "no_board" if e.careers else "no_careers"
        elif e.source not in ADAPTERS:
            outcome = "unsupported"
        elif (
            e.source != "generic"
            and not re.fullmatch(r"[\w.-]+", e.identifier or "")
            or e.identifier
            in (
                ".",
                "..",
            )
        ):
            outcome = "invalid_identifier"
        else:
            stage = "board"
            feed.status = feed.endpoint = None
            feed.kind = e.source
            jobs = await ADAPTERS[e.source](feed, e.identifier)
            count = len(jobs)
            valid = True
            outcome = "active" if jobs else "empty"
            if activate and eligible(e):
                e.enabled = True
    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        IndexError,
        OverflowError,
    ) as exc:
        diagnostic = diagnosis(exc, feed)
        outcome = (
            "access_denied" if diagnostic == "authentication_required" else diagnostic
        )
        if outcome == "skipped":
            stage = "skipped"
        if stage == "discovery" and outcome == "board_not_found":
            outcome = "careers_not_found"
        if stage == "discovery" and isinstance(exc, ValueError):
            outcome = "review"
        if outcome == "malformed":
            valid = False
        reason = f"{type(exc).__name__}: {exc}"[:500]
    if valid is not True:
        reason = reason or outcome
    if feed.endpoint or outcome in ("unsupported", "invalid_identifier"):
        record(e, outcome, now(), reason, count)
    return {
        "employer": e.name,
        "source": e.source,
        "identifier": e.identifier,
        "endpoint": feed.endpoint,
        "stage": stage,
        "http": feed.status,
        "format_valid": valid,
        "leads": getattr(feed, "leads", []),
        "complete": feed.complete if valid else False,
        "count": count,
        "outcome": outcome,
        "diagnostic": diagnostic,
        "reason": reason,
        "checked": e.checked,
        "enabled": e.enabled,
    }


async def verify(
    scope="enabled", name=None, activate=False, session=Session, transport=None
):
    with writer(session):
        return await verify_locked(scope, name, activate, session, transport)


async def verify_locked(
    scope="enabled",
    name=None,
    activate=False,
    session=Session,
    transport=None,
    progress=None,
    targets=None,
):
    query = select(Employer).order_by(Employer.id)
    if name:
        query = query.filter_by(name=name)
    elif scope == "enabled":
        query = query.filter_by(enabled=True)
    elif scope == "leads":
        query = query.filter_by(verification="lead")
    with session() as db:
        ids = (
            targets
            if targets is not None
            else [
                e.id
                for e in db.scalars(query)
                if not progress or (e.source != "hh" and eligible(e))
            ]
        )
    if progress:
        progress.plan(len(ids))
    if name and not ids:
        raise ValueError("Unknown employer")
    breaker = Breaker()
    lock = asyncio.Lock()
    limit = asyncio.Semaphore(
        1 if targets is not None else max(1, int(os.getenv("CONCURRENCY", "4")))
    )
    async with httpx.AsyncClient(
        timeout=float(os.getenv("TIMEOUT", "20")), transport=transport
    ) as client:

        async def one(eid):
            async with limit:
                with session.begin() as db:
                    result = await check(
                        db.get(Employer, eid), Feed(client, lock, breaker), activate
                    )
                    db.add(
                        SourceCheck(
                            employer_id=eid,
                            details=json.loads(json.dumps(result, default=str)),
                        )
                    )
                if progress:
                    status = (
                        "skipped"
                        if result["stage"] == "skipped"
                        else "success"
                        if result["format_valid"]
                        else "failed"
                    )
                    progress.record(
                        status,
                        result.get("count") or 0,
                        activated=activate
                        and result["enabled"]
                        and status == "success",
                    )
                return result

        return await asyncio.gather(*(one(i) for i in ids))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--scope", choices=["enabled", "leads", "all"], default="enabled"
    )
    group.add_argument("--employer")
    parser.add_argument("--output", default="verification.json")
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    report = asyncio.run(verify(args.scope, args.employer, args.activate))
    Path(args.output).write_text(json.dumps(report, indent=2, default=str))
    print(
        f"{sum(r['format_valid'] is True for r in report)}/{len(report)} returned valid feeds. See {args.output}"
    )
