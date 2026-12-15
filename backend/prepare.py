"""Idempotent seed upgrades. Never replace custom monitoring choices."""

from urllib.parse import urlsplit

from sqlalchemy import select

from geo import classify
from leads import merge, read
from models import Employer, Session, Vacancy
from registry import load

EXTRA = {
    "Panic Button": ("greenhouse", "panicbutton"),
    "People Can Fly": ("smartrecruiters", "PeopleCanFly"),
    "MachineGames": ("myworkdayjobs", "xboxgaming"),
    "Embark Studios": ("teamtailor", "careers.embark-studios.com"),
    "IO Interactive": ("teamtailor", "apply.ioi.dk"),
    "Jagex": ("workable", "jagex-limited"),
}
CAREERS = {
    "Panic Button": "https://panicbuttongames.com/careers/",
    "People Can Fly": "https://careers.smartrecruiters.com/PeopleCanFly",
    "MachineGames": "https://www.machinegames.com/careers",
    "Nixxes Software": "https://www.nixxes.com/jobs/",
    "GlobalStep": "https://globalstep.com/careers/",
}
GENERIC = {
    "Nixxes Software",
    "GlobalStep",
    "Hello Games",
    "Facepunch Studios",
    "Gaijin Entertainment",
    "Firaxis Games",
}
PARENTS = {
    "Housemarque": "Sony Interactive Entertainment",
    "Insomniac Games": "Sony Interactive Entertainment",
    "Naughty Dog": "Sony Interactive Entertainment",
    "Haven Studios": "Sony Interactive Entertainment",
    "SYBO": "Miniclip",
    "Bend Studio": "Sony Interactive Entertainment",
    "Polyphony Digital": "Sony Interactive Entertainment",
    "Wizards of the Coast": "Hasbro",
    "Mojang Studios": "Microsoft",
    "Obsidian Entertainment": "Microsoft",
    "BioWare": "Electronic Arts",
    "DICE": "Electronic Arts",
    "Respawn Entertainment": "Electronic Arts",
    "Peak": "Zynga",
    "Gram Games": "Zynga",
}


def prepare(db):
    load(db, "registry.csv", seed=True)
    initial = {r["name"] for r in read("registry.csv")}
    merge(db, read("expansion.csv"))
    records = {e.name: e for e in db.scalars(select(Employer))}
    for name in initial:
        e = records[name]
        if name in CAREERS and not e.careers:
            e.careers = CAREERS[name]
            e.source_url = e.careers
        if not e.source and name in GENERIC and e.careers:
            e.source, e.identifier = "generic", e.careers
        if not e.source_url:
            e.source_url = e.careers or e.website
        if not e.parent:
            e.parent = PARENTS.get(name)
        if not e.business:
            mixed = (e.industries or "").startswith("Mixed")
            e.business = (
                "unclassified"
                if mixed
                else "technology"
                if e.industries == "Game technology"
                else "video_games"
                if e.industries in ("PC and console", "Mobile", "Browser", "Publishing")
                else "unclassified"
            )
            e.decision = "pending" if mixed else None
            e.rationale = (
                "Registry industry tag: "
                + (e.industries or "unclassified")
                + ". Review business scope before approval."
                if mixed
                else "Curated Phase 1.5 industry category"
            )
            if e.enabled and e.business == "unclassified" and not mixed:
                e.business = "technology"
        if not e.source and name in EXTRA:
            e.source, e.identifier = EXTRA[name]
            if e.source in ("myworkdayjobs", "smartrecruiters"):
                e.verification = "unsupported"
                e.outcome = "unsupported"
                e.error = "No permitted connector configured"

        if (
            e.source == "teamtailor"
            and e.name == "Madbox"
            and e.identifier == "madbox"
            and e.careers == "https://careers.madbox.io/"
        ):
            e.identifier = "careers.madbox.io"
        if e.source == "teamtailor" and not e.identifier and e.careers:
            e.identifier = urlsplit(e.careers).hostname
        if e.verification == "unsupported" and e.source in (
            "teamtailor",
            "workable",
            "recruitee",
        ):
            e.verification = "lead"
            e.error = e.outcome = None
    for v in db.scalars(select(Vacancy)):
        v.geography, v.evidence = classify(v.location or "", v.description or "")


if __name__ == "__main__":
    with Session.begin() as db:
        prepare(db)
