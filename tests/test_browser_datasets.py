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
    playwright.expect(page.get_by_role("heading", level=1)).to_be_in_viewport(ratio=1)
    assert page.evaluate("scrollY") == 0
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
    row = page.locator("#dataset-list")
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


def test_a_withheld_answer_offers_wider_questions(site, page):
    page.goto(site[0])
    page.locator("#sentence").get_by_role("button", name="with HbA1c above 5.7").click()
    page.get_by_label("Value").fill("99")
    page.get_by_role("button", name="Done").click()
    page.get_by_role("button", name="Count patients").click()
    playwright.expect(page.locator(".total strong")).to_have_text("Withheld")
    playwright.expect(page.locator(".rate")).to_have_count(0)
    playwright.expect(page.locator(".escape button")).to_have_count(3)
    assert page.locator(".crowd-strip .chosen-people").get_attribute("d") == ""
    page.get_by_role("button", name="Leave out: With HbA1c").click()
    playwright.expect(page.locator("#sentence")).not_to_contain_text("HbA1c")
    assert page.problems == []


def test_clinical_codes_cutoffs_and_rate(site, page):
    page.goto(site[0])
    band = page.locator("#sentence")
    playwright.expect(band.locator(".print").nth(3)).to_contain_text("HbA1c > 5.7%")
    playwright.expect(band.locator(".print").nth(3)).to_contain_text("LOINC 4548-4, after index")
    page.get_by_role("button", name="Count patients").click()
    page.locator(".total strong").wait_for()
    counts = [int(text.replace(",", "")) for text in page.locator(".steps .bars b").all_inner_texts()]
    playwright.expect(page.locator(".rate b")).to_have_text(f"{100 * counts[-1] / counts[0]:.1f}%")
    band.get_by_role("button", name="with HbA1c above 5.7").click()
    page.get_by_role("button", name="Diabetes ≥ 6.5", exact=True).click()
    playwright.expect(page.get_by_label("Value")).to_have_value("6.5")
    playwright.expect(band.locator(".print").nth(3)).to_contain_text("HbA1c ≥ 6.5%")
    assert page.problems == []


@pytest.mark.parametrize("motion, moves", [("no-preference", True), ("reduce", False)])
def test_home_model_is_drawn_and_respects_reduced_motion(site, page, motion, moves):
    page.emulate_media(reduced_motion=motion)
    page.goto(site[0] + "/home")
    picture = "document.getElementById('molecule').toDataURL()"
    page.wait_for_function("""() => { const c = document.getElementById('molecule');
        return c.width && c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some((value) => value) }""")
    before = page.evaluate(picture)
    page.wait_for_timeout(300)
    assert (page.evaluate(picture) != before) == moves
    assert page.problems == []


@pytest.mark.parametrize("width", [360, 984, 1280])
def test_start_page_offers_questions_and_the_band_shows_them(site, page, width):
    page.set_viewport_size({"width": width, "height": 800})
    page.goto(site[0])
    playwright.expect(page.locator(".everyone strong")).to_have_text("300")
    band = page.locator("#sentence").bounding_box()
    assert width < 900 or band["height"] < 110, "the main question must stay on one row"
    page.locator(".topics").get_by_role("button", name="Started metformin").click()
    playwright.expect(page.locator("#sentence .print b")).to_have_text(["metformin", "any age", "Add a condition"])
    # A screen reader hears one sentence, without the printed labels.
    playwright.expect(page.locator("#sentence")).to_have_accessible_name("How many patients started metformin at any age add a condition")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Count patients").click()
    page.locator(".total strong").wait_for()
    playwright.expect(page.locator(".welcome")).to_have_count(0)
    assert page.problems == []


@pytest.mark.parametrize("width", [360, 1280, 1920])
def test_home_page_explains_and_leads_to_the_app(site, page, width):
    page.set_viewport_size({"width": width, "height": 800})
    page.goto(site[0])
    page.get_by_role("link", name="Safecount").click()
    playwright.expect(page.get_by_role("heading", level=1)).to_have_text("Count patients. Reveal no one.")
    playwright.expect(page.locator("#readout")).to_have_text("66")
    # The page arrives with 66 in it; the crowd appears once the buttons work.
    playwright.expect(page.locator("#crowd .chosen-people")).to_have_count(1)
    page.get_by_role("button", name="above 9.4%").click()
    playwright.expect(page.locator("#readout")).to_have_text("Withheld")
    playwright.expect(page.locator("#cover")).to_be_visible()
    # Covered or not, the drawing behind the plaster must not mark the small group.
    assert page.locator("#crowd .chosen-people").get_attribute("d") == ""
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("link", name="Ask a question").first.click()
    playwright.expect(page.get_by_role("button", name="Count patients")).to_be_visible()
    assert page.problems == []
