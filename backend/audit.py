"""Offline, read-only comparisons with the pre-phase SQLite snapshot."""

import argparse
import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

from batches import current, excluded
from fit import LEVELS, assess, fit
from geo import classify
from intake import APPLIED
from leads import normalized
from models import (
    Analysis,
    Application,
    Employer,
    Observation,
    Profile,
    Result,
    Run,
    Session,
    Vacancy,
    now,
)
from overview import PATTERNS, category
from priority import priority


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, default=str, indent=2) + "\n")


def benchmark(db):
    employers = {normalized(e.name): e for e in db.query(Employer)}
    rows = []
    with open("benchmark-v1.csv") as f:
        for row in csv.DictReader(f):
            e = employers.get(normalized(row["employer"]))
            hit = None
            if e:
                for v in db.query(Vacancy).filter_by(employer_id=e.id):
                    if (
                        v.status == "open"
                        and not v.source.startswith("manual:")
                        and normalized(v.title) == normalized(row["title"])
                        and (not row["official_url"] or row["official_url"] == v.url)
                    ):
                        hit = v
                        break
            area, proof = classify(row["location"], "")
            rows.append(
                dict(
                    **row,
                    registry=bool(e),
                    supported=row["source"] == "lever",
                    automatic_id=hit.id if hit else None,
                    professional=fit(row["title"], ""),
                    area=area,
                    evidence=proof,
                )
            )
    counts = Counter(x["availability"] for x in rows)
    found = sum(
        x["automatic_id"] is not None and x["availability"] == "open" for x in rows
    )
    return {
        "version": 1,
        "observed": "2026-12-15 UTC",
        "scope": "Exact normalized title and employer, including unsupported sources. Public apply action on employer or named employer board.",
        "brands_confirmed": sum(r["identity"] == "brand confirmed" for r in rows),
        "counts": {
            k: counts[k] for k in ["open", "expired", "unverified", "inaccessible"]
        },
        "discovered": found,
        "recall": found / counts["open"] if counts["open"] else None,
        "cases": rows,
    }


