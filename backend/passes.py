"""Two live collection passes. Stop on a probable shared outage."""

import asyncio
import json
from pathlib import Path

from collect import collect
from models import Result, Run, Session, Vacancy


def snapshot():
    with Session() as db:
        return {
            v.id: (v.discovered, v.canonical)
            for v in db.query(Vacancy.id, Vacancy.discovered, Vacancy.canonical)
        }


async def passes():
    Path("reports").mkdir(exist_ok=True)
    previous = snapshot()
    records = []
    for _ in range(2):
        await collect()
        current = snapshot()
        with Session() as db:
            r = db.query(Run).order_by(Run.id.desc()).first()
            checks = [
                {
                    k: getattr(c, k)
                    for k in (
                        "employer_id",
                        "source",
                        "status",
                        "error",
                        "http",
                        "retrieved",
                        "complete",
                        "milliseconds",
                    )
                }
                for c in db.query(Result).filter_by(run_id=r.id)
            ]
            paused = any(
                c["status"] == "skipped" or (c["error"] or "").startswith("interrupted")
                for c in checks
            )
            records.append(
                {
                    "run": {k.name: getattr(r, k.name) for k in Run.__table__.columns},
                    "checks": checks,
                    "skipped": sum(c["status"] == "skipped" for c in checks),
                    "shared_gateway": paused
                    or len(
                        {
                            c["source"].split(":")[0]
                            for c in checks
                            if (c["error"] or "").startswith("upstream_error")
                        }
                    )
                    >= 2,
                    "lost_ids": len(previous.keys() - current.keys()),
                    "changed_discovery": sum(
                        previous[k][0] != current[k][0]
                        for k in previous.keys() & current.keys()
                    ),
                    "total": len(current),
                    "distinct_urls": len({x[1] for x in current.values()}),
                }
            )
            Path("reports/network.json").write_text(
                json.dumps(records, default=str, indent=2)
            )
            if records[-1]["shared_gateway"]:
                break
        previous = current


if __name__ == "__main__":
    asyncio.run(passes())
