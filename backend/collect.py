import argparse
import asyncio
import os
import time
from datetime import timedelta

import httpx
from sqlalchemy import select, update

import registry
from connectors import ADAPTERS, Feed
from discovery import record
from health import Breaker, diagnosis
from models import Analysis, Employer, Result, Revision, Run, Session, Vacancy, now
from policy import eligible
from writers import writer


def reconcile(db, e, source, jobs, run, stamp, grace, complete=True):
    existing = list(db.scalars(select(Vacancy).filter_by(employer_id=e.id)))
    ids = {(v.source, v.external_id): v for v in existing}
    urls = {v.canonical: v for v in existing}
    seen = set()
    for j in jobs:
        key = (source, j.external_id)
        v = ids.get(key) or urls.get(j.canonical)
        # Across ATS migrations require a unique, identical application link and content.
        if v is None and j.description and j.location:
            candidates = [
                old
                for old in existing
                if old.source != source
                and old.apply == j.apply
                and old.content_hash == j.content_hash
            ]
            if len(candidates) == 1:
                v = candidates[0]
        if (
            v
            and v.status == "closed"
            and v.external_id != j.external_id
            and v.content_hash != j.content_hash
        ):
            raise ValueError(
                "Reused URL for a different closed posting. Review repost before merging."
            )
        if v and urls.get(j.canonical, v) != v:
            raise ValueError("conflicting vacancy identities")
        if v in seen:
            if v.content_hash != j.content_hash:
                raise ValueError("ambiguous duplicate")
            run.duplicates += 1
            run.prevented += 1
            continue
        if not v:
            v = Vacancy(employer_id=e.id, discovered=stamp)
            db.add(v)
            run.new += 1
        else:
            if v.original != j.original or v.content_hash != j.content_hash:
                db.add(
                    Revision(
                        vacancy_id=v.id,
                        original=v.original,
                        raw=v.raw,
                        content_hash=v.content_hash,
                    )
                )
            if v.content_hash != j.content_hash:
                db.execute(
                    update(Analysis)
                    .where(Analysis.vacancy_id == v.id)
                    .values(stale=True)
                )
            if v.raw != j.raw or v.content_hash != j.content_hash or v.status != "open":
                run.updated += 1
            else:
                run.duplicates += 1
                run.unchanged += 1
            urls.pop(v.canonical, None)
        for k, value in j.model_dump().items():
            setattr(v, k, value)
        v.source = source
        v.status = "open"
        v.seen = v.verified = stamp
        v.missing_since = None
        ids[key] = urls[j.canonical] = v
        seen.add(v)
    run.unique_count += len(seen)
    if not complete:
        return
    for v in existing:
        if (
            v.source != source
            or v in seen
            or v.status not in ("open", "potentially closed")
        ):
            continue
        v.verified = stamp
        if v.missing_since is None:
            v.missing_since = stamp
            v.status = "potentially closed"
            run.potential += 1
        elif stamp - v.missing_since >= grace:
            v.status = "closed"
            run.closed += 1


def selected(e, mode, source, employer, stamp):
    if not eligible(e) or not e.enabled or e.verification == "unavailable":
        return False
    if source and source != e.source or employer and employer != e.name:
        return False
    if mode == "new":
        return bool(e.verified_at and not e.success)
    if mode == "failed":
        return bool(e.failures or e.error)
    if mode == "due":
        hours = float(
            os.getenv(
                e.source.upper() + "_REFRESH_HOURS", os.getenv("REFRESH_HOURS", "24")
            )
        )
        return not e.attempted_at or stamp - e.attempted_at >= timedelta(hours=hours)
    return True


async def collect(
    session=Session, transport=None, clock=now, target_ids=None, **filters
):
    with writer(session):
        return await collect_locked(session, transport, clock, target_ids, **filters)


