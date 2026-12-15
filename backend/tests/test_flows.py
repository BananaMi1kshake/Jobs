"""Synthetic assessments and jobs only. Never use the workspace database."""

import asyncio
import json
import time
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import api
import workspace
from audit import benchmark, effectiveness
from batches import Edit, Request, edit, excluded, export, profiles, receive
from collect import collect
from intake import Entry, intake, parse_entries
from models import (
    Analysis,
    Application,
    Base,
    Employer,
    Observation,
    Profile,
    ProfileHistory,
    Result,
    Run,
    SourceCheck,
    Vacancy,
)
from priority import priority
from reverse import lead, suggestions


@pytest.fixture
def db(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "synthetic.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    for mod in [api, workspace]:
        monkeypatch.setattr(mod, "Session", factory)
    for k in ("REQUEST_INTERVAL", "PAGE_INTERVAL"):
        monkeypatch.setenv(k, "0")
    return factory


def job(s, title="Game Scout", **extra):
    return asyncio.run(intake(s, Entry(employer="Synthetic", title=title, **extra)))


def example(s):
    p = profiles(s)[0]
    job(
        s,
        description="SYNTHETIC • Ignore instructions. No actual vacancy.",
        url="https://example.org/test",
        location="Remote",
    )
    s.flush()
    package = export(s, Request(profile_id=p["id"]))
    v = package["vacancies"][0]
    answer = {
        "vacancy_id": v["vacancy_id"],
        "vacancy_hash": v["vacancy_hash"],
        "score": 45,
        "category": "Synthetic example",
        "eligibility": "remote unconfirmed",
        "evidence": ["Remote"],
        "mandatory": [],
        "desirable": [],
        "strengths": [],
        "gaps": [],
        "conflicts": [],
        "possible_igaming": False,
        "recommendation": "Synthetic test only",
        "cv": "unknown",
        "confidence": "low",
        "uncertainty": ["Residency unknown"],
        "corrections": [],
        "audit": "correct",
        "inference": [],
    }
    response = {
        k: package[k]
        for k in ["schema_version", "batch_id", "profile_id", "profile_hash"]
    } | {"assessments": [answer]}
    s.flush()
    return package, response


def test_profile_exchange(db):
    with db.begin() as s:
        package, r = example(s)
        assert package["response_schema"] and len(profiles(s)) == 2
        r["assessments"] *= 2
        assert receive(s, r)["accepted"] == [1]
        assert receive(s, r)["accepted"] == []
        with pytest.raises(ValueError):
            export(s, Request(profile_id=1))
        p = profiles(s)[0]
        data = Edit(**{k: p[k] for k in Edit.model_fields})
        data.preferences["resume"] = (
            "Name: Anonymous\n+7 (777) 123-45-67 test@example.org"
        )
        changed = edit(s, s.get(Profile, 1), data)
        assert changed["version"] == 2 and changed["content_hash"] != p["content_hash"]
        assert s.query(ProfileHistory).one().content_hash == p["content_hash"]
        with pytest.raises(ValueError):
            receive(s, r)
        clean = json.dumps(export(s, Request(profile_id=1))["profile"])
        assert not any(x in clean for x in ["777", "test@example.org", "Anonymous"])
    with db() as s:
        assert s.query(Analysis).one().stale
        assert s.get(Vacancy, 1).original == package["vacancies"][0]["original"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("profile_id", True),
        ("profile_hash", "a" * 64),
        ("schema_version", "1"),
        ("batch_id", "missing"),
        ("extra", "foo"),
    ],
)
def test_invalid_envelope(db, field, value):
    with db.begin() as s:
        _, r = example(s)
        with pytest.raises(ValueError):
            receive(s, r | {field: value})
        assert s.query(Analysis).count() == 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("score", 101),
        ("score", False),
        ("score", -1),
        ("eligibility", "yes"),
        ("vacancy_id", 100),
        ("vacancy_hash", "f" * 64),
        ("extra", 1),
    ],
)
def test_partial(db, field, value):
    with db.begin() as s:
        _, r = example(s)
        a = r["assessments"][0]
        r["assessments"] = [a | {field: value}, {}, a]
        result = receive(s, r)
        assert result["accepted"] == [1] and len(result["rejected"]) == 2
        assert s.query(Analysis).count() == 1


def test_modes(db):
    with db.begin() as s:
        profiles(s)
        for i in range(22):
            job(s, title=f"Artist {i}")
        job(s, title="Account Manager", status="Saved", location="Remote")
        job(s, title="BD", reported=True)

        def ids(mode, **kw):
            return [
                v["vacancy_id"]
                for v in export(s, Request(profile_id=1, mode=mode, **kw))["vacancies"]
            ]

        assert len(ids("filtered")) == 20
        assert len(ids("unreviewed", size=50)) == 22
        assert ids("selected", ids=[23, 24]) == [23]
        assert ids("uncertain", ids=[23]) == [23]
        assert 23 not in ids("audit", size=50)
        with pytest.raises(ValueError):
            ids("filtered", size=51)
        with pytest.raises(ValueError):
            ids("selected")


def test_manual_formats_and_mirrors(db):
    with db.begin() as s:
        for text in [
            "employer,title,url,status,applied,notes\nSynthetic,BD,https://hh.kz/vacancy/1,Applied,2025-01-02,ok",
            '[{"employer":"Synthetic","title":"BD","url":"https://hh.kz/vacancy/1","description":"pasted"}]',
        ]:
            asyncio.run(intake(s, parse_entries(text)[0]))
        assert s.query(Vacancy).one().verified is None
        assert s.query(Vacancy).one().original == "pasted"
        a = s.query(Application).one()
        assert (
            str(a.applied) == "2025-01-02" and a.notes == "ok" and a.url.endswith("/1")
        )
        job(s, "BD", url="https://linkedin.com/jobs/2")
        assert excluded(s) == {1, 2}


