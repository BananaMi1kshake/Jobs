"""Serialize dashboard edits, CLI collection and launcher maintenance per database."""

import fcntl
from pathlib import Path


class Busy(RuntimeError):
    pass


def writer(session):
    with session() as db:
        path = Path(db.get_bind().url.database or "career.db").resolve()
    lock = open(str(path) + ".lock", "a")  # noqa: SIM115 - ownership passes to the worker
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        lock.close()
        raise Busy(
            "Another operation is writing to GameCareer. Wait for it to finish."
        ) from exc
    return lock
