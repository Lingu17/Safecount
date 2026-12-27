"""The Datasets page in a real browser: wrong files, a real upload, switching, export, delete and recovery."""

import json

import pytest
from conftest import random_tables, write_folder
from test_browser import page, playwright, site  # noqa: F401  (shared fixtures)

from clinical.rawcheck import raw_answer


@pytest.fixture
def folder(tmp_path):
    return write_folder(tmp_path / "second", random_tables(6, 300))


def choose(page, paths):
    page.locator("#files-input").set_input_files(paths)


def test_wrong_files_are_explained_and_block_the_upload(site, page, folder, tmp_path):
    page.goto(f"{site[0]}/#datasets")
    page.get_by_label("Dataset name").fill("Wrong")
    (tmp_path / "patients.csv").write_text("Id;BIRTHDATE\n")
    choose(page, [tmp_path / "patients.csv", *(folder / f"{name}.csv" for name in ("conditions", "medications", "observations"))])
    playwright.expect(page.locator(".chosen .wrong")).to_contain_text("None of the expected columns")
    submit = page.get_by_role("button", name="Upload and process")
    playwright.expect(submit).to_be_disabled()
    choose(page, [folder / "patients.csv"])
    playwright.expect(submit).to_be_enabled()
    assert page.problems == []


def test_upload_switch_export_and_delete(site, page, folder):
    page.goto(f"{site[0]}/#datasets")
    page.get_by_label("Dataset name").fill("Second study")
    choose(page, sorted(folder.glob("*.csv")))
    page.get_by_role("button", name="Upload and process").click()
    playwright.expect(page.locator(".build .pill").first).to_have_text("Ready", timeout=30000)
    page.get_by_role("button", name="Open Second study").first.click()
    playwright.expect(page.locator("#switcher-name")).to_have_text("Second study")
    page.get_by_role("button", name="Count patients").click()
    playwright.expect(page.locator(".total strong")).to_have_text(str(raw_answer(folder)))
    with page.expect_download() as download:
        page.get_by_role("button", name="Download cohort receipt").click()
    receipt = json.loads(download.value.path().read_text(encoding="utf-8"))
    assert receipt["result"]["count"] == raw_answer(folder) and receipt["data_quality"]["dataset"] == "Second study"
    assert receipt["sql"] and "PT-" not in json.dumps(receipt) and "Avery" not in json.dumps(receipt)

    page.locator("#switcher").click()
    page.locator("#switcher-list button").first.click()
    playwright.expect(page.locator(".total strong")).to_have_count(0)
    page.get_by_role("button", name="Count patients").click()
    playwright.expect(page.locator(".total strong")).to_have_text(str(site[1]))

    page.get_by_role("link", name="Datasets").click()
    row = page.locator("#datasets")
    row.get_by_role("button", name="Delete Second study").click()
    row.get_by_role("button", name="Confirm delete Second study").click()
    playwright.expect(row.get_by_text("Second study")).to_have_count(0)
    assert page.problems == []


def test_error_banner_clears_after_the_next_success(site, page):
    page.goto(site[0])
    playwright.expect(page.locator("#trust li")).to_have_count(4)
    page.route("**/api/log*", lambda route: route.abort())
    page.get_by_role("link", name="Question log").click()
    playwright.expect(page.locator("#failure")).to_contain_text("did not respond")
    page.unroute("**/api/log*")
    page.evaluate("dispatchEvent(new HashChangeEvent('hashchange'))")
    playwright.expect(page.locator("#failure")).to_be_hidden()


@pytest.mark.parametrize("width, height", [(1280, 800), (1440, 900), (1920, 1080)])
def test_desktop_sizes_fit_without_scrolling(site, page, width, height):
    page.set_viewport_size({"width": width, "height": height})
    page.goto(site[0])
    page.get_by_role("button", name="Count patients").click()
    page.locator(".total strong").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight")
    assert page.locator("#sentence").bounding_box()["height"] < 60
