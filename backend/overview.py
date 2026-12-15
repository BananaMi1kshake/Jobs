"""Mutually exclusive title buckets. No role is filtered out."""

import re
from collections import Counter, defaultdict

from sqlalchemy import select

from geo import conflict
from models import Employer, Vacancy

PATTERNS = {
    "commercial operations": r"commercial operations|revenue operations|sales operations|business operations|коммерческ\w* операц",
    "business development": r"business development|biz\s?dev|развити\w+ бизнеса|\bbdm\b",
    "studio relations": r"studio (relations|success|partnerships)",
    "developer relations": r"developer (relations|success|advoca\w+|partnerships)|devrel",
    "publisher relations": r"publisher (relations|success|partnerships)",
    "partnerships": r"partnerships?|partner (manager|success|development)|партн[её]рств",
    "game scouting": r"games? scout|publishing scout",
    "publishing": r"publishing|издательст",
    "distribution": r"distribution|дистриб",
    "licensing": r"licensing|лицензир",
    "account management": r"accounts? (manager|management|director|executive)|аккаунт",
    "customer success": r"customer success|client success",
    "gaming ecosystem": r"ecosystem|industry relations|экосистем",
    "production": r"producer|production|продюсер",
    "operations": r"operations|live[ -]?ops|операцион",
    "marketing": r"marketing|acquisition|маркет",
    "analytics": r"analyst|analytics|data scien|аналитик",
    "engineering": r"engineer|developer|programmer|разработчик|программист|инженер",
    "art": r"\bart(ist|work)?\b|animator|художник|аниматор",
}


def category(title):
    return next(
        (
            k
            for k, pattern in PATTERNS.items()
            if re.search(pattern, title, re.IGNORECASE)
        ),
        "other",
    )


def language(text):
    if re.search("[а-яё]{3}", text, re.IGNORECASE):
        return (
            "Russian (likely)"
            if re.search(
                r"\b(?:для|как|или|удаленная|вакансия|команда|работы|компании)\b",
                text,
                re.IGNORECASE,
            )
            else "Cyrillic (undetermined)"
        )
    if re.search("[ぁ-ヿ]", text):
        return "Japanese"
    if re.search("[가-힣]", text):
        return "Korean"
    if re.search("[一-龥]", text):
        return "Han"
    for label, words in [
        ("English", "the|and|with|our|your|you|will"),
        ("French", "avec|vous|nous|des|les"),
        ("German", "und|wir|du|für|mit"),
        ("Spanish", "los|las|con|para|del"),
    ]:
        if len(set(re.findall(r"\b(?:" + words + r")\b", text.lower()))) >= 3:
            return label
    return "unknown"


def overview(db):
    counts = defaultdict(Counter)
    matrix = {k: Counter() for k in [*PATTERNS, "other"]}
    for v, e in db.execute(select(Vacancy, Employer).join(Employer)):
        counts["status"][v.status] += 1
        if v.status != "open":
            continue
        role = category(v.title)
        from fit import assess

        result = assess(v)
        area, proof = result["area"], result["evidence"]
        matrix[role][area] += 1
        for group, value in {
            "employer": e.name,
            "ats": v.source.split(":")[0],
            "industry": e.industries,
            "function": role,
            "location": v.location,
            "geography": area,
            "language": language(v.description or ""),
            "publication": v.published.date().isoformat() if v.published else None,
            "discovery": v.discovered.date().isoformat(),
            "contradictory": str(conflict(proof)),
            "remote mention": str(
                bool(
                    re.search(
                        r"\bremote\b|удал[её]н",
                        (v.location or "")
                        + " "
                        + v.title
                        + " "
                        + (v.description or ""),
                        re.IGNORECASE,
                    )
                )
            ),
        }.items():
            counts[group][value or "unknown"] += 1
    return {"counts": dict(counts), "function_geography": matrix}
