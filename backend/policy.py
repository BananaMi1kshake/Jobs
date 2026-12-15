import argparse

from sqlalchemy import select

from models import Employer, Review, Session, Vacancy

CLASSES = ["video_games", "technology", "mixed", "gambling", "unclassified"]


def eligible(e):
    if e.business == "gambling" or e.decision in ("reject", "pending"):
        return False
    if (e.industries or "").lower().startswith("mixed") or e.business in (
        "mixed",
        "unclassified",
    ):
        return e.decision == "approve"
    return True


def review(db, e, category, decision, reason, evidence, vacancy=None):
    if (
        category not in CLASSES
        or decision not in ("approve", "reject", "pending")
        or not reason.strip()
        or not evidence.strip()
    ):
        raise ValueError("Classification, decision, reason and evidence required")
    if decision == "approve" and category in ("gambling", "unclassified"):
        raise ValueError("Excluded or unclassified")
    if vacancy is not None:
        v = db.get(Vacancy, vacancy)
        if not v or v.employer_id != e.id:
            raise ValueError("Wrong employer")
    else:
        e.business = category
        e.decision = decision
        e.rationale = reason
        e.enabled = (
            eligible(e) and decision == "approve" and e.verification == "connected"
        )
    db.add(
        Review(
            employer_id=e.id,
            vacancy_id=vacancy,
            classification=category,
            decision=decision,
            reason=reason,
            evidence=evidence,
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("employer")
    p.add_argument("category", choices=CLASSES)
    p.add_argument("decision", choices=["approve", "reject", "pending"])
    p.add_argument("reason")
    p.add_argument("evidence")
    p.add_argument("--vacancy", type=int)
    args = p.parse_args()
    with Session.begin() as db:
        review(
            db,
            db.scalars(select(Employer).filter_by(name=args.employer)).one(),
            args.category,
            args.decision,
            args.reason,
            args.evidence,
            args.vacancy,
        )
