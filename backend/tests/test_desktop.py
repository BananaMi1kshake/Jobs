"""Exercise the installed server with private, disposable homes and databases."""

import asyncio
import importlib.util
import json
import sqlite3
import sys
import tarfile
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import create_engine

from desktop import health, mount_frontend
from models import Base, database_url
from release import VERSION

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("manager", ROOT / "mac/manage.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "Application Support" / "GameCareer"
    m.initialize(path)
    return path


@pytest.fixture
def code(tmp_path):
    root = tmp_path / "installed release"
    m.copy_code(ROOT, root)
    (root / "backend/.venv/bin").mkdir(parents=True)
    # A symlink to the interpreter skips the source virtual environment.
    python = root / "backend/.venv/bin/python"
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    python.chmod(0o700)
    ui = root / "frontend/dist"
    ui.mkdir()
    (ui / "index.html").write_text("Dashboard")
    (ui / "index.js").write_text("script")
    return root


def fixture_db(path):
    engine = create_engine("sqlite:///" + str(path))
    Base.metadata.create_all(engine)
    engine.dispose()
    with sqlite3.connect(path) as db:
        db.execute("create table alembic_version(version_num varchar primary key)")
        db.execute("insert into alembic_version values ('8ba39c16ce99')")
        db.execute("insert into employers(id,name) values (1,'Synthetic')")
        db.execute(
            "insert into vacancies(id,employer_id,title,original,description,source,discovered,status) values (88,1,'Artist','source','source','manual:test','2025-01-01','open')"
        )
        db.execute("insert into applications(vacancy_id,status) values (88,'Saved')")


def test_paths(home, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///legacy.db")
    monkeypatch.delenv("GAMECAREER_HOME", raising=False)
    assert database_url() == "sqlite:///legacy.db"
    monkeypatch.setenv("GAMECAREER_HOME", str(home))
    assert database_url() == "sqlite:///" + str(home / "career.db")


def test_spa_and_api(code):
    app = FastAPI()
    app.get("/api/health")(health)
    mount_frontend(app, code / "frontend/dist")

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1",
            headers={"accept": "text/html"},
        ) as c:
            assert (await c.get("/")).text == "Dashboard"
            assert (await c.get("/vacancies/42")).text == "Dashboard"
            assert (await c.get("/index.js")).text == "script"
            assert (await c.get("/api/health")).json() == {
                "application": "GameCareer",
                "version": VERSION,
            }
            for path in (
                "/api",
                "/api/missing",
                "/assets/missing",
                "/missing.js",
                "/%2e%2e/backend/registry.csv",
            ):
                r = await c.get(path)
                assert r.status_code == 404 and r.text != "Dashboard"
            assert (
                await c.get("/", headers={"host": "other.example"})
            ).status_code == 400

    asyncio.run(run())


def test_legacy_backup_and_duplicate_instance(home, code, tmp_path):
    legacy = tmp_path / "career.db"
    fixture_db(legacy)
    assert m.snapshot(legacy, home / "career.db") == 1
    first = m.start(code, home)
    try:
        assert first.startswith("http://127.0.0.1:")
        assert m.start(code, home) == first
        assert m.identify(home)["version"] == VERSION
        assert (
            httpx.get(first + "api/dashboard", trust_env=False).json()["vacancies"][0][
                "application"
            ]["status"]
            == "Saved"
        )
        assert m.verify(m.backup(home)) == 1
    finally:
        m.stop(home)
    assert not m.running(home)
    assert m.verify(legacy) == 1


def test_foreign_port(home, code):
    import socket

    fixture_db(home / "career.db")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        (home / "instance.json").write_text(
            json.dumps({"port": port, "key": "stale", "version": VERSION})
        )
        assert not m.identify(home)
        assert m.start(code, home) != f"http://127.0.0.1:{port}/"
        m.stop(home)
        assert sock.getsockname()[1] == port


def test_refuse_unverified_stop(home):
    with (
        m.exclusive(home / "service.lock"),
        pytest.raises(RuntimeError, match="identity"),
    ):
        m.stop(home)
    assert not list(home.glob("stop-*"))


def test_repeat_install_restore_and_update(home, code, tmp_path, monkeypatch):
    current = tmp_path / "current"

    def stage(name):
        p = tmp_path / name
        m.initialize(p)
        return p

    assert m.deploy(code, home, stage("new"), current)
    assert m.verify(home / "career.db") == 0
    with sqlite3.connect(home / "career.db") as db:
        assert db.execute("select count(*) from employers").fetchone()[0] >= 802
    saved = stage("restore")
    fixture_db(saved / "career.db")
    monkeypatch.setattr(m, "confirm", lambda: False)
    assert not m.deploy(code, home, saved, current, True)
    assert m.verify(home / "career.db") == 0
    monkeypatch.setattr(m, "confirm", lambda: True)
    assert m.deploy(code, home, saved, current, True)
    assert m.verify(home / "career.db") == 1
    before = (home / "career.db").read_bytes()
    assert m.deploy(code, home, stage("again"), current)
    assert (home / "career.db").read_bytes() == before
    with sqlite3.connect(home / "career.db") as db:
        assert db.execute("select vacancy_id,status from applications").fetchone() == (
            88,
            "Saved",
        )
    assert len(list((home / "backups").glob("*.db"))) == 2
    assert current.resolve() == code
    m.start(code, home)
    try:
        with pytest.raises(FileNotFoundError):
            m.deploy(tmp_path / "invalid", home, stage("failed"), current)
        assert m.identify(home) and current.resolve() == code
        assert m.verify(home / "career.db") == 1
    finally:
        m.stop(home)


def test_update_refuses_other_remote(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "CODE", tmp_path)
    (tmp_path / "repository").write_text("different")
    with pytest.raises(ValueError, match="repository"):
        m.update_source(tmp_path / "source")


def test_corrupt_restore(home):
    (home / "bad.db").write_text("invalid")
    with pytest.raises(sqlite3.DatabaseError):
        m.snapshot(home / "bad.db", home / "career.db")
    assert not (home / "career.db").exists()


def test_reject_traversal(home, tmp_path, monkeypatch):
    def fake_decrypt(*args, **kwargs):
        with tarfile.open(home / "snapshot.tar", "w") as archive:
            archive.addfile(tarfile.TarInfo("../outside"))

    monkeypatch.setattr(m.subprocess, "run", fake_decrypt)
    key = tmp_path / "key"
    key.write_text("synthetic")
    with pytest.raises(ValueError, match="Unexpected"):
        m.restore_archive(tmp_path / "data.gpg", key, home)
    assert not (home.parent / "outside").exists()


def test_idempotent_build_inputs(code, tmp_path):
    link = tmp_path / "current"
    m.switch(link, code)
    assert m.ready_release(ROOT, link)
    (code / "frontend/src.tsx").write_text("different")
    assert not m.ready_release(ROOT, link)


def test_wrong_service_proof(home, monkeypatch):
    class Response:
        status = 200

        def read(self, _):
            return json.dumps(
                {"application": "GameCareer", "version": VERSION, "proof": "wrong"}
            )

    class Impostor:
        def request(self, *args):
            pass

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(m.http.client, "HTTPConnection", lambda *args, **kw: Impostor())
    (home / "instance.json").write_text(
        json.dumps({"port": 10000, "key": "fixture", "version": VERSION})
    )
    with m.exclusive(home / "service.lock"):
        assert not m.identify(home)


def test_restore_rollback_after_failed_switch(home, code, tmp_path, monkeypatch):
    fixture_db(home / "career.db")
    stage = tmp_path / "stage"
    m.initialize(stage)
    fixture_db(stage / "career.db")
    with sqlite3.connect(stage / "career.db") as db:
        db.execute("update vacancies set title='Changed'")
    monkeypatch.setattr(m, "confirm", lambda: True)

    def fail_switch(*args):
        raise OSError("switch failed")

    monkeypatch.setattr(m, "switch", fail_switch)
    with pytest.raises(OSError, match="switch failed"):
        m.deploy(code, home, stage, tmp_path / "current", True)
    with sqlite3.connect(home / "career.db") as db:
        assert db.execute("select title from vacancies").fetchone() == ("Artist",)


def test_installed_collection_preserves_workspace(home, code):
    import time

    fixture_db(home / "career.db")
    url = m.start(code, home)
    try:
        with httpx.Client(base_url=url, trust_env=False) as c:
            token = c.get("/api/operations").json()["token"]
            response = c.post(
                "/api/operations",
                json={"action": "full"},
                headers={"origin": url.rstrip("/"), "x-gamecareer-token": token},
            )
            assert response.status_code == 202
            for _ in range(100):
                job = c.get("/api/operations").json()["operation"]
                if job["status"] != "running":
                    break
                time.sleep(0.02)
            assert job["status"] == "complete" and job["total"] == 0
            assert c.get("/api/dashboard").json()["first_run"]
        with sqlite3.connect(home / "career.db") as db:
            assert db.execute(
                "select vacancy_id,status from applications"
            ).fetchall() == [(88, "Saved")]
            assert db.execute("pragma integrity_check").fetchone() == ("ok",)
    finally:
        m.stop(home)
