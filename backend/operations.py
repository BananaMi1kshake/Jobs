"""Process-local progress for the single loopback service. Results stay in SQLite."""

import asyncio
import logging
import os
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from activate import activate_locked
from collect import collect_locked
from models import Employer
from verify import verify_locked
from writers import writer


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["full", "due", "failed", "verify", "activate", "reveal"]


TOKEN = secrets.token_urlsafe(32)
APP_PATH = Path.home() / "Applications/GameCareer.app"


def local_request(request: Request):
    hosts = {"127.0.0.1", "localhost", "::1"}
    if (
        not request.client
        or request.client.host not in hosts
        or request.url.hostname not in hosts
    ):
        raise HTTPException(403, "Collection is available only on this computer.")
    if request.headers.get("sec-fetch-site", "same-origin") not in (
        "same-origin",
        "none",
    ):
        raise HTTPException(403, "Open the local dashboard to use these controls.")
    if request.method == "POST" and (
        request.headers.get("origin") != "http://" + request.headers["host"]
        or not secrets.compare_digest(
            request.headers.get("x-gamecareer-token", ""), TOKEN
        )
    ):
        raise HTTPException(
            403, "Reload the local dashboard before starting an operation."
        )


def reveal():
    if (
        sys.platform != "darwin"
        or not os.getenv("GAMECAREER_INSTANCE")
        or not APP_PATH.is_dir()
    ):
        raise HTTPException(
            404, "GameCareer.app was not found in your home Applications folder."
        )
    if subprocess.run(["/usr/bin/open", "-R", str(APP_PATH)], check=False).returncode:
        raise HTTPException(500, "Finder could not reveal the app.")
    return {"path": str(APP_PATH)}


class Operations:
    def __init__(self):
        self.guard = threading.Lock()
        self.state = {"status": "idle"}
        self.started = 0

    def snapshot(self):
        with self.guard:
            state = self.state.copy()
            if state["status"] == "running":
                state["seconds"] = round(time.monotonic() - self.started, 1)
            return state

    def begin(self, action, session, transport=None):
        with self.guard:
            if self.state["status"] == "running":
                raise HTTPException(409, "A source operation is already running.")
            lock = writer(session)
            self.started = time.monotonic()
            self.state = {
                "id": secrets.token_hex(8),
                "action": action,
                "status": "running",
                "total": 0,
                "attempted": 0,
                "successful": 0,
                "failed": 0,
                "skipped": 0,
                "retrieved": 0,
                "new": 0,
                "activated": 0,
                "seconds": 0,
                "message": "Preparing sources…",
            }
            try:
                threading.Thread(
                    target=self._worker,
                    args=(session, transport, lock),
                    name="GameCareer-sources",
                    daemon=False,
                ).start()
            except RuntimeError:
                lock.close()
                self.state = {"status": "idle"}
                raise
            return self.state.copy()

    def plan(self, total):
        with self.guard:
            self.state.update(total=total, message="Checking sources…")

    def record(self, status, count, new=None, activated=False):
        with self.guard:
            s = self.state
            s["successful" if status == "success" else status] += 1
            s["attempted"] += int(status != "skipped")
            s["retrieved"] += count
            s["activated"] += int(activated)
            if new is not None:
                s["new"] = new

    async def _execute(self, session, transport):
        action = self.state["action"]
        if action == "activate":
            await activate_locked(session, transport, self)
        elif action == "verify":
            await verify_locked(session=session, transport=transport, progress=self)
        else:
            with session() as db:
                ids = set(
                    db.scalars(
                        select(Employer.id).filter(
                            Employer.enabled.is_(True), Employer.source != "hh"
                        )
                    )
                )
            await collect_locked(
                session, transport, target_ids=ids, mode=action, progress=self
            )

    def _worker(self, session, transport, lock):
        status = "complete"
        try:
            asyncio.run(self._execute(session, transport))
            s = self.state
            if not s["total"]:
                message = {
                    "due": "No sources are due yet.",
                    "failed": "No failed sources to retry.",
                    "activate": "No eligible inactive sources to check.",
                }.get(s["action"], "No eligible enabled sources.")
            elif s["failed"] or s["skipped"]:
                status = "partial" if s["successful"] else "failed"
                message = (
                    "Some sources could not be checked."
                    if s["successful"]
                    else "No sources were checked successfully."
                )
                message += " See Employers and Diagnostics for details."
                if s["activated"]:
                    message += " Refresh all to collect from newly enabled sources."
            elif s["action"] == "activate":
                message = f"Enabled {s['activated']} verified sources. Refresh all to collect their vacancies."
            elif s["action"] == "verify":
                message = "Verification complete. Refresh all to collect vacancies."
            else:
                message = f"Collection complete. {s['new']} new vacancies."
        except Exception:
            logging.getLogger(__name__).exception("Source operation failed")
            status = "failed"
            message = "Operation interrupted. Check the service log before retrying."
        finally:
            with self.guard:
                lock.close()
                self.state.update(
                    status=status,
                    message=message,
                    seconds=round(time.monotonic() - self.started, 1),
                )
