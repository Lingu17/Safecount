"""One smoke test through a real browser: ask, get the answer, edit, get protected."""

import json
import threading
import time

import pytest
import uvicorn
from conftest import KEY, random_tables, write_folder

from clinical import pipeline
from clinical.api import create_app
from clinical.rawcheck import raw_answer

playwright = pytest.importorskip("playwright.sync_api", reason="pip install -r requirements-dev.txt")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("browser")
    (root / "key").write_bytes(KEY)
    folder = write_folder(root / "data", random_tables(5, 300))
    pipeline.build(folder, root / "out", root / "key")
    server = uvicorn.Server(uvicorn.Config(create_app(root / "out"), host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        assert thread.is_alive(), "the server stopped before it was ready"
        time.sleep(0.02)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}", raw_answer(folder)
    server.should_exit = True
    thread.join()


@pytest.fixture
def page():
    with playwright.sync_playwright() as driver:
        try:
            browser = driver.chromium.launch()
        except playwright.Error:
            browser = driver.chromium.launch(channel="msedge")
        tab = browser.new_page()
        tab.problems = []
        tab.on("console", lambda message: tab.problems.append(message.text) if message.type == "error" else None)
        tab.on("pageerror", lambda error: tab.problems.append(str(error)))
        yield tab
        browser.close()


def test_researcher_journey(site, page):
    address, expected = site
    page.goto(address)
    page.get_by_role("button", name="Count patients").click()
    total = page.locator(".total strong")
    playwright.expect(total).to_have_text(str(expected))

    page.get_by_label("Value").fill("50")
    playwright.expect(total).to_have_count(0)
    page.get_by_role("button", name="Count patients").click()
    playwright.expect(total).to_have_text("Withheld")

    page.get_by_role("button", name="Sex").click()
    playwright.expect(page.locator(".clause")).to_have_count(4)
    page.get_by_role("button", name="Remove condition 3").click()
    playwright.expect(page.locator(".clause")).to_have_count(3)

    with page.expect_download() as download:
        page.get_by_role("button", name="Reset to the research question").click()
        page.get_by_role("button", name="Count patients").click()
        page.get_by_role("button", name="Download question").click()
    assert json.loads(download.value.path().read_text())["start"]["name"] == "metformin"

    for name, heading in (("Data quality", "What cleaning changed"), ("Safety", "What protects patients"), ("Question log", "Question log")):
        page.get_by_role("link", name=name).click()
        playwright.expect(page.get_by_role("heading", level=1)).to_have_text(heading)
    playwright.expect(page.locator("#history tbody tr")).to_have_count(3)
    assert page.problems == []


def test_phone_width_does_not_scroll_sideways(site, page):
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(site[0])
    page.get_by_role("button", name="Count patients").click()
    page.locator(".total").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
