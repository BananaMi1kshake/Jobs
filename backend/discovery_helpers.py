import re

from bs4 import BeautifulSoup


def html_page(r):
    soup = BeautifulSoup(r.text, "html.parser")
    if soup.find(
        "meta",
        attrs={
            "name": re.compile("^(robots|gamecareer)$", re.IGNORECASE),
            "content": re.compile("noindex|nofollow|none", re.IGNORECASE),
        },
    ):
        raise ValueError("Robots meta opt-out")
    if not soup.title or re.search(
        "captcha|just a moment|access denied|security check",
        soup.title.get_text(),
        re.IGNORECASE,
    ):
        raise ValueError("Page unavailable or challenge")
    return soup
