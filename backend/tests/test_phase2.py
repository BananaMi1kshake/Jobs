"""Strictly synthetic offline tests, including API and robots responses."""

import asyncio
import fcntl
import os
import sqlite3
import subprocess
from datetime import datetime, timedelta

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from collect import collect, selected
from connectors import ADAPTERS, Feed
from geo import classify, conflict
from leads import merge
from models import Application, Base, Employer, Result, Run, SourceCheck, Vacancy
from overview import category, overview
from policy import eligible, review
from sources import hh_search
from verify import verify


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setenv("REQUEST_INTERVAL", "0")
    monkeypatch.setenv("PAGE_INTERVAL", "0")
    monkeypatch.setenv("HH_TOKEN", "synthetic")
    monkeypatch.setenv("HH_USER_AGENT", "demo/1.0 (test@example.org)")


@pytest.fixture
def db(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "mock.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory.begin() as s:
        s.add(Employer(name="Demo", source="workable", identifier="demo", enabled=True))
    return factory


def transport(handler, robots=""):
    return httpx.MockTransport(
        lambda req: (
            httpx.Response(200, text=robots)
            if req.url.path == "/robots.txt"
            else handler(req)
        )
    )


def fetch(kind, handler, slug="demo", robots=""):
    async def main():
        async with httpx.AsyncClient(transport=transport(handler, robots)) as client:
            f = Feed(client, asyncio.Lock())
            return await ADAPTERS[kind](f, slug)

    return asyncio.run(main())


def work(code="a", city="Tokyo"):
    return {
        "shortcode": code,
        "url": "https://example.org/job/" + code,
        "title": "Producer",
        "city": city,
        "locations": [{"city": city}],
        "description": "Example only",
    }


rss = """<rss><channel><title>Demo</title><link>https://example.org/jobs</link>{}</channel></rss>"""
item = "<item><title>Artist</title><link>https://example.org/jobs/3</link><guid>abc</guid><description>Original</description><remoteStatus>remote</remoteStatus></item>"


def test_rss():
    j = fetch("teamtailor", lambda req: httpx.Response(200, text=rss.format(item)))[0]
    assert (
        j.external_id == "abc" and j.original == "Original" and j.location == "remote"
    )
    assert (
        fetch("teamtailor", lambda req: httpx.Response(200, text=rss.format(""))) == []
    )


@pytest.mark.parametrize(
    "kind", ["teamtailor", "workable", "recruitee", "hh", "generic"]
)
@pytest.mark.parametrize("code", [401, 403, 429, 200])
def test_source_errors(kind, code):
    slug = {"generic": "https://example.org/jobs", "hh": "123"}.get(kind, "demo")
    with pytest.raises((ValueError, httpx.HTTPStatusError)):
        fetch(
            kind,
            lambda req: httpx.Response(
                code, text="invalid", headers={"Retry-After": "1"}
            ),
            slug,
        )


@pytest.mark.parametrize("kind,field", [("workable", "jobs"), ("recruitee", "offers")])
def test_widgets(kind, field):
    def respond(req):
        if "page=2" in str(req.url):
            return httpx.Response(200, json={field: []})
        row = (
            work()
            if kind == "workable"
            else {
                "slug": "test",
                "title": "Producer",
                "careers_url": "https://example.org/a",
                "requirements": "Test",
                "published_at": "2023-01-01 12:15:00 UTC",
            }
        )
        return httpx.Response(200, json={field: [row], "next": "?page=2"})

    assert fetch(kind, respond)[0].title == "Producer"
    assert fetch(kind, lambda req: httpx.Response(200, json={field: []})) == []


def test_hh_search():
    def respond(req):
        assert req.headers["Authorization"] == "Bearer synthetic"
        if req.url.path.endswith("vacancies"):
            page = int(req.url.params["page"])
            assert req.url.params["area"] == "40"
            assert req.url.params["work_format"] == "REMOTE"
            return httpx.Response(
                200, json={"items": [{"id": str(page + 1)}], "page": page, "pages": 2}
            )
        key = req.url.path.split("/")[-1]
        return httpx.Response(
            200,
            json={
                "id": key,
                "name": "Продюсер",
                "description": "Игры",
                "schedule": {"name": "Удаленная работа"},
                "alternate_url": "https://hh.kz/vacancy/" + key,
                "salary": {"currency": "KZT", "from": 100},
            },
        )

    async def main():
        async with httpx.AsyncClient(transport=transport(respond)) as client:
            f = Feed(client, asyncio.Lock())
            roles = await hh_search(f, text="игры", areas=["40"], remote=True)
            assert len(roles) == 2 and not f.complete
            assert (
                roles[0].currency == "KZT"
                and roles[0].original == "Игры"
                and roles[0].geography == "remote unconfirmed"
            )

    asyncio.run(main())


def test_application_and_diagnostics(db):
    data = [work(), work(city="Almaty"), work("b")]
    tr = transport(lambda req: httpx.Response(200, json={"jobs": data}))
    assert asyncio.run(verify(session=db, transport=tr))[0]["count"] == 2
    assert not asyncio.run(collect(db, tr))
    with db.begin() as s:
        assert s.query(SourceCheck).count() == 1
        assert s.get(Run, 1).prevented == 1 and s.get(Run, 1).retrieved == 3
        v = s.get(Vacancy, 1)
        stamp = v.discovered
        assert (
            "Tokyo" in v.location
            and "Almaty" in v.location
            and len(v.raw["variants"]) == 2
        )
        s.add(Application(vacancy_id=1, status="Applied"))
    data.reverse()
    assert not asyncio.run(collect(db, tr))
    with db.begin() as s:
        assert s.get(Vacancy, 1).discovered == stamp
        assert s.get(Application, 1).status == "Applied"
        assert s.get(Run, 2).new == 0
        assert overview(s)["counts"]["function"]["production"] == 2
        s.get(Employer, 1).source = "hh"
        s.get(Employer, 1).identifier = "15"
        s.get(Vacancy, 1).source = "hh:15"
    for day in (1, 10):
        assert not asyncio.run(
            collect(
                db,
                transport(
                    lambda req: httpx.Response(
                        200, json={"page": 0, "pages": 0, "items": []}
                    )
                ),
                lambda day=day: datetime(2030, 1, day),
            )
        )
    with db() as s:
        assert s.get(Vacancy, 1).status == "open" and not s.get(Result, 4).complete


def test_generic(monkeypatch):
    requests = []

    def respond(req):
        requests.append(req.url.path)
        if req.url.path == "/jobs":
            return httpx.Response(
                200,
                text='<title>Studio</title><a href="/about">About</a><a href="/jobs/artist">Open role</a>',
            )
        return httpx.Response(
            200,
            text='<title>Artist</title><script type="application/ld+json">{"@graph":[{"@type":"JobPosting","title":"Artist","description":"Synthetic role with detailed responsibilities and artistic skills required by this example."}]}</script>',
        )

    url = "https://example.org/jobs"
    assert fetch("generic", respond, url)[0].url == url + "/artist"
    assert requests == ["/jobs", "/jobs/artist"]
    with pytest.raises(ValueError):
        fetch("generic", respond, url, "User-agent: *\nDisallow: /jobs")
    monkeypatch.setenv("PAGE_DEPTH", "0")
    with pytest.raises(ValueError):
        fetch("generic", respond, url)
    monkeypatch.setenv("PAGE_LIMIT", "1")
    with pytest.raises(ValueError):
        fetch("generic", respond, url)


def test_hh_requires_token(monkeypatch):
    monkeypatch.delenv("HH_TOKEN")
    with pytest.raises(ValueError, match="HH_TOKEN"):
        fetch("hh", lambda req: pytest.fail(), "1234")


def test_scheduling_and_review(db):
    with db.begin() as s:
        e = s.get(Employer, 1)
        e.verification = "connected"
        e.industries = "Mixed - games"
        assert not eligible(e)
        review(s, e, "mixed", "approve", "Checked", "https://example.org")
        assert eligible(e) and e.enabled
        e.verified_at = datetime.now()
        assert selected(e, "new", "workable", "Demo", datetime.now())
        e.attempted_at = datetime.now()
        assert not selected(e, "due", None, None, datetime.now())
        assert selected(e, "due", None, None, datetime.now() + timedelta(days=2))
        e.failures = 1
        assert selected(e, "failed", None, None, datetime.now())
        assert not selected(e, "failed", "lever", None, datetime.now())
        review(s, e, "gambling", "reject", "Excluded", "https://example.org")
        assert not eligible(e)
        with pytest.raises(ValueError):
            review(s, e, "gambling", "approve", "bad", "source")
        path = s.get_bind().url.database
    with open(path + ".lock", "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        with pytest.raises(RuntimeError):
            asyncio.run(collect(db))


def test_lead_identity(db):
    def row(n, w, p=None):
        return {
            "name": n,
            "website": "https://" + w,
            "source_url": "https://directory.example",
            "discovery": "portfolio",
            "industries": "Mobile",
            "parent": p,
        }

    with db.begin() as s:
        rejected = merge(
            s,
            [
                row("Studio A", "a.example"),
                row("Studio-A", "a.example"),
                row("Alternate", "www.a.example"),
                row("Studio B", "a.example", "Studio A"),
            ],
        )
        assert len(rejected) == 2 and s.query(Employer).count() == 3


def test_migration(tmp_path):
    path = tmp_path / "migration.db"

    def upgrade(version):
        subprocess.run(
            [__import__("sys").executable, "-m", "alembic", "upgrade", version],
            check=True,
            env={**os.environ, "DATABASE_URL": "sqlite:///" + str(path)},
        )

    upgrade("019262dcc188")
    with sqlite3.connect(path) as c:
        c.execute("insert into employers(id,name) values(1,'Synthetic')")
        c.execute("insert into vacancies(id,employer_id,title) values(1,1,'Synthetic')")
        c.execute("insert into applications(vacancy_id,status) values(1,'Applied')")
    upgrade("head")
    with sqlite3.connect(path) as c:
        assert c.execute("select vacancy_id,status from applications").fetchone() == (
            1,
            "Applied",
        )


def test_categories():
    assert category("Commercial Operations Manager") == "commercial operations"
    assert category("Unclassified") == "other"
    assert classify("Remote Asia", "")[0] == "regional"
    assert classify("Remote EMEA", "")[0] == "regional"
    assert conflict(classify("Remote worldwide", "US residents only")[1])


def test_rss_pagination():
    def response(req):
        link = (
            '<link rel="next" href="/jobs.rss?page=2"/>' if not req.url.query else item
        )
        return httpx.Response(200, text=rss.format(link))

    assert len(fetch("teamtailor", response)) == 1


def test_generic_sitemap():
    def response(req):
        if req.url.path == "/sitemap.xml":
            return httpx.Response(
                200,
                text="<urlset><url><loc>https://example.org/jobs/2</loc></url></urlset>",
            )
        if req.url.path == "/jobs/2":
            return httpx.Response(
                200,
                text='<title>Position</title><script type="application/ld+json">{"@type":"JobPosting","title":"Artist","description":"A sufficiently long description to provide real evidence for our synthetic artist position."}</script>',
            )
        return httpx.Response(200, text="<title>Vacancies</title>")

    assert fetch("generic", response, "https://example.org/jobs")[0].url.endswith(
        "/jobs/2"
    )


def test_repost_does_not_overwrite_closed_application(db):
    tr = transport(lambda req: httpx.Response(200, json={"jobs": [work()]}))
    assert not asyncio.run(collect(db, tr))
    with db.begin() as s:
        s.get(Vacancy, 1).status = "closed"
        s.add(Application(vacancy_id=1, status="Applied"))
    other = {**work(), "title": "Another position", "shortcode": "replacement"}
    assert (
        asyncio.run(
            collect(
                db, transport(lambda req: httpx.Response(200, json={"jobs": [other]}))
            )
        )
        == 1
    )
    with db() as s:
        assert s.get(Vacancy, 1).status == "closed"
        assert s.get(Vacancy, 1).title == "Producer"
        assert s.get(Application, 1).status == "Applied"


def test_hidden_gambling_source_rejected(db):
    with db.begin() as s:
        review(
            s,
            s.get(Employer, 1),
            "gambling",
            "reject",
            "Explicitly excluded",
            "https://example.org",
        )
    report = asyncio.run(
        verify(scope="all", session=db, transport=transport(lambda req: pytest.fail()))
    )
    assert report[0]["outcome"] == "excluded"


def test_declared_board_change_survives_block(db):
    with db.begin() as s:
        e = s.get(Employer, 1)
        e.source = e.identifier = None
        e.careers = "https://example.org/jobs"

    def handler(req):
        if req.url.host == "example.org":
            return httpx.Response(
                200,
                text='<title>Studio</title><a href="https://apply.workable.com/fixture/">Roles</a>',
            )
        return httpx.Response(403)

    result = asyncio.run(verify(session=db, transport=transport(handler)))[0]
    assert result["outcome"] == "access_denied" and result["identifier"] == "fixture"
