from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from desktop import health
from models import Employer, Result, Run, Session, Vacancy
from overview import category, overview
from release import VERSION
from reports import summary
from workspace import enrich, invalid, router

app = FastAPI(title="GameCareer", version=VERSION)
app.get("/api/health")(health)
app.include_router(router)
app.add_exception_handler(ValueError, invalid)


@app.middleware("http")
async def local_edits(request: Request, call_next):
    if (
        request.method in ("POST", "PUT")
        and request.headers.get("content-type", "").split(";")[0] != "application/json"
    ):
        return JSONResponse({"detail": "Expected JSON"}, status_code=415)
    return await call_next(request)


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
        return {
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
