import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy import Column as C
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()


def database_url():
    home = os.getenv("GAMECAREER_HOME")
    if home:
        return "sqlite:///" + str(Path(home).expanduser().resolve() / "career.db")
    return os.getenv("DATABASE_URL", "sqlite:///career.db")


engine = create_engine(database_url())
Session = sessionmaker(engine)


@event.listens_for(engine, "connect")
def configure(conn, _):
    conn.execute("PRAGMA foreign_keys=ON")


def now():
    return datetime.now(UTC).replace(tzinfo=None)


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def pk():
    return C(Integer, primary_key=True)


def fk(table):
    return C(Integer, ForeignKey(table + ".id"), nullable=False)


def count():
    return C(Integer, default=0)


class Employer(Base):
    __tablename__ = "employers"
    id = pk()
    name = C(String, unique=True, nullable=False)
    source_url = C(String)
    parent = C(String)
    business = C(String)
    decision = C(String)
    rationale = C(String)
    attempted_at = C(DateTime)
    failures = count()
    website = C(String)
    careers = C(String)
    industries = C(String)
    headquarters = C(String)
    regions = C(String)
    source = C(String)
    identifier = C(String)
    discovery = C(String)
    verification = C(String, default="lead")
    enabled = C(Boolean, default=False)
    created = C(DateTime, default=now)
    checked = C(DateTime)
    verified_at = C(DateTime)
    outcome = C(String)
    last_count = C(Integer)
    success = C(DateTime)
    error = C(String)


class Vacancy(Base):
    __tablename__ = "vacancies"
    __table_args__ = (
        UniqueConstraint("employer_id", "source", "external_id"),
        UniqueConstraint("employer_id", "canonical"),
    )
    id = pk()
    employer_id = fk("employers")
    source = C(String)
    external_id = C(String)
    title = C(String)
    original = C(String)
    description = C(String)
    location = C(String)
    employment = C(String)
    department = C(String)
    url = C(String)
    canonical = C(String)
    apply = C(String)
    salary = C(JSON)
    currency = C(String)
    published = C(DateTime)
    raw = C(JSON)
    discovered = C(DateTime)
    seen = C(DateTime)
    verified = C(DateTime)
    missing_since = C(DateTime)
    status = C(String, default="unverified")
    content_hash = C(String)
    geography = C(String)
    correction = C(JSON)
    evidence = C(JSON)


class Run(Base):
    __tablename__ = "runs"
    id = pk()
    started = C(DateTime, default=now)
    finished = C(DateTime)
    status = C(String, default="running")
    requests = count()
    responses_ok = count()
    unchanged = count()
    closed = count()
    unique_count = count()
    prevented = count()
    duration_ms = count()
    attempted = count()
    successful = count()
    failed = count()
    retrieved = count()
    new = count()
    updated = count()
    duplicates = count()
    potential = count()
    errors = C(JSON, default=list)


class Result(Base):
    __tablename__ = "results"
    id = pk()
    employer_id = fk("employers")
    run_id = fk("runs")
    source = C(String)
    http = C(Integer)
    complete = C(Boolean)
    milliseconds = C(Integer)
    retrieved = count()
    status = C(String)
    error = C(String)


class Profile(Base):
    __tablename__ = "profiles"
    id = pk()
    name = C(String)
    preferences = C(JSON)
    summary = C(String)
    experience = C(JSON)
    achievements = C(JSON)
    skills = C(JSON)
    languages = C(JSON)
    industries = C(JSON)
    exclusions = C(JSON)
    functions = C(JSON)
    geography = C(JSON)
    seniority = C(JSON)
    version = C(Integer)
    content_hash = C(String)


@event.listens_for(Profile, "before_insert")
@event.listens_for(Profile, "before_update")
def version_profile(mapper, connection, profile):
    h = digest(
        {
            c.name: getattr(profile, c.name)
            for c in mapper.columns
            if c.name not in ("id", "version", "content_hash")
            and (c.name != "preferences" or profile.preferences is not None)
        }
    )
    if h != profile.content_hash:
        profile.version = (profile.version or 0) + 1
        profile.content_hash = h
        if profile.id:
            connection.execute(
                Analysis.__table__.update()
                .where(Analysis.profile_id == profile.id)
                .values(stale=True)
            )


class Application(Base):
    __tablename__ = "applications"
    id = pk()
    vacancy_id = fk("vacancies")
    status = C(String, default="Not reviewed", nullable=False)
    applied = C(Date)
    url = C(String)
    cv = C(String)
    notes = C(String)
    follow_up = C(Date)
    __table_args__ = (
        CheckConstraint(
            "status in ('Not reviewed','Interested','Saved','Applied','Interview','Rejected','Offer','Withdrawn','Not interested')"
        ),
    )


class Batch(Base):
    __tablename__ = "batches"
    id = C(String, primary_key=True)
    profile_id = fk("profiles")
    profile_hash = C(String)
    vacancy_hashes = C(JSON)
    schema_version = C(String)
    exported = C(DateTime, default=now)


class Analysis(Base):
    __tablename__ = "analyses"
    id = pk()
    batch_id = C(String, ForeignKey("batches.id"))
    vacancy_id = fk("vacancies")
    profile_id = fk("profiles")
    vacancy_hash = C(String)
    profile_hash = C(String)
    kind = C(String)
    schema_version = C(String)
    score = C(Integer)
    eligibility = C(String)
    evidence = C(JSON)
    strengths = C(JSON)
    gaps = C(JSON)
    recommendation = C(String)
    assessment = C(JSON)
    fingerprint = C(String, unique=True, index=True)
    created = C(DateTime, default=now)
    stale = C(Boolean, default=False)


def invalidate_schema(db, current):
    db.query(Analysis).filter(Analysis.schema_version != current).update(
        {"stale": True}
    )


class SourceCheck(Base):
    __tablename__ = "source_checks"
    id = pk()
    employer_id = fk("employers")
    stamp = C(DateTime, default=now)
    details = C(JSON)


class Review(Base):
    __tablename__ = "reviews"
    id = pk()
    employer_id = fk("employers")
    vacancy_id = C(Integer, ForeignKey("vacancies.id"))
    classification = C(String)
    decision = C(String)
    reason = C(String)
    evidence = C(String)
    stamp = C(DateTime, default=now)


class Observation(Base):
    """Append-only manual evidence, independent of ATS refreshes."""

    __tablename__ = "observations"
    id = pk()
    vacancy_id = fk("vacancies")
    url = C(String)
    description = C(String)
    verified = C(Boolean)
    details = C(JSON)
    stamp = C(DateTime, default=now)


class Revision(Base):
    __tablename__ = "revisions"
    id = pk()
    vacancy_id = fk("vacancies")
    original = C(String)
    raw = C(JSON)
    content_hash = C(String)
    stamp = C(DateTime, default=now)


class ProfileHistory(Base):
    __tablename__ = "profile_history"
    id = pk()
    profile_id = fk("profiles")
    version = C(Integer)
    content_hash = C(String)
    snapshot = C(JSON)
    stamp = C(DateTime, default=now)
