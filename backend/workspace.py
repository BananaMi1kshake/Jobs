from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from batches import Edit, current, edit, excluded, export, profile, profiles, receive
from batches import Request as Selection
from fit import AREAS, LEVELS, assess
from intake import STATUSES, Entry, intake, parse_entries, track
from models import Analysis, Application, Observation, Profile, Session, Vacancy
from writers import Busy, writer

router = APIRouter(prefix="/api")


def required(db, model, key):
    x = db.get(model, key)
    if not x:
        raise HTTPException(404, "Record not found")
    return x


def invalid(request: Request, exc: ValueError):
    return JSONResponse(
        status_code=422, content={"detail": str(exc).splitlines()[0][:250]}
    )


@router.get("/profiles")
def list_profiles():
    try:
        with writer(Session), Session.begin() as db:
            rows = profiles(db)
    except Busy:
        with Session() as db:
            rows = [profile(p) for p in db.query(Profile).order_by(Profile.id)]
    return {
        "profiles": rows,
        "statuses": STATUSES,
        "levels": LEVELS,
        "areas": AREAS,
    }


@router.put("/profiles/{pid}")
def save(pid: int, data: Edit):
    with Session.begin() as db:
        return edit(db, required(db, Profile, pid), data)


@router.post("/export")
def download(data: Selection):
    with Session.begin() as db:
        return export(db, data)


@router.post("/import")
def upload(data: dict):
    with Session.begin() as db:
        return receive(db, data)


@router.post("/manual")
async def manual(data: dict):
    rows = (
        parse_entries(data["text"])
        if isinstance(data.get("text"), str)
        else [Entry.model_validate(data)]
    )
    if len(rows) > 1 and any(row.extract for row in rows):
        raise ValueError("Check one public link at a time")
    with Session.begin() as db:
        return [await intake(db, row) for row in rows]


@router.put("/application/{vid}")
def application(vid: int, data: Entry):
    with Session.begin() as db:
        a = track(db, required(db, Vacancy, vid), data)
        return {"status": a.status}


@router.put("/correction/{vid}")
def correction(vid: int, data: dict[str, str]):
    if data and (
        data.get("level") not in LEVELS
        or data.get("area") not in AREAS
        or not data.get("reason", "").strip()
        or set(data) != {"level", "area", "reason"}
    ):
        raise ValueError("Provide level, geography and reason")
    with Session.begin() as db:
        required(db, Vacancy, vid).correction = data
    return data


@router.get("/vacancy/{vid}")
def detail(vid: int):
    with Session() as db:
        v = required(db, Vacancy, vid)
        return dict(
            original=v.original,
            description=v.description,
            url=v.url,
            verified=v.verified,
            manual=[
                {
                    "description": o.description,
                    "url": o.url,
                    "verified": o.verified,
                    "stamp": o.stamp,
                    "details": o.details,
                }
                for o in db.query(Observation).filter_by(vacancy_id=vid)
            ],
            **assess(v),
        )


def enrich(db, rows):
    apps = {
        a.vacancy_id: {
            "status": a.status,
            "applied": a.applied,
            "notes": a.notes,
            "url": a.url,
        }
        for a in db.query(Application).order_by(Application.id)
    }
    people = {p.id: p for p in db.query(Profile)}
    answers = {}
    for a in db.query(Analysis).filter_by(kind="manual").order_by(Analysis.id):
        answers.setdefault(a.vacancy_id, {})[a.profile_id] = dict(
            **a.assessment,
            date=a.created,
            stale=not current(a, people[a.profile_id], db.get(Vacancy, a.vacancy_id)),
        )
    blocked = excluded(db)
    for row in rows:
        v = dict(row)
        vid = v["id"]
        result = assess(row)
        v.pop("description")
        yield {
            **v,
            **result,
            "application": apps.get(vid, {}),
            "blocked": vid in blocked,
            "answers": answers.get(vid, {}),
        }
