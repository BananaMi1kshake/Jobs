"""Explainable candidate triage, independent of the legacy function facets."""

import re
from functools import lru_cache

from geo import classify, conflict
from overview import category

LEVELS = ["direct", "transferable", "transition", "weak", "unrelated"]
AREAS = [
    "worldwide",
    "kazakhstan",
    "conditional",
    "remote unconfirmed",
    "restricted",
    "unknown",
]
RULES = {
    "developer relations": r"devrel|developer (relations|advoca\w+|evangelist|success|partnerships)|работ\w* с разработчиками",
    "business development": r"business development|biz ?dev|\bbdm?\b|commercial (development|manager)|международн\w* экспанси\w*|развити\w+ бизнеса|коммерческ\w+ развити\w+",
    "partnerships": r"partnerships?|partner (success|development|manager)|strategic alliances|партн[её]рств\w*|работ\w* с партн[её]рами",
    "relations": r"(studio|publisher|industry|creator|influencer) (relations|success|manager)|экосистем\w*|ecosystem development",
    "account management": r"accounts? (lead|executive|manager|management|director)|client partner|(?:customer|client) success|аккаунт|работ\w* с клиентами",
    "scouting and licensing": r"games? (scout\w*|acquisition)|scout lead|publishing scout|licensing|лицензир\w*|поиск\w* игр",
    "publishing and distribution": r"publishing (manager|operations|director|lead)|game distribution|manager, distribution|дистрибуц\w*|издани\w* игр|издател\w* операц\w*",
    "commercial operations": r"(commercial|sales|business|revenue|commerce) (strategy|operations)|market expansion|выход\w* на рын\w*|коммерческ\w+ операц\w*",
}
BLOCK = r"tools & automation|treasury|legal technology|engineer|programmer|designer|artist|animator|accountant|counsel|fp&a|finance|security|qa tester|broadcast|voice over|technical producer|разработчик\b|художник"
DUTY = r"manage relationships with [^.!?]{0,38}(?:influencers|creators|publishers|studios)|oversee [^.!?]{0,20}partnership and licensing strategy|(?:manage|build|develop|own|grow|secure|negotiate|cultivate|expand|source|lead)\b.{0,55}?\b(?:business opportunities|(?:strategic |studio |platform |channel |commercial |publisher |developer )partnerships|distribution agreements|publisher relationships|partner accounts|licensing deals|sales pipeline|developer community)|(?:поиск|привлечение|развитие) (?:новых )?партн[её]ров"


def fit(title, description):
    def result(level, role, match=None, field="title"):
        return {
            "level": LEVELS[level],
            "role": role,
            "trigger": field,
            "evidence": match.group() if match else title,
        }

    def find(pattern):
        return re.search(pattern, title, re.IGNORECASE)

    if m := find(BLOCK):
        return result(4, category(title), m)
    for role, pattern in RULES.items():
        if m := find(pattern):
            return result(0, role, m)
    if m := find(
        r"external (?:development|production|producer)|publishing (?:producer|product)|developer marketing|enterprise sales|sales (?:specialist|director)|внешн\w* продюсер"
    ):
        return result(1, "publishing or sales", m)
    if m := re.search(DUTY, description or "", re.IGNORECASE):
        return result(1, "commercial responsibilities", m, "description")
    if find("analyst") and (
        m := re.search(
            r"portfolio insight and commercial modelling|game portfolio analysis|player behavior analytics",
            description or "",
            re.IGNORECASE,
        )
    ):
        return result(2, "gaming analytics", m, "description")
    if m := find(
        r"associate producer|game operations|games? (?:data )?analyst|(?:insights|product|growth|monetization|market intelligence) analyst|gaming analytics|игров\w* аналитик|аналитик игр|младш\w* продюсер|community manager|gtm strategy"
    ):
        return result(2, "production, community or analytics", m)
    if m := find(
        r"producer|production|marketing|operations|analytics|analyst|growth|publishing|продюсер|маркетинг"
    ):
        return result(3, category(title), m)
    return result(4, category(title))


@lru_cache(maxsize=5000)
def evaluate(title, location, text):
    area, evidence = classify(location, text)
    return {
        "fit": fit(title, text),
        "geography": "conditional" if area == "regional" else area,
        "evidence": evidence,
        "conflict": conflict(evidence),
    }


def assess(v):
    result = evaluate(v.title, v.location or "", v.description or "")
    c = v.correction or {}
    return {
        **result,
        "level": c.get("level", result["fit"]["level"]),
        "area": c.get("area", result["geography"]),
        "correction": c,
    }
