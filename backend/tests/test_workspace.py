import pytest

from fit import fit
from geo import classify


@pytest.mark.parametrize(
    "loc,text,want",
    [
        ("Remote", "deliver measurable outcomes", "remote unconfirmed"),
        ("Perm · Almaty · CIS · remote", "deliver outcomes", "kazakhstan"),
        (
            "Remote",
            "Our headquarters are based in the United States.",
            "remote unconfirmed",
        ),
        ("Remote", "Must overlap with US time zones", "conditional"),
        ("Remote", "Must live in the US and overlap with UTC+3", "restricted"),
        ("Remote · anywhere", "Except Kazakhstan", "restricted"),
        ("Remote · anywhere", "", "worldwide"),
        ("Shanghai, China", "Our APAC market", "restricted"),
        ("Удалённо", "Работа из Казахстана", "kazakhstan"),
        (
            "Remote",
            "Based in or willing to relocate to Beijing, China; eligible to work in China",
            "restricted",
        ),
    ],
)
def test_triage(loc, text, want):
    assert classify(loc, text)[0] == want


@pytest.mark.parametrize(
    "title,text,level",
    [
        ("Developer Evangelist - Community", "", "direct"),
        ("Senior Game Scout", "", "direct"),
        ("Менеджер по развитию бизнеса", "", "direct"),
        ("Менеджер", "Привлечение новых партнёров", "transferable"),
        ("Software Engineer, Partnerships", "", "unrelated"),
        ("Associate Producer", "", "transition"),
        ("Marketing Artist", "", "unrelated"),
        ("Assistant", "Develop strategic partnerships", "transferable"),
    ],
)
def test_professional(title, text, level):
    assert fit(title, text)["level"] == level


@pytest.mark.parametrize(
    "text,want",
    [
        ("We do not offer a fully-remote working option.", "restricted"),
        ("Remote within US time zones", "conditional"),
        ("We are based in Spain.", "remote unconfirmed"),
        ("You must reside in the CIS region.", "regional"),
        ("US only", "restricted"),
    ],
)
def test_location_constraints(text, want):
    assert classify("Remote", text) == (want, ["Remote", text])


def test_timezones_not_residency():
    assert classify("Remote US time zones", "")[0] == "conditional"
    assert (
        classify("Remote", "Our headquarters are based in Kazakhstan.")[0]
        == "remote unconfirmed"
    )


@pytest.mark.parametrize(
    "title,duty,level",
    [
        (
            "Influencer Marketing Coordinator",
            "Manage relationships with top influencers",
            "transferable",
        ),
        (
            "Senior Data Analyst",
            "Portfolio insight and commercial modelling",
            "transition",
        ),
        (
            "Head of Music",
            "Oversee our partnership and licensing strategy",
            "transferable",
        ),
        ("Director, Tools & Automation, Creator Relations", "", "unrelated"),
    ],
)
def test_sample_reviews(title, duty, level):
    assert fit(title, duty)["level"] == level