def baseline(path, out):
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as old:
        old.row_factory = sqlite3.Row
        original = {
            t: old.execute("select count(*) from " + t).fetchone()[0]
            for t in (
                "employers",
                "vacancies",
                "profiles",
                "applications",
                "analyses",
                "runs",
                "source_checks",
                "results",
            )
        }
        ids = {r[0] for r in old.execute("select id from employers")}
        jobs = {}
        changes = Counter()
        levels = Counter()
        with (out / "classification.jsonl").open("w") as log:
            for r in old.execute(
                "select id,title,location,description,geography,employment,source,discovered,original from vacancies order by id"
            ):
                v = SimpleNamespace(**dict(r), correction=None)
                a = assess(v)
                target = category(v.title) in list(PATTERNS)[:14]
                if target:
                    changes[(v.geography or "unknown") + " → " + a["area"]] += 1
                levels[("target" if target else "other") + " / " + a["level"]] += 1
                jobs[v.id] = (v.discovered, v.original)
                log.write(
                    json.dumps(
                        dict(
                            id=v.id,
                            title=v.title,
                            location=v.location,
                            employment=v.employment,
                            source=v.source,
                            target=target,
                            legacy=v.geography,
                            **a,
                        ),
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        save(
            out / "baseline.json",
            {
                "counts": original,
                "integrity": old.execute("pragma integrity_check").fetchone()[0],
                "target_changes": changes,
                "levels": levels,
            },
        )
    return jobs, ids


METRICS = [
    "registry",
    "verified_sources",
    "ever_verified",
    "enabled",
    "refreshed",
    "raw",
    "failed",
    "skipped",
    "unique",
    "automatic",
    "manual",
    "manual_observations",
    "new_employers",
    "new_specific",
    "new_relevant",
    "new_automatic",
    "relevant_remote_unconfirmed",
    "relevant_unknown",
    "relevant_restricted",
    "direct",
    "transferable",
    "transition",
    "open",
    "general_invitation",
    "specific_listing",
    "fresh_specific",
    "potentially_closed",
    "closed",
    "refreshed_open",
    "historical_open",
    "unverified",
    "relevant",
    "worldwide",
    "kazakhstan",
    "conditional",
    "remote_unconfirmed",
    "unknown",
    "relevant_explicit",
    "relevant_conditional",
    "new_relevant_explicit",
    "saved",
    "applied",
    "awaiting",
    "assessments",
]


def effectiveness(db, old, known):
    run = db.query(Run).filter(Run.finished.isnot(None)).order_by(Run.id.desc()).first()
    checks = (
        {c.employer_id: c for c in db.query(Result).filter_by(run_id=run.id)}
        if run
        else {}
    )
    apps = {a.vacancy_id: a for a in db.query(Application).order_by(Application.id)}
    blocked = excluded(db)
    profiles = {p.id: p for p in db.query(Profile)}
    answers = defaultdict(list)
    for a in db.query(Analysis).filter_by(kind="manual"):
        answers[a.vacancy_id].append(a)
    manual = Counter(o.vacancy_id for o in db.query(Observation))
    groups = defaultdict(lambda: Counter(dict.fromkeys(METRICS, 0)))
    ranking = []
    eligible = []
    ids = set()
    changed = 0
    revised = 0
    by_employer = defaultdict(list)
    for v in db.query(Vacancy):
        ids.add(v.id)
        if v.id in old:
            changed += str(v.discovered) != old[v.id][0]
            revised += v.original != old[v.id][1]
        by_employer[v.employer_id].append((v, assess(v)))
    for e in db.query(Employer):
        jobs = by_employer[e.id]
        score = priority(
            e,
            any(a["level"] in LEVELS[:2] for v, a in jobs),
            any(
                re.search("remote|удал", v.location or "", re.IGNORECASE)
                for v, a in jobs
            )
            or bool(
                re.search("worldwide|international", e.regions or "", re.IGNORECASE)
            ),
        )
        ranking.append(score)
        check = checks.get(e.id)
        refreshed = bool(check and check.status == "success")

        def add(src, segment=score["segment"], name=e.name, **metrics):
            for key in (
                "total",
                "source/" + src,
                "segment/" + segment,
                "employer/" + name,
            ):
                groups[key].update(metrics)

        add(
            e.source or "unassigned",
            registry=1,
            verified_sources=int(e.verification == "connected"),
            ever_verified=int(bool(e.verified_at)),
            enabled=int(bool(e.enabled)),
            refreshed=int(refreshed),
            raw=check.retrieved if refreshed else 0,
            failed=int(bool(check and check.status == "failed")),
            skipped=int(bool(check and check.status == "skipped")),
            new_employers=int(e.id not in known),
        )
        for v, a in jobs:
            auto = not v.source.startswith("manual:")
            src = v.source.split(":")[0] if auto else v.source
            app = apps.get(v.id)
            applied = bool(app and (app.applied or app.status in APPLIED))
            new = auto and v.id not in old and v.id not in blocked and not manual[v.id]
            add(
                src,
                unique=1,
                automatic=int(auto),
                manual=int(not auto),
                manual_observations=manual[v.id],
                potentially_closed=int(v.status == "potentially closed"),
                closed=int(v.status == "closed"),
                new_automatic=int(new),
                unverified=int(v.status == "unverified"),
                saved=int(bool(app and app.status == "Saved")),
                applied=int(applied),
                assessments=len(answers[v.id]),
                awaiting=int(
                    v.status in ("open", "unverified")
                    and v.id not in blocked
                    and not any(
                        current(x, profiles[x.profile_id], v) for x in answers[v.id]
                    )
                ),
            )
            if v.status != "open":
                continue
            fresh = bool(
                refreshed
                and check.source == v.source
                and v.seen
                and run.started <= v.seen <= run.finished
                and now() - v.seen <= timedelta(hours=48)
            )
            invitation = bool(
                re.search(
                    r"general (?:application|opportunit)|open application|future opportunit|talent (?:pool|network|community)|spontaneous application|general interest|speculative application",
                    v.title,
                    re.IGNORECASE,
                )
            )
            relevant = not invitation and a["level"] in LEVELS[:3]
            explicit = a["area"] in ("worldwide", "kazakhstan")
            useful = (
                relevant
                and explicit
                and v.id not in blocked
                and not a["conflict"]
                and fresh
            )
            add(
                src,
                open=1,
                general_invitation=int(invitation),
                specific_listing=int(not invitation),
                fresh_specific=int(fresh and not invitation),
                refreshed_open=int(fresh),
                historical_open=int(not fresh),
                relevant=int(relevant),
                relevant_explicit=int(relevant and explicit),
                relevant_conditional=int(relevant and a["area"] == "conditional"),
                new_relevant_explicit=int(new and useful),
                new_specific=int(new and not invitation),
                new_relevant=int(new and relevant),
                **{a["area"].replace(" ", "_"): 1},
            )
            if relevant:
                add(src, **{a["level"]: 1})
                if not explicit and a["area"] != "conditional":
                    add(src, **{"relevant_" + a["area"].replace(" ", "_"): 1})
            if useful:
                eligible.append(
                    {
                        "id": v.id,
                        "employer": e.name,
                        "title": v.title,
                        "url": v.url,
                        "level": a["level"],
                        "area": a["area"],
                        "new": bool(new),
                    }
                )
    for counts in groups.values():
        for field in ["relevant", "relevant_explicit"]:
            counts[field + "_yield"] = (
                round(counts[field] / counts["open"], 5) if counts["open"] else None
            )
        counts["useful_share"] = (
            round(counts["relevant_explicit"] / groups["total"]["relevant_explicit"], 5)
            if groups["total"]["relevant_explicit"]
            else None
        )
    return {
        "generated": now(),
        "brand_matches_in_benchmark": sum(
            x["identity"] == "brand confirmed" and x["registry"]
            for x in benchmark(db)["cases"]
        ),
        "run": run.id if run else None,
        "legal_identities_verified": None,
        "lost_ids": len(old.keys() - ids),
        "changed_discovery": changed,
        "revised_originals": revised,
        "shortlist": eligible,
        "groups": dict(groups),
    }, sorted(ranking, key=lambda r: (-r["score"], r["name"]))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--baseline", type=Path, default=Path("reports/baseline25.db"))
    p.add_argument("--output", type=Path, default=Path("reports/audit"))
    args = p.parse_args()
    out = args.output
    out.mkdir(exist_ok=True, parents=True)
    old, known = baseline(args.baseline, out)
    with Session() as db:
        report, ranking = effectiveness(db, old, known)
        save(out / "effectiveness.json", report)
        save(out / "priority.json", ranking)
        save(out / "benchmark.json", benchmark(db))
        with (out / "yield.csv").open("w") as f:
            writer = csv.DictWriter(f, ["group", *report["groups"]["total"]])
            writer.writeheader()
            for key, metrics in report["groups"].items():
                if not key.startswith("employer/"):
                    writer.writerow({"group": key, **metrics})
        print(report["groups"]["total"])
