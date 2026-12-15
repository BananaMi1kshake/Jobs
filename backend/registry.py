import csv
import re

from sqlalchemy import select

from connectors import ADAPTERS
from models import Employer

fields = [
    "name",
    "website",
    "careers",
    "industries",
    "headquarters",
    "regions",
    "source",
    "identifier",
    "discovery",
    "verification",
    "enabled",
]


def load(db, path, *, seed=False):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != fields:
            raise ValueError("Use registry.csv columns")
        for data in reader:
            data = {k: v.strip() for k, v in data.items()}
            name = data["name"]
            if (
                not name
                or data["enabled"] not in ("0", "1")
                or data["verification"]
                not in ("connected", "unsupported", "lead", "unavailable")
            ):
                raise ValueError(data)
            data["enabled"] = data["enabled"] == "1"
            if data["enabled"] and (
                data["source"] not in ADAPTERS
                or not (
                    re.fullmatch(r"[\w.-]+", data["identifier"])
                    or data["source"] == "generic"
                    and data["identifier"].startswith("https://")
                )
                or data["identifier"] in (".", "..")
            ):
                raise ValueError(name)
            employer = db.scalar(select(Employer).filter_by(name=name))
            if employer and seed:
                for field in ("careers", "industries", "website", "discovery"):
                    if not getattr(employer, field):
                        setattr(employer, field, data[field])
                if not employer.source and data["source"]:
                    employer.source = data["source"]
                    employer.identifier = data["identifier"]
                    employer.discovery = data["discovery"]
                    employer.verification = (
                        data["verification"]
                        if data["verification"] != "connected"
                        else "lead"
                    )
                    employer.outcome = employer.error = employer.checked = None
                continue
            if not employer:
                employer = Employer(name=name)
                db.add(employer)
            if (employer.source, employer.identifier) != (
                data["source"],
                data["identifier"],
            ):
                employer.success = employer.checked = employer.error = None
                employer.verified_at = employer.outcome = employer.last_count = None
            if employer.outcome:
                data["verification"] = employer.verification
            elif employer.success:
                data["verification"] = "connected"
            elif data["verification"] == "connected":
                data["verification"] = "lead"
            for k, v in data.items():
                setattr(employer, k, v)


def export(db, path):
    with open(path, "w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        for e in db.scalars(select(Employer).order_by(Employer.id)):
            writer.writerow(
                {**{k: getattr(e, k) for k in fields}, "enabled": int(e.enabled)}
            )
