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
    server = uvicorn.Server(uvicorn.Config(create_app(root / "out"), host="127.0.0.1", port=0, log_level="error",
                                           timeout_graceful_shutdown=3))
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


def count(page):
    page.get_by_role("button", name="Count patients").click()


def test_researcher_journey(site, page):
    address, expected = site
    page.goto(address)
    total = page.locator(".total strong")
    count(page)
    playwright.expect(total).to_have_text(str(expected))

    page.locator("#sentence").get_by_role("button", name="with HbA1c above 5.7").click()
    page.get_by_label("Value").fill("50")
    playwright.expect(total).to_have_count(0)
    page.get_by_role("button", name="Done").click()
    count(page)
    playwright.expect(total).to_have_text("Withheld")

    page.get_by_role("button", name="add a condition").click()
    page.get_by_role("button", name="Sex").click()
    playwright.expect(page.locator("#sentence")).to_contain_text("and who are female")
    page.get_by_role("button", name="Remove condition").click()
    playwright.expect(page.locator("#sentence")).not_to_contain_text("female")
    assert page.problems == []


def test_search_by_keyboard_and_saved_question(site, page):
    page.goto(site[0])
    page.locator("#sentence").get_by_role("button", name="with HbA1c above 5.7").click()
    page.get_by_role("combobox").fill("zzz")
    playwright.expect(page.locator(".options .none")).to_be_visible()
    page.get_by_role("combobox").fill("hba")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="At any time").click()
    page.keyboard.press("Escape")
    playwright.expect(page.locator("#sentence")).to_contain_text("with HbA1c above 5.7%?")
    page.get_by_role("button", name="Save question").click()
    page.get_by_role("button", name="Save question").click()
    page.reload()
    playwright.expect(page.locator("#library .drop")).to_have_count(1)
    page.locator("#library .open").first.click()
    playwright.expect(page.locator("#sentence")).to_contain_text("with HbA1c above 5.7%?")
    page.locator("#library .drop").click()
    playwright.expect(page.locator("#library .drop")).to_have_count(0)
    assert page.problems == []


def test_breakdown_download_and_other_pages(site, page):
    page.goto(site[0])
    count(page)
    page.get_by_role("button", name="Sex", exact=True).click()
    playwright.expect(page.locator(".more .bars li")).to_have_count(2)
    with page.expect_download() as download:
        page.get_by_role("button", name="Download question").click()
    assert json.loads(download.value.path().read_text())["start"]["name"] == "metformin"
    for name, heading in (("Data quality", "What cleaning changed"), ("Safety", "What protects patients"), ("Question log", "Question log")):
        page.get_by_role("link", name=name).click()
        playwright.expect(page.get_by_role("heading", level=1)).to_have_text(heading)
    playwright.expect(page.locator("#history tbody tr").first).to_contain_text("Broken down")
    assert page.problems == []


def test_compare_with_the_previous_answer_and_ask_again_from_the_log(site, page):
    address, expected = site
    page.goto(address)
    count(page)
    playwright.expect(page.locator(".total strong")).to_have_text(str(expected))
    playwright.expect(page.locator(".previous")).to_have_count(0)
    page.locator("#sentence").get_by_role("button", name="with HbA1c above 5.7").click()
    page.get_by_label("Value").fill("50")
    page.get_by_role("button", name="Done").click()
    count(page)
    playwright.expect(page.locator(".previous b")).to_have_text(str(expected))
    page.get_by_role("link", name="Question log").click()
    page.get_by_role("button", name="Ask again").nth(1).click()
    playwright.expect(page.locator("#sentence")).to_contain_text("with HbA1c above 5.7%")
    count(page)
    playwright.expect(page.locator(".total strong")).to_have_text(str(expected))
    playwright.expect(page.locator(".previous b")).to_have_text("Withheld")
    assert page.problems == []


def test_the_query_can_be_read_and_the_report_prints_without_buttons(site, page):
    page.goto(site[0])
    count(page)
    page.get_by_role("button", name="Show query").click()
    playwright.expect(page.locator(".query li")).to_have_count(5)
    playwright.expect(page.locator(".query")).to_contain_text(":name = 4548-4")
    page.keyboard.press("Escape")
    playwright.expect(page.locator(".query")).to_have_count(0)
    page.emulate_media(media="print")
    playwright.expect(page.locator(".report-line")).to_be_visible()
    playwright.expect(page.locator(".total strong")).to_be_visible()
    playwright.expect(page.get_by_role("button", name="Print report")).to_be_hidden()
    assert page.problems == []


def test_phone_width_does_not_scroll_sideways(site, page):
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(site[0])
    count(page)
    page.locator(".total").wait_for()
    page.locator("#sentence").get_by_role("button", name="with HbA1c above 5.7").click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
