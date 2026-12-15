"""Static UI and loopback service for the installed launcher."""

import hashlib
import hmac
import json
import os
import socket
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from release import VERSION


def health(challenge: str = ""):
    result = {"application": "GameCareer", "version": VERSION}
    key = os.getenv("GAMECAREER_INSTANCE")
    if key:
        result["proof"] = hmac.new(
            key.encode(), challenge.encode(), hashlib.sha256
        ).hexdigest()
    return result


def mount_frontend(app, root):
    root = Path(root).resolve()
    if not (root / "index.html").is_file():
        raise RuntimeError("Dashboard build missing. Run the installer again.")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(request: Request, path: str):
        first = path.split("/")[0].lower()
        target = (root / path).resolve()
        if (
            first == "api"
            or not target.is_relative_to(root)
            or ".." in Path(path).parts
        ):
            raise HTTPException(404)
        if target.is_file():
            return FileResponse(target)
        if (
            first == "assets"
            or target.suffix
            or "text/html" not in request.headers.get("accept", "*/*")
            and path
        ):
            raise HTTPException(404)
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-store"})


def serve():
    import fcntl

    import uvicorn

    from api import app, operations

    directory = Path(os.environ["GAMECAREER_HOME"])
    key = os.environ["GAMECAREER_INSTANCE"]
    state = directory / "instance.json"
    stop = directory / ("stop-" + key)
    mount_frontend(app, Path(__file__).resolve().parents[1] / "frontend/dist")

    class LocalServer(uvicorn.Server):
        async def on_tick(self, counter):
            return (
                stop.exists() and operations.snapshot()["status"] != "running"
            ) or await super().on_tick(counter)

    with (directory / "service.lock").open("a") as lock, socket.socket() as sock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        sock.bind(("127.0.0.1", 0))
        sock.set_inheritable(False)
        temp = state.with_suffix(".tmp")
        temp.write_text(
            json.dumps({"key": key, "port": sock.getsockname()[1], "version": VERSION})
        )
        temp.replace(state)
        try:
            server = LocalServer(
                uvicorn.Config(
                    app, host="127.0.0.1", access_log=False, proxy_headers=False
                )
            )
            server.run(sockets=[sock])
        finally:
            state.unlink(missing_ok=True)
            stop.unlink(missing_ok=True)


if __name__ == "__main__":
    serve()