async def collect_locked(
    session,
    transport=None,
    clock=now,
    target_ids=None,
    mode="full",
    source=None,
    employer=None,
    progress=None,
):
    limit = asyncio.Semaphore(max(1, int(os.getenv("CONCURRENCY", "4"))))
    breaker = Breaker()
    locks = {kind: asyncio.Lock() for kind in ADAPTERS}
    grace = timedelta(hours=max(0, float(os.getenv("GRACE_HOURS", "72"))))
    with session.begin() as db:
        targets = [
            (e.id, e.source, e.identifier)
            for e in db.scalars(select(Employer).filter_by(enabled=True))
            if (target_ids is None or e.id in target_ids)
            and selected(e, mode, source, employer, clock())
        ]
        if progress:
            progress.plan(len(targets))
            if not targets:
                return 0
        run = Run(started=clock(), attempted=len(targets))
        db.add(run)
        db.flush()
        rid = run.id
    async with httpx.AsyncClient(
        timeout=float(os.getenv("TIMEOUT", "20")), transport=transport
    ) as client:

        async def check(eid, kind, board):
            async with limit:
                feed = Feed(client, locks[kind], breaker)
                if breaker.opened:
                    with session.begin() as db:
                        db.get(Run, rid).attempted -= 1
                        db.add(
                            Result(
                                employer_id=eid,
                                run_id=rid,
                                source=f"{kind}:{board}",
                                complete=False,
                                status="skipped",
                                error="Probable shared gateway failure",
                                milliseconds=0,
                            )
                        )
                    return "skipped", 0, None
                feed.kind = kind
                source = f"{kind}:{board}"
                start = time.monotonic()
                with session.begin() as db:
                    result = Result(employer_id=eid, run_id=rid, source=source)
                    attempt = clock()
                    try:
                        jobs = await ADAPTERS[kind](feed, board)
                        stamp = clock()
                        run = db.get(Run, rid)
                        e = db.get(Employer, eid)
                        with db.begin_nested():
                            reconcile(
                                db, e, source, jobs, run, stamp, grace, feed.complete
                            )
                        result.status = "success"
                        result.retrieved = getattr(feed, "raw_count", len(jobs))
                        run.prevented += result.retrieved - len(jobs)
                        run.successful += 1
                        run.retrieved += result.retrieved
                        result.complete = feed.complete
                        e.failures = 0
                        e.success = stamp
                        record(e, "active" if jobs else "empty", stamp, count=len(jobs))
                    except (
                        httpx.HTTPError,
                        ValueError,
                        KeyError,
                        TypeError,
                        AttributeError,
                        OverflowError,
                        IndexError,
                    ) as exc:
                        run = db.get(Run, rid)
                        e = db.get(Employer, eid)
                        code = diagnosis(exc, feed)
                        if code == "skipped":
                            run.attempted -= 1
                            result.status = "skipped"
                            result.complete = False
                            result.error = str(exc)
                            result.milliseconds = 0
                            db.add(result)
                            return "skipped", 0, None
                        e.failures = (e.failures or 0) + 1
                        result.complete = False
                        result.status = "failed"
                        result.error = e.error = f"{code} {type(exc).__name__}: {exc}"[
                            :500
                        ]
                        run.errors = [*run.errors, f"{e.name}: {e.error}"]
                        run.failed += 1
                        record(e, code, clock(), result.error)
                    e.attempted_at = attempt
                    run.requests += feed.requests
                    run.responses_ok += feed.responses_ok
                    result.http = feed.status
                    result.milliseconds = round((time.monotonic() - start) * 1000)
                    db.add(result)
                    return result.status, result.retrieved or 0, run.new

        async def observe(args):
            status, count, new = await check(*args)
            if progress:
                progress.record(status, count, new)

        await asyncio.gather(*(observe(args) for args in targets))
    with session.begin() as db:
        r = db.get(Run, rid)
        r.finished = clock()
        r.duration_ms = round((r.finished - r.started).total_seconds() * 1000)
        r.status = (
            "success" if not r.failed else "partial" if r.successful else "failed"
        )
        print({c.name: getattr(r, c.name) for c in Run.__table__.columns})
        return r.failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["collect", "import", "export"])
    parser.add_argument("path", nargs="?")
    parser.add_argument(
        "--mode", choices=["full", "failed", "new", "due"], default="full"
    )
    parser.add_argument("--source", choices=ADAPTERS)
    parser.add_argument("--employer")
    args = parser.parse_args()
    if args.command == "collect":
        raise SystemExit(
            int(
                bool(
                    asyncio.run(
                        collect(
                            mode=args.mode, source=args.source, employer=args.employer
                        )
                    )
                )
            )
        )
    if not args.path:
        parser.error("CSV path required")
    with Session.begin() as db:
        (registry.load if args.command == "import" else registry.export)(db, args.path)
