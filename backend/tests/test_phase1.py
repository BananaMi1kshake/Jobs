"""All responses and roles here are synthetic and isolated in temporary SQLite."""

import asyncio
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import api
import registry
from collect import collect
from connectors import normalize
from exchange import Export, Response, validate_pair
from geo import classify
from models import (
    Analysis,
    Base,
    Employer,
    Profile,
    Result,
    Run,
    Vacancy,
    invalidate_schema,
)


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("REQUEST_INTERVAL", "0")
    engine = create_engine("sqlite:///" + str(tmp_path / "test.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    monkeypatch.setattr(api, "Session", factory)
    with factory.begin() as s:
        s.add(
            Employer(
                name="Synthetic", source="greenhouse", identifier="test", enabled=True
            )
        )
    return factory


url = "https://example.org/job/1"
job = {
    "id": 1,
    "title": "Test",
    "absolute_url": url,
    "content": "&lt;p&gt;Remote&lt;/p&gt;",
    "updated_at": "2025-01-01",
}


def gh(*jobs):
    return {"jobs": list(jobs), "meta": {"total": len(jobs)}}


def run(db, data, day=1, status=200):
    transport = httpx.MockTransport(lambda req: httpx.Response(status, json=data))
    return asyncio.run(collect(db, transport, lambda: datetime(2026, 1, day)))


@pytest.mark.parametrize(
    "kind,data",
    [
        ("greenhouse", gh(job)),
        (
            "ashby",
            {
                "jobs": [
                    {
                        "title": "Test",
                        "jobUrl": url,
                        "descriptionPlain": "Remote",
                        "isRemote": True,
                    }
                ]
            },
        ),
        (
            "lever",
            [
                {
                    "id": "1",
                    "text": "Test",
                    "hostedUrl": url,
                    "descriptionPlain": "Remote",
                }
            ],
        ),
    ],
)
def test_adapter(db, kind, data):
    with db.begin() as s:
        s.get(Employer, 1).source = kind
    assert run(db, data) == 0
    with db() as s:
        v = s.get(Vacancy, 1)
        assert (
            v.description == "Remote" and v.published is None and v.external_id == "1"
        )
        assert v.geography == "remote unconfirmed"
        assert s.get(Result, 1).http == 200
        assert s.get(Employer, 1).verification == "connected"

    async def dashboard():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app), base_url="http://test"
        ) as client:
            return (await client.get("/api/dashboard")).json()

    payload = asyncio.run(dashboard())
    assert payload["vacancies"][0]["apply"] == url and payload["runs"][0]["new"] == 1


def test_identity_and_updates(db):
    run(db, gh(job, dict(job, id=2, absolute_url=url + "?utm_source=test")))
    run(db, gh(job), 2)
    run(db, gh(dict(job, content="new"), dict(job, id=3, absolute_url=url + "3")), 3)
    with db() as s:
        assert s.query(Vacancy).count() == 2
        v = s.get(Vacancy, 1)
        assert v.description == "new" and v.discovered.day == 1 and v.seen.day == 3
        assert s.get(Run, 1).duplicates == s.get(Run, 2).duplicates == 1
        assert s.get(Run, 3).updated == s.get(Run, 3).new == 1


@pytest.mark.parametrize(
    "bad,status",
    [({}, 403), ({"jobs": [], "meta": {"total": 4}}, 200), (gh({"title": "bad"}), 200)],
)
def test_failures_and_closure(db, bad, status):
    run(db, gh(job))
    assert run(db, bad, 2, status) == 1
    with db() as s:
        assert s.get(Vacancy, 1).status == "open"
        assert s.get(Result, 2).error and s.get(Run, 2).failed == 1
    run(db, gh(), 3)
    run(db, gh(), 4)
    run(db, bad, 8, status)
    with db() as s:
        assert s.get(Vacancy, 1).status == "potentially closed"
    run(db, gh(), 9)
    with db() as s:
        assert s.get(Vacancy, 1).status == "closed"
    run(db, gh(job), 10)
    with db() as s:
        assert s.get(Vacancy, 1).status == "open"


@pytest.mark.parametrize(
    "loc,text,expected",
    [
        ("Remote worldwide", "", "worldwide"),
        ("Remote", "Must reside in Kazakhstan", "kazakhstan"),
        ("Remote", "European Union residents only", "restricted"),
        ("Remote", "Must live in the US", "restricted"),
        ("Remote", "UTC+2 required", "conditional"),
        ("Remote", "", "remote unconfirmed"),
        ("United States", "Work from anywhere", "restricted"),
        ("", "Join us for remote work", "remote unconfirmed"),
        ("", "We have players worldwide", "unknown"),
        ("Remote worldwide", "Must be based in Europe", "restricted"),
    ],
)
def test_geo(loc, text, expected):
    result, proof = classify(loc, text)
    assert result == expected and all(x in (loc, text) for x in proof)
    if result != "unknown":
        assert proof


