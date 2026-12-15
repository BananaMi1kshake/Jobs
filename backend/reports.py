import csv
import json
from pathlib import Path

from sqlalchemy import func, select

from models import Employer, Result, Run, Session, Vacancy
from overview import overview


def summary(employers):
    return {
        "HTTP 503": sum(
            "503 Service Unavailable" in (e.error or "") for e in employers
        ),
        "Failed sources": sum(
            e.outcome
            in (
                "malformed",
                "network_error",
                "api_http_error",
                "source_http_error",
                "authentication_required",
                "dns",
                "interrupted",
                "http_error",
                "proxy_blocked",
                "timeout",
                "board_not_found",
                "rate_limited",
                "access_denied",
                "invalid_identifier",
                "upstream_error",
                "robots_denied",
            )
            for e in employers
        ),
        "Mixed review": sum(
            (e.industries or "").startswith("Mixed")
            and e.decision not in ("approve", "reject")
            for e in employers
        ),
        "Registered": len(employers),
        "ATS identified": sum(bool(e.source) for e in employers),
        "Verified identifiers": sum(bool(e.verified_at) for e in employers),
        "Enabled": sum(bool(e.enabled) for e in employers),
        "Connected": sum(e.verification == "connected" for e in employers),
        "Leads": sum(e.verification == "lead" for e in employers),
        "Unsupported": sum(e.verification == "unsupported" for e in employers),
        "Network blocked": sum(
            e.outcome in ("proxy_blocked", "upstream_error") for e in employers
        ),
        "Invalid / unavailable": sum(
            e.verification == "unavailable" for e in employers
        ),
        "Empty feeds": sum(e.outcome == "empty" for e in employers),
        "Active feeds": sum(e.outcome == "active" for e in employers),
        "Mixed businesses": sum(
            (e.industries or "").startswith("Mixed") for e in employers
        ),
    }


def action(e):
    if (e.industries or "").startswith("Mixed"):
        return "Review mixed activities before monitoring"
    if e.outcome in ("proxy_blocked", "upstream_error"):
        return "Check authorized network access"
    if e.outcome == "rate_limited":
        return "Wait before retrying"
    if e.outcome == "access_denied":
        return "Review public access restrictions"
    if e.verification == "unsupported":
        return "Evaluate connector"
    if e.verification == "connected":
        return "Monitor" if e.enabled else "Review for enablement"
    if not e.careers and not e.identifier:
        return "Locate official careers page"
    return "Confirm board link and verify"


def export(db, directory):
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    employers = db.scalars(select(Employer).order_by(Employer.name)).all()
    counts = dict(
        db.execute(
            select(Vacancy.employer_id, func.count())
            .filter_by(status="open")
            .group_by(Vacancy.employer_id)
        ).all()
    )
    fields = [
        "name",
        "website",
        "source_url",
        "parent",
        "created",
        "business",
        "decision",
        "rationale",
        "attempted_at",
        "failures",
        "industries",
        "careers",
        "source",
        "identifier",
        "discovery",
        "enabled",
        "verification",
        "checked",
        "verified_at",
        "success",
        "outcome",
        "last_count",
        "error",
    ]
    rows = [
        {
            **{k: getattr(e, k) for k in fields},
            "open": counts.get(e.id, 0),
            "action": action(e),
            "coverage_state": ("working" if e.last_count else "empty")
            if e.verification == "connected"
            else "unsupported"
            if e.verification == "unsupported"
            else "previously verified"
            if e.verified_at
            else "unverified source"
            if e.careers or e.source
            else "unverified lead",
        }
        for e in employers
    ]
    groups = {}
    for k in ["source", "industries"]:
        groups[k] = {
            label: summary(
                [e for e in employers if (getattr(e, k) or "unknown") == label]
            )
            for label in sorted({getattr(e, k) or "unknown" for e in employers})
        }
    with (path / "coverage.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fields + ["open", "action", "coverage_state"])
        writer.writeheader()
        writer.writerows(rows)
    with (path / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, ["group", "value", *summary(employers)])
        writer.writeheader()
        for group, labels in groups.items():
            for value, metrics in labels.items():
                writer.writerow({"group": group, "value": value, **metrics})
    data = {"summary": summary(employers), "groups": groups, "employers": rows}
    (path / "coverage.json").write_text(json.dumps(data, default=str, indent=2))
    runs = {
        table.__tablename__: [
            dict(row) for row in db.execute(select(table.__table__)).mappings()
        ]
        for table in [Run, Result]
    }
    (path / "diagnostics.json").write_text(json.dumps(runs, default=str, indent=2))
    analysis = overview(db)
    (path / "overview.json").write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2)
    )
    with (path / "overview.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["dimension", "value", "count"])
        for group, items in analysis["counts"].items():
            writer.writerows((group, k, n) for k, n in items.items())
    geo = [
        "worldwide",
        "kazakhstan",
        "regional",
        "conditional",
        "remote unconfirmed",
        "restricted",
        "unknown",
    ]
    with (path / "roles.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["function", "count", *geo])
        for category, totals in analysis["function_geography"].items():
            writer.writerow(
                [category, sum(totals.values()), *(totals.get(k, 0) for k in geo)]
            )
    latest = db.scalar(
        select(Run).where(Run.finished.is_not(None)).order_by(Run.id.desc())
    )
    results = (
        []
        if not latest
        else list(db.scalars(select(Result).filter_by(run_id=latest.id)))
    )
    source_stats = []
    for name, metrics in groups["source"].items():
        checks = [r for r in results if r.source.split(":")[0] == name]
        succeeded = sum(r.status == "success" for r in checks)
        source_stats.append(
            {
                "system": name,
                "registered": metrics["Registered"],
                "verified_ever": metrics["Verified identifiers"],
                "connected": metrics["Connected"],
                "enabled": metrics["Enabled"],
                "open": analysis["counts"].get("ats", {}).get(name, 0),
                "attempted": len(checks),
                "successes": succeeded,
                "rate": succeeded / len(checks) if checks else None,
            }
        )
    (path / "systems.json").write_text(json.dumps(source_stats, indent=2))
    if source_stats:
        with (path / "systems.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, source_stats[0].keys())
            writer.writeheader()
            writer.writerows(source_stats)
    return data["summary"]


if __name__ == "__main__":
    with Session() as db:
        print(export(db, "reports"))
