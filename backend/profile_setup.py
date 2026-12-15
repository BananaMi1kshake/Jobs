"""Create the initial profile or explicitly apply edited local preferences."""

import sys
from pathlib import Path

from sqlalchemy import select

from exchange import Candidate
from models import Profile, Session


def save(name, path):
    data = Candidate.model_validate_json(Path(path).read_text())
    with Session.begin() as db:
        p = db.scalar(select(Profile).filter_by(name=name))
        if not p:
            p = Profile(name=name)
            db.add(p)
        for k, v in data.model_dump().items():
            setattr(p, k, v)
        db.flush()
        print(p.name, p.version)


if __name__ == "__main__":
    save(*sys.argv[1:])