def test_registry(db, tmp_path):
    path = tmp_path / "out.csv"
    with db.begin() as s:
        registry.load(s, "registry.csv")
        registry.export(s, path)
    with db.begin() as s:
        registry.load(s, path)
        assert s.query(Employer).count() == 285
        assert s.scalar(select(Employer).filter_by(name="Riot Games")).enabled


def test_hash():
    def h(text, location=""):
        return normalize(
            {}, key=1, title="Test", url=url, original=text, location=location
        ).content_hash

    assert h("A") == h("<p>A</p>") != h("B")
    assert h("A") != h("A", "Remote")


def test_versions(db):
    run(db, gh(job))
    with db.begin() as s:
        p = Profile(name="Test", skills=["a"])
        s.add(p)
        s.flush()
        assert p.version == 1
        s.add(Analysis(vacancy_id=1, profile_id=p.id, schema_version="1"))
    run(db, gh(job))
    with db.begin() as s:
        assert not s.get(Analysis, 1).stale
        s.get(Profile, 1).skills = ["b"]
    with db.begin() as s:
        assert s.get(Profile, 1).version == 2 and s.get(Analysis, 1).stale
        s.get(Analysis, 1).stale = False
    run(db, gh(dict(job, location={"name": "US"})))
    with db.begin() as s:
        assert s.get(Analysis, 1).stale
        s.get(Analysis, 1).stale = False
        invalidate_schema(s, "2")
        assert s.get(Analysis, 1).stale


@pytest.mark.parametrize(
    "change",
    ["score", "duplicate", "id", "hash", "version", "profile", "batch", "missing"],
)
def test_exchange(change):
    batch = Export.model_validate_json(
        Path("examples/export-v1.synthetic.json").read_text()
    )
    response = Response.model_validate_json(
        Path("examples/response-v1.synthetic.json").read_text()
    )
    validate_pair(batch, response)
    data = response.model_dump()
    a = data["assessments"][0]
    if change == "score":
        a["score"] = 101
    if change == "duplicate":
        data["assessments"].append(a)
    if change == "id":
        a["vacancy_id"] = 9
    if change == "hash":
        a["vacancy_hash"] = "b" * 64
    if change == "version":
        data["schema_version"] = "2"
    if change == "profile":
        data["profile_hash"] = "b" * 64
    if change == "batch":
        data["batch_id"] = "00000000-0000-4000-8000-000000000002"
    if change == "missing":
        del a["cv"]
    with pytest.raises(ValueError):
        validate_pair(batch, Response.model_validate(data))


def test_secondary_identity(db):
    run(db, gh(dict(job, location={"name": "Remote"})))
    with db.begin() as s:
        e = s.get(Employer, 1)
        e.source = "lever"
    posting = {
        "id": "abc",
        "text": "Test",
        "hostedUrl": url + "-new",
        "applyUrl": url,
        "descriptionPlain": "Remote",
        "categories": {"location": "Remote"},
    }
    run(db, [posting], 2)
    with db() as s:
        assert s.query(Vacancy).count() == 1 and s.get(Vacancy, 1).discovered.day == 1


def test_partial_page_failure(db):
    with db.begin() as s:
        s.get(Employer, 1).source = "lever"

    def page(req):
        if req.url.params["skip"] == "0":
            return httpx.Response(
                200,
                json=[
                    {"id": str(i), "text": "Test", "hostedUrl": url + str(i)}
                    for i in range(100)
                ],
            )
        assert req.url.params["skip"] == "100"
        return httpx.Response(403)

    assert asyncio.run(collect(db, httpx.MockTransport(page))) == 1
    with db() as s:
        assert s.query(Vacancy).count() == 0 and s.get(Result, 1).http == 403


def test_retries(db, monkeypatch):
    calls = []

    async def pause(delay):
        pass

    monkeypatch.setattr(asyncio, "sleep", pause)

    def respond(req):
        calls.append(req)
        return httpx.Response(503)

    assert asyncio.run(collect(db, httpx.MockTransport(respond))) == 1
    assert len(calls) == 3


def test_rollback_on_collision(db):
    run(db, gh(job))
    run(db, gh(dict(job, content="changed"), dict(job, id=3)), 2)
    with db() as s:
        assert s.get(Vacancy, 1).description == "Remote"
        assert s.get(Run, 2).updated == 0 and s.get(Run, 2).failed == 1