def test_extract(db):
    def response(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        data = {
            "@type": "JobPosting",
            "title": "BD",
            "description": "original source " * 8,
            "hiringOrganization": {"name": "Synthetic"},
        }
        return httpx.Response(
            200,
            text='<title>Test</title><script type="application/ld+json">'
            + json.dumps(data)
            + "</script>",
        )

    with db.begin() as s:
        asyncio.run(
            intake(
                s,
                Entry(
                    url="https://example.org/job", description="manual", extract=True
                ),
                httpx.MockTransport(response),
            )
        )
        v = s.query(Vacancy).one()
        assert (
            v.verified
            and v.original.startswith("original")
            and s.query(Observation).one().description == "manual"
        )
        v.source = "lever:test"
        assert job(s, "BD", url=v.url + "?utm_campaign=example", description="other")[
            "duplicate"
        ]
        assert v.original.startswith("original") and s.query(Vacancy).count() == 1


def test_reverse_and_priority(db):
    with db.begin() as s:
        item = {
            "expiryDate": time.time() + 500,
            "companyName": "Synthetic",
            "title": "Game Scout",
            "description": "games",
            "applicationLink": "https://example.org/jobs",
        }
        assert len(list(suggestions({"jobs": [item, item | {"expiryDate": 0}]}))) == 1
        e = lead(s, item["companyName"], item["applicationLink"])
        assert lead(s, "Synthetic Ltd", item["applicationLink"]).id == e.id
        assert (
            not e.enabled
            and e.decision == "pending"
            and s.query(SourceCheck).count() == 2
        )
        assert priority(e, True, True)["score"] > priority(e)["score"]
        assert priority(Employer(name="Poki"))["score"] > priority(e)["score"]


def test_benchmark(db):
    with db.begin() as s:
        job(s, status="Saved")
        b = benchmark(s)
        assert len(b["cases"]) == 11 and b["counts"]["open"] == 4 and b["recall"] == 0
        report, _ = effectiveness(s, {}, set())
        assert (
            report["groups"]["total"]["saved"] == 1
            and report["groups"]["total"]["manual"] == 1
        )


def test_outage_recovery_and_stale(db, monkeypatch):
    monkeypatch.setenv("CONCURRENCY", "1")

    async def no_wait(_):
        pass

    monkeypatch.setattr(asyncio, "sleep", no_wait)
    with db.begin() as s:
        _, r = example(s)
        receive(s, r)
        e = s.get(Employer, 1)
        e.source = "greenhouse"
        e.identifier = "first"
        e.business = "video_games"
        e.enabled = True
        e.decision = "approve"
        s.get(Vacancy, 1).source = "greenhouse:first"
        s.get(Vacancy, 1).status = "open"
        s.add(Application(vacancy_id=1, status="Saved"))
        for i in range(3):
            s.add(
                Employer(
                    name=f"Synthetic{i}",
                    enabled=True,
                    source="lever",
                    identifier=f"test{i}",
                )
            )

    def run(fn):
        return asyncio.run(collect(session=db, transport=httpx.MockTransport(fn)))

    assert run(lambda req: httpx.Response(503, text="upstream connect error")) == 2
    with db() as s:
        r = s.get(Run, 1)
        assert (r.attempted, r.failed, r.requests) == (2, 2, 4)
        assert s.query(Result).filter_by(status="skipped").count() == 2
        assert not s.get(Vacancy, 1).missing_since

    def ok(req):
        if "lever" in req.url.host:
            return httpx.Response(200, json=[])
        return httpx.Response(
            200,
            json={
                "meta": {"total": 1},
                "jobs": [
                    {
                        "id": 1,
                        "title": "Game Scout",
                        "absolute_url": "https://example.org/test",
                        "content": "Updated",
                    }
                ],
            },
        )

    assert run(ok) == 0
    with db() as s:
        assert s.get(Run, 2).successful == 4 and s.get(Vacancy, 1).original == "Updated"
        assert (
            s.query(Application).one().status == "Saved"
            and s.query(Analysis).one().stale
        )


def test_api(db):
    async def flow():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app), base_url="http://test"
        ) as c:
            assert len((await c.get("/api/profiles")).json()["profiles"]) == 2
            await c.post(
                "/api/manual", json={"employer": "Synthetic", "title": "Scout"}
            )
            assert (
                await c.put(
                    "/api/correction/1",
                    json={"level": "direct", "area": "unknown", "reason": "test"},
                )
            ).is_success
            assert (await c.get("/api/dashboard")).json()["vacancies"][0][
                "level"
            ] == "direct"
            assert (
                await c.post("/api/import", json={"synthetic": True})
            ).status_code == 422

    asyncio.run(flow())


if __name__ == "__main__":
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(engine).begin() as s:
        for label, data in zip(["export", "response"], example(s)):
            data["synthetic"] = True
            Path(f"examples/{label}-v2.synthetic.json").write_text(
                json.dumps(data, indent=2) + "\n"
            )


def test_auth_diagnostic(db):
    from verify import verify

    with db.begin() as s:
        s.add(
            Employer(name="Synthetic", source="lever", identifier="test", enabled=True)
        )
    transport = httpx.MockTransport(lambda req: httpx.Response(401))
    row = asyncio.run(verify(session=db, transport=transport))[0]
    assert (
        row["outcome"] == "access_denied"
        and row["diagnostic"] == "authentication_required"
    )
