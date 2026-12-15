"""Run twice against a fixed, verified cohort, preserving the local database."""

import asyncio
import json
from pathlib import Path

from sqlalchemy import select

from collect import collect
from models import Employer, Result, Run, Session, Vacancy, digest
from policy import eligible
from prepare import prepare
from reports import export
from verify import verify


def snapshot(db, ids):
    return {
        (v.employer_id, v.source, v.external_id): (
            v.id,
            v.discovered,
            v.seen,
            v.content_hash,
            digest(v.raw),
            v.status,
        )
        for v in db.scalars(select(Vacancy).where(Vacancy.employer_id.in_(ids)))
    }


def compare(before, after, failed):
    checks = {"matched": 0, "seen_advanced": 0, "unchanged_raw": 0, "errors": []}
    for key, (vid, date, seen, h, raw, status) in before.items():
        if key not in after:
            if not any(v[0] == vid for v in after.values()):
                checks["errors"].append(f"Missing row {vid}")
            continue
        current, first, last, new_hash, new_raw, state = after[key]
        if current != vid or first != date:
            checks["errors"].append(f"Identity changed {vid}")
        if key[0] in failed:
            if state != status:
                checks["errors"].append(f"Status changed on failure {vid}")
            continue
        if state != "open":
            continue
        checks["matched"] += 1
        if last > seen:
            checks["seen_advanced"] += 1
        else:
            checks["errors"].append(f"Last seen did not advance {vid}")
        if raw == new_raw:
            checks["unchanged_raw"] += 1
            if h != new_hash:
                checks["errors"].append(f"Unstable hash {vid}")
    return checks


async def main():
    folder = Path("reports")
    folder.mkdir(exist_ok=True)
    with Session.begin() as db:
        prepare(db)
    report = await verify(scope="all")
    (folder / "verification.json").write_text(json.dumps(report, default=str, indent=2))
    return await repeat(folder)


async def repeat(folder):
    with Session() as db:
        ids = set()
        for e in db.scalars(select(Employer).filter_by(verification="connected")):
            if eligible(e) and e.enabled:
                ids.add(e.id)
    checks = {"runs": [], "eligible": len(ids)}
    previous = {}
    if ids:
        for i in range(2):
            failures = await collect(target_ids=ids)
            checks.setdefault("failed_checks", []).append(failures)
            with Session() as db:
                run = db.scalar(select(Run).order_by(Run.id.desc()))
                checks["runs"].append(run.id)
                current = snapshot(db, ids)
                if i:
                    failed = set(
                        db.scalars(
                            select(Result.employer_id).filter_by(
                                run_id=run.id, status="failed"
                            )
                        )
                    )
                    checks.update(compare(previous, current, failed))
                previous = current
    else:
        checks["skipped"] = "No verified enabled sources eligible for collection"
    (folder / "repeat.json").write_text(json.dumps(checks, indent=2))
    with Session() as db:
        print(export(db, folder))
    print(checks)
    return int(bool(checks.get("errors"))) or (
        0 if ids and not any(checks["failed_checks"]) else 2
    )


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
