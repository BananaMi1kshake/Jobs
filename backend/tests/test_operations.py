"""Exercise dashboard requests against isolated databases and deterministic boards."""

import asyncio
from functools import partial
from threading import Event

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import api
import workspace
from models import Base, Employer, Vacancy
from operations import Operations
from writers import writer

URL = "http://127.0.0.1:8123"


@pytest.fixture
def session(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "career.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    for module in (api, workspace):
        monkeypatch.setattr(module, "Session", factory)
    monkeypatch.setattr(api, "operations", Operations())
    with factory.begin() as db:
        db.add(
            Employer(
                name="Synthetic",
                source="greenhouse",
                identifier="one",
                enabled=True,
                business="video_games",
            )
        )
    yield factory
    engine.dispose()


def client(handler):
    op = api.operations
    op.begin = partial(op.begin, transport=httpx.MockTransport(handler))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=api.app), base_url=URL)


async def start(c, action):
    info = (await c.get("/api/operations")).json()
    c.headers.update({"origin": URL, "x-gamecareer-token": info["token"]})
    response = await c.post("/api/operations", json={"action": action})
    assert response.status_code == 202 and response.json()["status"] == "running"


async def finish(c):
    for _ in range(500):
        job = (await c.get("/api/operations")).json()["operation"]
        if job["status"] != "running":
            return job
        await asyncio.sleep(0.01)
    pytest.fail("Job did not finish")


def board():
    return httpx.Response(
        200,
        json={
            "meta": {"total": 1},
            "jobs": [
                {
                    "id": 123,
                    "absolute_url": "https://example.org/post",
                    "title": "Game Scout",
                    "location": {"name": "Almaty"},
                    "content": "Synthetic test",
                }
            ],
        },
    )


def test_first_collection_progress_and_dashboard_refresh(session):
    gate = Event()
    entered = Event()

    def slow(request):
        entered.set()
        assert gate.wait(5)
        return board()

    async def run():
        async with client(slow) as c:
            assert (await c.get("/api/dashboard")).json()["first_run"]
            await start(c, "full")
            try:
                assert await asyncio.to_thread(entered.wait, 3)
                job = (await c.get("/api/operations")).json()["operation"]
                assert job["total"] == 1 and job["status"] == "running"
                assert (await c.get("/api/dashboard")).status_code == 200
                assert (
                    await c.post("/api/operations", json={"action": "verify"})
                ).status_code == 409
                assert (await c.put("/api/profile", json={})).status_code == 409
            finally:
                gate.set()
            job = await finish(c)
            assert job["status"] == "complete" and job["seconds"] >= 0
            assert (
                job["retrieved"]
                == job["new"]
                == job["attempted"]
                == job["successful"]
                == 1
            )
            dash = (await c.get("/api/dashboard")).json()
            assert not dash["first_run"] and dash["daily"]["last"]
            assert (
                dash["daily"]["open"]
                == dash["daily"]["new"]
                == len(dash["vacancies"])
                == 1
            )
            await start(c, "due")
            assert (await finish(c))["total"] == 0

    asyncio.run(run())


def test_failure_keeps_jobs_and_retry_recovers(session):
    responses = iter(
        [board(), httpx.Response(503, headers={"Retry-After": "1"}), board()]
    )

    async def run():
        async with client(lambda r: next(responses)) as c:
            await start(c, "full")
            assert (await finish(c))["new"] == 1
            await start(c, "full")
            result = await finish(c)
            assert result["status"] == "failed" and result["failed"] == 1
            with session() as db:
                job = db.query(Vacancy).one()
                assert job.status == "open" and job.missing_since is None
            await start(c, "failed")
            result = await finish(c)
            assert result["successful"] == 1 and result["new"] == 0

    asyncio.run(run())


def test_verification_and_restricted_activation(session):
    with session.begin() as db:
        for name in ("mixed", "gambling", "reject", "hh", "valid", "broken"):
            db.add(
                Employer(
                    name=name,
                    identifier=name,
                    business=name if name in ("mixed", "gambling") else "video_games",
                    decision="reject" if name == "reject" else "approve",
                    source="hh" if name == "hh" else "greenhouse",
                )
            )

    def handler(request):
        return httpx.Response(404) if "/broken/" in request.url.path else board()

    async def run():
        async with client(handler) as c:
            await start(c, "verify")
            assert (await finish(c))["successful"] == 1
            await start(c, "activate")
            result = await finish(c)
            assert result["total"] == 2 and result["activated"] == result["failed"] == 1
            with session() as db:
                assert {e.name for e in db.query(Employer).filter_by(enabled=True)} == {
                    "Synthetic",
                    "valid",
                }
                assert not db.query(Vacancy).count()

    asyncio.run(run())


def test_local_only_and_external_writer(session):
    async def run():
        async with client(lambda r: board()) as c:
            path = "/api/operations"
            body = {"action": "full"}
            assert (
                await c.get(path, headers={"host": "other.example"})
            ).status_code in (400, 403)
            assert (
                await c.post(path, json=body, headers={"origin": URL})
            ).status_code == 403
            token = (await c.get(path)).json()["token"]
            c.headers.update({"x-gamecareer-token": token, "origin": URL})
            for headers in (
                {"origin": "http://evil.example"},
                {"sec-fetch-site": "cross-site"},
            ):
                assert (
                    await c.post(path, json=body, headers=headers)
                ).status_code == 403
            assert (await c.post(path, content="{}")).status_code == 415
            with writer(session):
                assert (await c.post(path, json=body)).status_code == 409
            assert api.operations.snapshot()["status"] == "idle"

    asyncio.run(run())


def test_shared_outage_reports_skipped_source(session, monkeypatch):
    monkeypatch.setenv("CONCURRENCY", "1")
    with session.begin() as db:
        for source in ("lever", "ashby"):
            db.add(
                Employer(
                    name=source,
                    source=source,
                    identifier="example",
                    enabled=True,
                    business="video_games",
                )
            )

    async def run():
        async with client(
            lambda r: httpx.Response(
                503, text="upstream connect error", headers={"Retry-After": "1"}
            )
        ) as c:
            await start(c, "full")
            result = await finish(c)
            assert result["total"] == 3
            assert result["attempted"] == result["failed"] == 2
            assert result["skipped"] == 1

    asyncio.run(run())
