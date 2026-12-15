import os
import sys

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from desktop import health
from models import Employer, Result, Run, Session, Vacancy
from operations import APP_PATH, TOKEN, Command, Operations, local_request, reveal
from overview import category, overview
from release import VERSION
from reports import summary
from workspace import enrich, invalid, router
from writers import Busy, writer

app = FastAPI(title="GameCareer", version=VERSION)
app.get("/api/health")(health)
app.include_router(router)
app.add_exception_handler(ValueError, invalid)


operations = Operations()


@app.get("/api/operations", dependencies=[Depends(local_request)])
def operation_status():
    return JSONResponse(
        {
            "operation": operations.snapshot(),
            "token": TOKEN,
            "launcher": str(APP_PATH)
            if sys.platform == "darwin" and os.getenv("GAMECAREER_INSTANCE")
            else None,
        },
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/operations", dependencies=[Depends(local_request)], status_code=202)
def start_operation(command: Command):
    if command.action == "reveal":
        return reveal()
    try:
        return operations.begin(command.action, Session)
    except Busy as exc:
        return JSONResponse({"detail": str(exc)}, status_code=409)


@app.middleware("http")
async def local_edits(request: Request, call_next):
    if (
        request.method in ("POST", "PUT")
        and request.headers.get("content-type", "").split(";")[0] != "application/json"
    ):
        return JSONResponse({"detail": "Expected JSON"}, status_code=415)
    if (
        request.method in ("POST", "PUT", "PATCH", "DELETE")
        and request.url.path != "/api/operations"
    ):
        try:
            with writer(Session):
                return await call_next(request)
        except Busy as exc:
            return JSONResponse({"detail": str(exc)}, status_code=409)
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    return response


def records(db, query):
    return db.execute(query).mappings().all()


@app.get("/api/dashboard")
def dashboard():
    with Session() as db:
        employers = records(
            db,
            select(
                Employer.id,
                Employer.name,
                Employer.source,
                Employer.identifier,
                Employer.verification,
                Employer.enabled,
                Employer.success,
                Employer.error,
                Employer.industries,
                Employer.outcome,
                Employer.failures,
                Employer.attempted_at,
                Employer.decision,
                Employer.last_count,
                Employer.business,
                Employer.verified_at,
            ).order_by(Employer.name),
        )
        vacancies = records(
            db,
            select(
                Vacancy.id,
                Employer.name,
                Vacancy.title,
                Employer.industries,
                Vacancy.location,
                Vacancy.description,
                Vacancy.correction,
                Vacancy.source,
                Vacancy.discovered,
                Vacancy.status,
                Vacancy.apply,
            )
            .join(Employer)
            .order_by(Vacancy.discovered.desc()),
        )
        runs = records(db, select(Run.__table__).order_by(Run.id.desc()))
        sources = records(
            db,
            select(Result.__table__, Employer.name)
            .join(Employer)
            .order_by(Result.id.desc()),
        )
        from collections import Counter

        enriched = list(enrich(db, vacancies))
        counts = overview(db)["counts"]
        counts["geography"] = Counter(
            v["area"] for v in enriched if v["status"] == "open"
        )
        from fit import LEVELS

        last = next(
            (r for r in runs if r.finished and r.successful and r.status == "success"),
            None,
        )
        latest = next((r for r in runs if r.finished and r.attempted), None)
        opened = [v for v in enriched if v["status"] == "open"]
        return {
            "first_run": not any(
                not (v["source"] or "").startswith("manual:") for v in enriched
            ),
            "daily": {
                "open": len(opened),
                "relevant": sum(v["level"] in LEVELS[:3] for v in opened),
                "worldwide": counts["geography"]["worldwide"],
                "kazakhstan": counts["geography"]["kazakhstan"],
                "new": latest.new if latest else 0,
                "monitored": sum(bool(e.enabled) for e in employers),
                "last": last.finished if last else None,
            },
            "employers": employers,
            "coverage": summary(employers),
            "vacancies": [
                {
                    **v,
                    "function": category(v["title"]),
                }
                for v in enriched
            ],
            "overview": counts,
            "runs": runs,
            "sources": sources,
        }
