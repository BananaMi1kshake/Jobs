"""Optional Chromium integration test. Run after building frontend/dist."""

import shutil
import sqlite3
import tempfile
from pathlib import Path

import manage
from playwright.sync_api import expect, sync_playwright

# Substitute the HTTP transport only in a disposable installed copy.
STUB = """
import time, httpx
from functools import partial
from api import operations


def feed(request):
    time.sleep(1)
    return httpx.Response(200,json={"meta":{"total":1},"jobs":[{
        "id":1,"absolute_url":"https://example.org/post","title":"Synthetic Game Scout",
        "location":{"name":"Almaty"},"content":"Synthetic listing"
    }]})

operations.begin=partial(operations.begin,transport=httpx.MockTransport(feed))
"""


def check(folder):
    home = folder / "Application Support/GameCareer"
    code = folder / "release"
    manage.initialize(home)
    manage.copy_code(manage.ROOT, code)
    (code / "backend/.venv").symlink_to(
        manage.ROOT / "backend/.venv", target_is_directory=True
    )
    shutil.copytree(manage.ROOT / "frontend/dist", code / "frontend/dist")
    manage.migrate(code, home)
    with sqlite3.connect(home / "career.db") as db:
        db.execute("update employers set enabled=0")
        db.execute(
            "update employers set enabled=1 where id=(select min(id) from employers where source='greenhouse' and business='video_games')"
        )
    desktop = code / "backend/desktop.py"
    desktop.write_text("import mock_board\n" + desktop.read_text())
    (code / "backend/mock_board.py").write_text(STUB)
    url = manage.start(code, home)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page()
            page.goto(url)
            first = page.get_by_role("button", name="Start first collection")
            first.click(timeout=10000)
            expect(page.get_by_role("progressbar")).to_be_visible()
            expect(first).to_be_disabled()
            page.get_by_role("button", name="Diagnostics").click()
            expect(page.get_by_text("Run history")).to_be_visible()
            page.get_by_role("button", name="Vacancies", exact=True).click()
            expect(page.locator("tbody tr")).to_contain_text(
                "Synthetic Game Scout", timeout=10000
            )
            expect(
                page.locator("article").filter(has_text="Open vacancies").locator("b")
            ).to_have_text("1")
            expect(first).to_have_count(0)
            assert manage.start(code, home) == url
            browser.close()
    finally:
        manage.stop(home)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
