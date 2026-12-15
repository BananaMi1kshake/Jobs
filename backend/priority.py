"""Monitoring tags are research priorities, never eligibility assurances."""

from connectors import ADAPTERS
from policy import eligible

GROUPS = {
    "casual and puzzle": "King|Playrix|Wooga|Dream Games|Peak|Good Job Games|Tactile Games|ZeptoLab",
    "hyper and hybrid casual": "Voodoo|Homa|Madbox|Kwalee|SayGames|Azur Games|TapNation|Rollic",
    "analytics": "AppMagic|GameAnalytics|Newzoo|Sensor Tower",
    "capital and accelerators": "BITKRAFT Ventures|Makers Fund|Griffin Gaming Partners|Play Ventures|Hiro Capital|Astana Hub|The Games Fund|Lumikai|Konvoy",
    "media and conferences": "WN Media Group|DevGAMM|Games Gathering|Game World Observer|App2Top|Steel Media|IGN",
    "distribution": "GOG|Eneba|Coda|GamePix|Poki|CrazyGames",
    "independent publishers": "Raw Fury|Hooded Horse|Devolver Digital|Fellow Traveller|tinyBuild",
    "CIS and Central Asia": "Astana Hub|MY.GAMES|Playrix|Azur Games|Nekki|DevGAMM",
    "art and co-development": "Room 8 Studio|Lakshya Digital|Sperasoft|Kevuru Games|Virtuos|Lemon Sky Studios",
    "distributed studios": "Yodo1|VRChat|Playrix|HypeTrain Digital",
    "mobile publishers": "Homa|Kwalee|Voodoo|SayGames|Azur Games|TapNation",
    "independent mobile": "Madbox|Snowprint Studios|Fingersoft|Tactile Games",
    "gaming startups": "Bloxd|Spyke Games|Bigger Games|Pragma|Heroic Labs",
}


def priority(e, commercial=False, international=False):
    tags = [k for k, names in GROUPS.items() if e.name in names.split("|")]
    segment = e.industries or "Unknown"
    focus = bool(tags) or segment in (
        "Mobile",
        "Browser",
        "External services",
        "Independent games",
        "Industry ecosystem",
        "Game technology",
        "Independent and services",
        "Publishing",
    )
    weights = {
        "focus": 4 * int(focus),
        "commercial history": 4 * int(commercial),
        "multi-country or remote evidence": 2 * int(international),
        "careers link": int(bool(e.careers)),
        "connector": 2 * int(e.source in ADAPTERS and e.source != "hh"),
        "verified": int(bool(e.verified_at)),
    }
    return {
        "name": e.name,
        "segment": tags[0] if tags else segment,
        "tags": tags + [segment],
        "score": sum(weights.values()),
        "signals": weights,
        "review": not eligible(e),
        "enabled": e.enabled,
    }
