"""Offline synthetic boards only. No public services are called."""

import asyncio
import csv
import json

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from collect import collect
from discovery import detect
from models import Base, Employer, Run, Vacancy
from registry import load
from reports import export
from verify import verify
from workflow import compare, snapshot


@pytest.fixture
def factory(monkeypatch, tmp_path):
    monkeypatch.setenv("REQUEST_INTERVAL", "0")
    engine = create_engine("sqlite:///" + str(tmp_path / "mock.db"))
    Base.metadata.create_all(engine)
    session = sessionmaker(engine)
    with session.begin() as db:
        db.add(
            Employer(
                name="Fixture", careers="https://jobs.eu.lever.co/fixture", enabled=True
            )
        )
    return session


@pytest.mark.parametrize(
    "link,pair",
    [
        ("https://jobs.lever.co/example/123", ("lever", "example")),
        ("https://jobs.eu.lever.co/example", ("lever_eu", "example")),
        (
            "https://boards.greenhouse.io/embed/job_board?for=example",
            ("greenhouse", "example"),
        ),
        ("https://job-boards.greenhouse.io/example", ("greenhouse", "example")),
        ("https://jobs.ashbyhq.com/example", ("ashby", "example")),
        ("https://apply.workable.com/example", ("workable", "example")),
        ("https://example.recruitee.com", ("recruitee", "example")),
    ],
)
def test_detect(link, pair):
    assert detect(link) == [pair]
    for fragment in [
        f'<iframe src="{link}"></iframe>',
        f'<a href="{link}">jobs</a>',
        f'<script type="application/ld+json">{{"url":"{link}"}}</script>',
    ]:
        assert detect("https://example.org", fragment) == [pair]
    assert not detect("https://jobs.lever.co.example.org/foo")


def check(factory, handler):
    return asyncio.run(
        verify(name="Fixture", session=factory, transport=httpx.MockTransport(handler))
    )[0]


@pytest.mark.parametrize(
    "code,body,label",
    [
        (403, {}, "access_denied"),
        (404, {}, "board_not_found"),
        (200, {}, "malformed"),
        (200, [], "empty"),
        (429, {}, "rate_limited"),
        (401, {}, "access_denied"),
        (400, {}, "invalid_request"),
    ],
)
def test_verify(factory, code, body, label):
    r = check(
        factory,
        lambda req: httpx.Response(code, json=body, headers={"Retry-After": "1"}),
    )
    assert r["endpoint"].startswith("https://api.eu.lever.co/v0/postings/fixture?")
    assert r["http"] == code and r["outcome"] == label and r["checked"]
    with factory() as db:
        e = db.get(Employer, 1)
        assert (e.verification == "connected") == (label == "empty")
        assert (e.verification == "unavailable") == (code == 404)
        assert (r["format_valid"] is False) == (label == "malformed")


def test_network_transition(factory):
    def denied(req):
        raise httpx.ProxyError("403 Forbidden")

    r = check(factory, denied)
    assert (
        r["outcome"] == "proxy_blocked"
        and r["identifier"] == "fixture"
        and r["http"] is None
    )
    assert check(factory, lambda req: httpx.Response(200, json=[]))["count"] == 0
    check(factory, denied)
    with factory() as db:
        e = db.get(Employer, 1)
        assert e.verification == "lead" and e.verified_at and e.identifier == "fixture"


def test_invalid(factory):
    with factory.begin() as db:
        e = db.get(Employer, 1)
        e.source = "ashby"
        e.identifier = "../other"
    assert check(factory, lambda req: pytest.fail())["outcome"] == "invalid_identifier"


def test_ambiguous(factory):
    with factory.begin() as db:
        db.get(Employer, 1).careers = "https://example.org/jobs"
    r = check(
        factory,
        lambda req: httpx.Response(
            200,
            text='<a href="https://jobs.lever.co/a"></a><a href="https://jobs.lever.co/b"></a>',
        ),
    )
    assert r["outcome"] == "review" and not r["identifier"]


def test_seed_and_report(factory, tmp_path):
    with factory.begin() as db:
        load(db, "registry.csv", seed=True)
        db.query(Employer).filter_by(name="Riot Games").one().enabled = False
        load(db, "registry.csv", seed=True)
        assert not db.query(Employer).filter_by(name="Riot Games").one().enabled
        stats = export(db, tmp_path)
    assert stats["Registered"] >= 151
    assert (
        len(list(csv.DictReader((tmp_path / "coverage.csv").open())))
        == stats["Registered"]
    )
    data = json.loads((tmp_path / "coverage.json").read_text())
    assert (
        sum(x["Registered"] for x in data["groups"]["source"].values())
        == stats["Registered"]
    )


def test_diagnostics(factory):
    row = {"text": "Synthetic", "id": "1", "hostedUrl": "https://example.org/a"}
    check(factory, lambda req: httpx.Response(200, json=[row]))
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, json=[row, {**row, "id": "2"}])
    )
    snapshots = []
    for i in (1, 2):
        assert asyncio.run(collect(factory, transport)) == 0
        with factory() as db:
            r = db.get(Run, i)
            assert r.requests == r.responses_ok == r.unique_count == r.prevented == 1
            assert r.retrieved == 2 and r.unchanged == i - 1 and r.new == 2 - i
            assert r.duration_ms >= 0 and db.query(Vacancy).count() == 1
            snapshots.append(snapshot(db, [1]))
    assert compare(*snapshots, set()) == {
        "matched": 1,
        "seen_advanced": 1,
        "unchanged_raw": 1,
        "errors": [],
    }


def test_embedded_urls_and_noise():
    page = r"""<a href="https://[broken"></a>
    <script>window.data="https:\u002F\u002Fjobs.lever.co\u002Fstudio\u002F123"</script>
    <a href="https://www.teamtailor.com">vendor</a>"""
    assert detect("https://example.org/jobs", page) == [("lever", "studio")]


def test_live_workflow_cohort(factory, monkeypatch, tmp_path):
    from functools import partial

    import workflow

    with factory.begin() as db:
        e = db.get(Employer, 1)
        e.source = "lever_eu"
        e.identifier = "fixture"
        e.verification = "connected"
        db.add(
            Employer(
                name="Mixed fixture",
                industries="Mixed - test",
                enabled=True,
                verification="connected",
            )
        )
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json=[
                {
                    "id": "a",
                    "text": "Example",
                    "hostedUrl": "https://example.org/jobs/a",
                }
            ],
        )
    )
    monkeypatch.setattr(workflow, "Session", factory)
    monkeypatch.setattr(
        workflow, "collect", partial(collect, session=factory, transport=transport)
    )
    assert asyncio.run(workflow.repeat(tmp_path)) == 0
    result = json.loads((tmp_path / "repeat.json").read_text())
    assert (
        result["eligible"] == 1 and result["runs"] == [1, 2] and result["matched"] == 1
    )
