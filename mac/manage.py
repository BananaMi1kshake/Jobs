"""Local lifecycle management. Only the installed server can consume its stop file."""

import contextlib
import fcntl
import hashlib
import hmac
import http.client
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home() / "Library/Application Support/GameCareer"
CODE = Path.home() / "Applications/.GameCareer"
REPO = "https://github.com/BananaMi1kshake/Jobs.git"
APP = Path.home() / "Applications/GameCareer.app"


def initialize(home):
    for folder in (home, home / "logs", home / "backups", home / "reports"):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)


@contextlib.contextmanager
def exclusive(path):
    with path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(
                "GameCareer is busy. Wait for the current operation and try again."
            ) from exc
        yield


def running(home):
    try:
        with exclusive(home / "service.lock"):
            return False
    except RuntimeError:
        return True


def identify(home):
    if not running(home):
        return None
    try:
        state = json.loads((home / "instance.json").read_text())
        challenge = secrets.token_hex(16)
        with contextlib.closing(
            http.client.HTTPConnection("127.0.0.1", int(state["port"]), timeout=1)
        ) as client:
            client.request("GET", "/api/health?challenge=" + challenge)
            response = client.getresponse()
            body = json.loads(response.read(2048))
        proof = hmac.new(
            state["key"].encode(), challenge.encode(), hashlib.sha256
        ).hexdigest()
        if (
            response.status == 200
            and body["application"] == "GameCareer"
            and body["version"] == state["version"]
            and hmac.compare_digest(proof, body["proof"])
        ):
            return state
    except (OSError, KeyError, TypeError, ValueError, http.client.HTTPException):
        pass
    return None


def stop(home):
    if not running(home):
        return
    state = identify(home)
    if not state:
        raise RuntimeError(
            "Cannot confirm the running service identity. No process was stopped."
        )
    (home / ("stop-" + state["key"])).touch()
    for _ in range(300):
        if not running(home):
            return
        time.sleep(0.1)
    raise RuntimeError(
        "Waiting for database activity to finish. Please try again later."
    )


def environment(home):
    env = os.environ.copy()
    for key in ("DATABASE_URL", "PYTHONPATH", "PYTHONHOME", "GAMECAREER_INSTANCE"):
        env.pop(key, None)
    return dict(env, GAMECAREER_HOME=str(home), PYTHONNOUSERSITE="1")


