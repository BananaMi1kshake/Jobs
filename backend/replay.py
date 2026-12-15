"""Replay only stored source observations into an isolated temporary database.
No network requests, current production writes or claims of live success.
"""

import json
import tempfile
from datetime import timedelta
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from collect import reconcile
from connectors import Job
from models import Base, Employer, Run, Session, Vacancy, now
from workflow import compare, snapshot


def replay():
    groups = {}
    with Session() as db:
        for v in db.scalars(select(Vacancy).filter_by(status="open")):
            groups.setdefault((v.employer_id, v.source), []).append(
                Job(**{k: getattr(v, k) for k in Job.model_fields})
            )
    ids = {key[0] for key in groups}
    with tempfile.TemporaryDirectory() as directory:
        engine = create_engine(f"sqlite:///{directory}/offline.db")
        Base.metadata.create_all(engine)
        factory = sessionmaker(engine)
        with factory.begin() as db:
            for eid in ids:
                db.add(Employer(id=eid, name=f"Offline {eid}"))
        states = []
        passes = []
        for n in range(2):
            with factory.begin() as db:
                run = Run()
                db.add(run)
                db.flush()
                for (eid, source), jobs in groups.items():
                    reconcile(
                        db,
                        db.get(Employer, eid),
                        source,
                        jobs,
                        run,
                        now(),
                        timedelta(days=3),
                        False,
                    )
                db.flush()
                passes.append(
                    {
                        k: getattr(run, k)
                        for k in (
                            "new",
                            "updated",
                            "unchanged",
                            "prevented",
                            "unique_count",
                        )
                    }
                )
                states.append(snapshot(db, ids))
        engine.dispose()
        checks = compare(*states, set())
        return {
            "mode": "offline reconciliation of stored observations",
            "passes": passes,
            **checks,
        }


if __name__ == "__main__":
    result = replay()
    Path("reports").mkdir(exist_ok=True)
    Path("reports/replay.json").write_text(json.dumps(result, indent=2))
    print(result)
    if result["errors"] or result["passes"][1]["new"]:
        raise SystemExit(1)
