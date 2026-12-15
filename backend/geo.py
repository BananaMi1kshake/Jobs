"""Job-level triage. A market, office or timezone is not a residence requirement."""

import re

KZ = r"\b(?:kazakhstan|almaty|astana|казахстан\w*|алматы|астана)\b"
REGION = r"\b(?:emea|apac|cis|asia|central asia|снг|центральная азия)\b"
COUNTRY = r"\b(?:(?-i:US)|usa|u\.s\.?a?|united states|europe(?:an union)?|eu|uk|canada|germany|france|united kingdom|australia|poland|spain|india|brazil|london|california|new york|china|japan|korea|singapore|russia|россии|serbia|netherlands|sweden|malaysia|saudi arabia|portugal|ukraine|cyprus|georgia|armenia|thailand|finland|italy|ireland|israel|uae|turkey|turkiye)\b"
REMOTE = r"\bremote\b|work from home|віддалено|удал[её]н"
TIME = r"\b(?:time[- ]?zones?|utc|gmt|overlap with|часов\w* пояс\w*)\b"
WORLD = r"\bwork (?:from )?anywhere|(?:remote|work remotely)(?:\s*[-–,:(·]?\s*(?:from )?(?:anywhere|worldwide|globally))|(?:worldwide|globally|global) remote|из любой точки мира|remote from any country"
LIMIT = r"(?:do not|don.t|cannot) (?:offer|support|allow) (?:a )?(?:fully[- ])?remote|remote (?:work )?(?:is )?not (?:available|possible)|not remote|on[- ]?site only|in.office only|no remote|not worldwide|только в офисе|только в России|(?:except|excluding|not (?:hiring|available) in) Kazakhstan"
RESIDENCE = rf"(?:must (?:be )?(?:based|located|reside|live|work)|based in|willing to relocate to|eligible to work in|authori[sz]ed to work in|residing in|remote (?:only )?(?:within|in|from)|work permit in|обязательно прожива\w*)\s+(?:(?:the|in) ){{0,2}}{COUNTRY}|{COUNTRY} (?:residents only|only|work authorization|work permit)"


def has(pattern, s):
    return bool(re.search(pattern, s, re.IGNORECASE))


def without_hours(text):
    return re.sub(
        rf"{COUNTRY} (?:time[- ]?zones?|working hours|business hours)",
        "",
        text,
        flags=re.IGNORECASE,
    )


def classify(location, description):
    location = location or ""
    evidence = [location] if location else []
    kz = has(KZ, location)
    remote = has(REMOTE, location)
    world = has(WORLD, location)
    regional = has(REGION, location)
    conditional = has(TIME, location)
    if has(r"anywhere", location) and remote:
        world = True
    restricted = has(LIMIT, location) or (
        not kz
        and not has("preferred|preference", location)
        and (
            has(COUNTRY, without_hours(location))
            or has(r"\bon[- ]?site\b|hybrid|офис", location)
            or has(
                r"Seattle|San Francisco|Irvine|San Jose|Shanghai|Beijing|Vladivostok|Riyadh|Hong Kong|Tokyo|Seoul|Vancouver|Amsterdam|Baku|Los Angeles|Kuala Lumpur|San Mateo",
                location,
            )
        )
    )
    for line in re.split(r"\n|(?<=[.!?])\s+", description or ""):
        if not has(
            f"{KZ}|{REMOTE}|{TIME}|{LIMIT}|{WORLD}|contractor|residen|based in|relocate|work permit|work in|must |only|прожива|только",
            line,
        ):
            continue
        if line not in evidence:
            evidence.append(line)
        remote |= has(REMOTE, line)
        if has(
            rf"(?:based in|must (?:live|reside) in|remote (?:within|in)) (?:the )?{REGION}",
            line,
        ):
            regional = True
        conditional |= has(TIME, line) or has(
            r"(?:as (?:an? )?|international |independent )contractors?\b|contractor (?:agreement|arrangement)|работа по договору",
            line,
        )
        world |= has(WORLD, line)
        kz |= not has(
            "headquarter|company based|our team is based|we are based|our offices", line
        ) and has(
            rf"(?:reside in|based in|work from|hiring in|remote in|работа из) {KZ}",
            line,
        )
        residency_line = without_hours(line)
        restricted |= (
            has(LIMIT, line)
            or has(
                rf"must (?:live|reside|be based) in (?:the )?{COUNTRY}", residency_line
            )
            or (
                has(RESIDENCE, residency_line)
                and not has(
                    "headquarter|company based|preferred|our team is based|we are based|our offices",
                    line,
                )
            )
        )
    for key, flag in (
        ("restricted", restricted),
        ("kazakhstan", kz),
        ("conditional", conditional),
        ("regional", regional),
        ("worldwide", world),
        ("remote unconfirmed", remote),
    ):
        if flag:
            return key, evidence
    return "unknown", evidence


def conflict(evidence):
    text = " ".join(evidence)
    return has(KZ + "|" + WORLD, text) and (
        has(RESIDENCE + "|" + LIMIT, text)
        or bool(
            evidence
            and has(COUNTRY, without_hours(evidence[0]))
            and not has(KZ, evidence[0])
        )
    )