def start(root, home):
    if not running(home):
        if not (home / "career.db").is_file():
            raise RuntimeError(
                "The installed database is missing. Run Restore or Install GameCareer.command."
            )
        env = environment(home)
        env["GAMECAREER_INSTANCE"] = secrets.token_hex(32)
        backend = root / "backend"
        with (home / "logs/service.log").open("ab") as log:
            child = subprocess.Popen(
                [backend / ".venv/bin/python", "desktop.py"],
                cwd=backend,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
    else:
        child = None
    for _ in range(300):
        if child and child.poll() is not None:
            break
        state = identify(home)
        if state:
            return "http://127.0.0.1:" + str(state["port"]) + "/"
        time.sleep(0.1)
    raise RuntimeError(
        "GameCareer health check failed. See logs/service.log. No other service was opened."
    )


def validate(conn):
    tables = {
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if (
        not {"employers", "vacancies", "profiles", "applications", "alembic_version"}
        <= tables
    ):
        raise ValueError("This is not a GameCareer database.")
    if (
        conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
        or conn.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ValueError("Database integrity check failed.")
    return conn.execute("SELECT count(*) FROM vacancies").fetchone()[0]


def read_db(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)


def verify(path):
    with contextlib.closing(read_db(path)) as db:
        return validate(db)


def snapshot(source, target):
    with contextlib.closing(read_db(source)) as db:
        validate(db)
        with target.open("xb"):
            pass
        with contextlib.closing(sqlite3.connect(target)) as dest:
            db.backup(dest)
    return verify(target)


def backup(home):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = home / "backups" / ("career-" + stamp + ".db")
    count = snapshot(home / "career.db", target)
    print(f"Verified backup with {count} vacancies at {target}")
    return target


def restore_archive(archive, key, stage):
    # Decrypt into a private staging folder. Never extract supplied paths or links.
    plain = stage / "snapshot.tar"
    with key.open("rb") as secret:
        subprocess.run(
            [
                "gpg",
                "--batch",
                "--no-symkey-cache",
                "--pinentry-mode",
                "loopback",
                "--passphrase-fd",
                "0",
                "--output",
                plain,
                "--decrypt",
                archive,
            ],
            stdin=secret,
            check=True,
        )
    allowed = {"career.db", "reports/baseline25.db", "preferences.json"}
    seen = set()
    with tarfile.open(plain, "r:") as tar:
        for member in tar:
            if (
                member.name not in allowed
                or member.name in seen
                or not member.isfile()
                or member.size > 2**31
            ):
                raise ValueError("Unexpected backup member.")
            seen.add(member.name)
            dest = stage / member.name
            with tar.extractfile(member) as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out)
            if dest.suffix == ".db":
                verify(dest)
            else:
                json.loads(dest.read_text())
    return verify(stage / "career.db")


def switch(link, target):
    temp = link.parent / ("link-" + secrets.token_hex(8))
    temp.symlink_to(target, target_is_directory=True)
    temp.replace(link)


def smoke(root, home):
    try:
        url = start(root, home)
        with contextlib.closing(
            http.client.HTTPConnection(
                "127.0.0.1", int(url.split(":")[-1].rstrip("/")), timeout=15
            )
        ) as client:
            for path in ("/", "/api/dashboard"):
                client.request("GET", path)
                response = client.getresponse()
                if response.status != 200 or not response.read():
                    raise RuntimeError("Startup check failed for " + path)
    finally:
        stop(home)


def schema_version(path):
    with contextlib.closing(read_db(path)) as db:
        return db.execute(
            "SELECT version_num FROM alembic_version ORDER BY version_num"
        ).fetchall()


def migrate(root, stage):
    backend = root / "backend"
    python = backend / ".venv/bin/python"
    fresh = not (stage / "career.db").exists()
    env = environment(stage)
    subprocess.run(
        [python, "-m", "alembic", "upgrade", "head"], cwd=backend, env=env, check=True
    )
    if fresh:
        subprocess.run([python, "prepare.py"], cwd=backend, env=env, check=True)
    print("Validated database with", verify(stage / "career.db"), "vacancies.")
    smoke(root, stage)


def choose(prompt):
    script = 'POSIX path of (choose file with prompt "' + prompt + '")'
    result = subprocess.run(
        ["/usr/bin/osascript", "-e", script],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError("File selection cancelled.")
    return Path(result.stdout.rstrip("\n"))


def get_restore(stage):
    src = choose("Select GameCareer-1437.tar.gpg or a GameCareer .db backup")
    if src.suffix == ".gpg":
        if not shutil.which("gpg"):
            raise RuntimeError(
                "GnuPG is needed for this backup. Install gnupg with Homebrew and retry."
            )
        key = choose("Select your separate recovery key text file")
        return restore_archive(src, key, stage)
    return snapshot(src, stage / "career.db")


def confirm():
    print(
        "Restore replaces the installed vacancies, profiles, applications, analyses and diagnostics.\n"
        "Existing side files will be kept. The service will stop and a verified safety backup will be made."
    )
    return (
        input("Type RESTORE to continue, or press Return to cancel: ").strip()
        == "RESTORE"
    )


def copy_code(src, dest):
    # Copy only runtime inputs, including when launched from a developer checkout.
    for section, patterns in {
        "backend": (
            "*.py",
            "alembic.ini",
            "requirements.txt",
            "registry.csv",
            "benchmark-v1.csv",
            "expansion.csv",
            "migrations/*.py",
            "migrations/*.mako",
            "migrations/versions/*.py",
        ),
        "frontend": (
            "*.tsx",
            "*.ts",
            "*.css",
            "index.html",
            "package.json",
            "package-lock.json",
            "tsconfig.json",
        ),
        "mac": ("*.py", "*.sh", "*.applescript"),
    }.items():
        for pattern in patterns:
            for item in (src / section).glob(pattern):
                out = dest / item.relative_to(src)
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, out)
    for command in src.glob("* GameCareer.command"):
        shutil.copy2(command, dest / command.name)


def build(src, dest):
    copy_code(src, dest)
    backend = dest / "backend"
    env = environment(HOME)
    env["npm_config_cache"] = str(HOME / "cache/npm")
    env["PIP_CACHE_DIR"] = str(HOME / "cache/pip")
    print("Installing isolated Python dependencies…", flush=True)
    subprocess.run(
        [sys.executable, "-m", "venv", backend / ".venv"], check=True, env=env
    )
    subprocess.run(
        [
            backend / ".venv/bin/python",
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "-q",
            "-r",
            "requirements.txt",
        ],
        cwd=backend,
        env=env,
        check=True,
    )
    print("Building the dashboard…", flush=True)
    frontend = dest / "frontend"
    subprocess.run(
        ["npm", "ci", "--include=dev", "--no-audit", "--no-fund"],
        cwd=frontend,
        env=env,
        check=True,
    )
    subprocess.run(["npm", "run", "build"], cwd=frontend, env=env, check=True)
    shutil.rmtree(frontend / "node_modules")


def ready_release(src, current):
    """Skip dependency downloads when reinstalling identical, healthy files."""
    if not current.is_symlink() or not (current / "frontend/dist/index.html").is_file():
        return False
    python = current / "backend/.venv/bin/python"
    if not os.access(python, os.X_OK):
        return False
    with tempfile.TemporaryDirectory(dir=current.parent) as tmp:
        staged = Path(tmp)
        copy_code(src, staged)
        for item in staged.rglob("*"):
            installed = current / item.relative_to(staged)
            if item.is_file() and (
                not installed.is_file() or installed.read_bytes() != item.read_bytes()
            ):
                return False
    return (
        subprocess.run(
            [python, "-c", "import fastapi, sqlalchemy, alembic, uvicorn, bs4, httpx"],
            check=False,
        ).returncode
        == 0
    )


def version(root):
    return (root / "backend/release.py").read_text().split('"')[1]


def update_source(dest):
    if (CODE / "repository").read_text().strip() != REPO:
        raise ValueError("Unexpected repository configuration. Update cancelled.")
    print("Checking GameCareer main on GitHub…", flush=True)
    subprocess.run(
        [
            "git",
            "clone",
            "--depth",
            "1",
            "--single-branch",
            "--branch",
            "main",
            REPO,
            dest,
        ],
        check=True,
        env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
    )
    remote = subprocess.check_output(
        ["git", "remote", "get-url", "origin"], cwd=dest, text=True
    ).strip()
    if remote != REPO or not (dest / "mac/manage.py").is_file():
        raise ValueError("Unsupported update source.")
    current = version(CODE / "current")
    latest = version(dest)
    if tuple(map(int, latest.split("."))) < tuple(map(int, current.split("."))):
        raise ValueError("This update would downgrade GameCareer.")
    print("Installed", current, "→ available", latest)


def commit_database(conn, src):
    with contextlib.closing(read_db(src)) as staged:
        expected = validate(staged)
        staged.backup(conn)
        if validate(conn) != expected:
            raise ValueError("Vacancy count changed during installation.")


def deploy(root, home, stage, current, restore=False):
    """Caller holds manager lock. Refuse busy SQLite files and stage every migration."""
    live = home / "career.db"
    previous = current.resolve() if current.is_symlink() else None
    was_running = running(home)
    if restore and live.exists() and not confirm():
        print("Cancelled. Existing data is unchanged.")
        return False
    replace = False
    if was_running:
        stop(home)
    old = None
    switched = False
    try:
        with exclusive(home / "career.db.lock"), contextlib.ExitStack() as stack:
            conn = None
            if live.exists():
                conn = stack.enter_context(
                    contextlib.closing(sqlite3.connect(live, timeout=3))
                )
                conn.execute("PRAGMA locking_mode=EXCLUSIVE")
                conn.execute("BEGIN EXCLUSIVE")
                conn.commit()
                validate(conn)
                old = (
                    home
                    / "backups"
                    / ("before-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".db")
                )
                with old.open("xb"), contextlib.closing(sqlite3.connect(old)) as dst:
                    conn.backup(dst)
                    validate(dst)
                print("Verified safety copy:", old)
                if not restore:
                    snapshot(old, stage / "career.db")
            migrate(root, stage)
            # A reinstall without migrations must never write the populated database.
            upgrade = (
                old
                and not restore
                and schema_version(old) != schema_version(stage / "career.db")
            )
            if upgrade:
                print(
                    "The new version needs a database migration. The verified backup above keeps your original data."
                )
                if (
                    input(
                        "Apply this migration to the installed database? [y/N] "
                    ).lower()
                    != "y"
                ):
                    raise RuntimeError(
                        "Migration cancelled. Existing data is unchanged."
                    )
            replace = restore or upgrade
            try:
                if conn and replace:
                    commit_database(conn, stage / "career.db")
                elif not conn:
                    snapshot(stage / "career.db", live)
                if previous != root.resolve():
                    switch(current, root)
                    switched = True
                for extra in ("preferences.json", "reports/baseline25.db"):
                    if (stage / extra).exists() and not (home / extra).exists():
                        shutil.copyfile(stage / extra, home / extra)
            except BaseException:
                if old and replace:
                    commit_database(conn, old)
                if switched and previous:
                    switch(current, previous)
                raise
    except BaseException:
        if was_running and previous:
            start(previous, home)
        raise
    if was_running:
        try:
            start(root, home)
        except Exception:
            if previous and old and not running(home):
                if replace:
                    with contextlib.closing(sqlite3.connect(live)) as conn:
                        commit_database(conn, old)
                switch(current, previous)
                start(previous, home)
            raise
    return True


def install_app(root):
    if APP.exists():
        if not (CODE / "launcher-installed").exists():
            raise RuntimeError(
                "An unmanaged GameCareer.app exists. Move it aside first."
            )
        return
    with tempfile.TemporaryDirectory(dir=CODE) as tmp:
        bundle = Path(tmp) / "GameCareer.app"
        subprocess.run(
            ["/usr/bin/osacompile", "-o", bundle, root / "mac/launcher.applescript"],
            check=True,
        )
        bundle.rename(APP)
        (CODE / "launcher-installed").touch()


def manage(action):
    current = CODE / "current"
    if action != "install" and not current.is_symlink():
        raise RuntimeError("Run Install GameCareer.command first.")
    if action == "launch":
        url = start(current.resolve(), HOME)
        subprocess.run(["/usr/bin/open", url], check=True)
        return
    if action == "stop":
        stop(HOME)
        print("GameCareer is stopped.")
        return
    if action == "backup":
        backup(HOME)
        subprocess.run(["/usr/bin/open", HOME / "backups"], check=True)
        return
    if action not in ("install", "update", "restore"):
        raise ValueError("Unknown operation")
    CODE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        stage = Path(tmp)
        initialize(stage)
        restore = action == "restore"
        if action == "install" and not (HOME / "career.db").exists():
            legacy = ROOT / "backend/career.db"
            if legacy.exists():
                print("Found previous database at", legacy)
                if input("Copy this database into GameCareer? [Y/n] ").lower() != "n":
                    snapshot(legacy, stage / "career.db")
            if not (stage / "career.db").exists():
                restore = (
                    input(
                        "Restore an encrypted backup or choose an existing database? [y/N] "
                    ).lower()
                    == "y"
                )
        if restore:
            print("Selected backup contains", get_restore(stage), "vacancies.")
        if action == "restore":
            root = current.resolve()
        else:
            src = ROOT
            if action == "update":
                src = stage / "source"
                update_source(src)
            if current.is_symlink() and tuple(
                map(int, version(src).split("."))
            ) < tuple(map(int, version(current).split("."))):
                raise ValueError(
                    "An older installer cannot replace the current version."
                )
            if ready_release(src, current):
                root = current.resolve()
                print("Installed files are current. Reusing the existing build.")
            else:
                root = Path(tempfile.mkdtemp(prefix="release-", dir=CODE))
                try:
                    build(src, root)
                except BaseException:
                    shutil.rmtree(root)
                    raise
            install_app(root)
        print("Checking GameCareer", version(root), "and the database…", flush=True)
        try:
            if not deploy(root, HOME, stage, current, restore):
                return
        except BaseException:
            if (stage / "logs/service.log").exists():
                shutil.copyfile(
                    stage / "logs/service.log", HOME / "logs/startup-check.log"
                )
            raise
        (CODE / "repository").write_text(REPO)
        if action != "restore":
            print(
                "For backups, updates and shutdown, keep the downloaded folder of commands."
            )
        print("GameCareer", version(root), "is ready in", APP)
        print(
            "Look in Finder → Go → Home → Applications. This is your personal Applications folder."
        )
        if input("Reveal GameCareer.app in Finder? [y/N] ").strip().lower() == "y":
            subprocess.run(["/usr/bin/open", "-R", str(APP)], check=True)
        if input("Open GameCareer in the browser? [Y/n] ").lower() != "n":
            manage("launch")


if __name__ == "__main__":
    os.umask(0o077)
    initialize(HOME)
    try:
        with exclusive(HOME / "manager.lock"):
            manage(sys.argv[1])
    except Exception as exc:  # noqa: BLE001
        with (HOME / "logs/manager.log").open("a") as log:
            print(datetime.now(), file=log)
            traceback.print_exc(file=log)
        sys.exit(f"GameCareer: {exc}\nSee {HOME}/logs for details.")
