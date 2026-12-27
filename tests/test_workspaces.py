"""Uploaded datasets: checked before use, built by the real pipeline, kept apart, and erased on request."""

import sqlite3
import time

import pytest
from conftest import drug, lab, person, random_tables, write_folder
from fastapi.testclient import TestClient

from clinical import pipeline, workspaces
from clinical.api import create_app
from clinical.ingest import COLUMNS, Loader
from clinical.question import RESEARCH_QUESTION
from clinical.rawcheck import raw_answer

HEADERS = {f"{name}.csv": ",".join(columns) for name, columns in COLUMNS.items()}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "no-default", tmp_path / "ws"), base_url="http://127.0.0.1") as running:
        yield running


def upload(client, folder, name):
    files = {path.name: path.read_bytes() for path in folder.glob("*.csv")}
    headers = {filename: data.split(b"\n")[0].decode() for filename, data in files.items()}
    created = client.post("/api/datasets", json={"name": name, "headers": headers})
    assert created.status_code == 201, created.text
    for filename, data in files.items():
        assert client.put(f"/api/datasets/{created.json()['id']}/files/{filename}", content=data).status_code == 200
    return created.json()["id"]


def described(client, dataset):
    return next((item for item in client.get("/api/datasets").json() if item["id"] == dataset), None)


def finished(client, dataset):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        state = described(client, dataset)
        if state is None or state["status"] in ("ready", "failed"):
            return state
        time.sleep(0.02)
    raise AssertionError(f"still building: {state}")


def count(client, dataset, question=RESEARCH_QUESTION):
    return client.post("/api/count", params={"dataset": dataset}, json=question)


def test_upload_gives_the_raw_answer_and_erases_the_raw_files(client, tmp_path):
    folder = write_folder(tmp_path / "data", random_tables(5, 300))
    dataset = upload(client, folder, "Trial A")
    state = finished(client, dataset)
    assert (state["status"], state["verified"], state["patients"]) == ("ready", True, 300)
    assert [stage["stage"] for stage in state["stages"]] == ["ingest", "index", "leak_check", "verify"]
    assert all(stage["seconds"] is not None for stage in state["stages"])
    assert count(client, dataset).json()["count"] == raw_answer(folder)
    left = sorted(path.name for path in (tmp_path / "ws").iterdir())
    assert left == [f"{dataset}.db", f"{dataset}.json", f"{dataset}.ledger.db"]
    assert all(b"Quarry Lane" not in path.read_bytes() for path in (tmp_path / "ws").iterdir())


@pytest.mark.parametrize("filename, header, expected", [
    ("patients.csv", HEADERS["patients.csv"].replace("BIRTHDATE,", ""), "Missing column: BIRTHDATE."),
    ("patients.csv", "a;b;c", "None of the expected columns were found."),
    ("conditions.csv", HEADERS["medications.csv"], "This looks like medications.csv"),
    ("observations.csv", "", "None of the expected columns were found."),
    ("people.csv", "x", "Not one of the four expected files"),
])
def test_wrong_headers_are_explained_before_anything_is_stored(client, tmp_path, filename, header, expected):
    problems = client.post("/api/datasets/check", json={filename: header}).json()["problems"]
    assert expected in problems[filename]
    created = client.post("/api/datasets", json={"name": "Bad", "headers": HEADERS | {filename: header}})
    assert created.status_code == 422 and expected in created.json()["problems"][filename]
    assert list((tmp_path / "ws").iterdir()) == []


def test_good_headers_with_a_byte_order_mark_and_extra_columns_pass(client):
    headers = {filename: f"\ufeff{line},EXTRA" for filename, line in HEADERS.items()}
    assert client.post("/api/datasets/check", json=headers).json() == {"problems": {}}


@pytest.mark.parametrize("body", [
    None, [], {"name": "x"}, {"name": " ", "headers": HEADERS}, {"name": "x" * 61, "headers": HEADERS}, {"name": 5, "headers": HEADERS},
    {"name": "a\nb", "headers": HEADERS}, {"name": "x", "headers": [1]}, {"name": "x", "headers": {}}, {"name": "x", "headers": {"patients.csv": 1}},
])
def test_malformed_uploads_get_a_plain_error(client, body):
    response = client.post("/api/datasets", json=body)
    assert response.status_code == 422 and isinstance(response.json()["detail"], str)


def test_a_file_that_differs_from_its_promised_header_erases_the_upload(client, tmp_path):
    dataset = client.post("/api/datasets", json={"name": "Swap", "headers": HEADERS}).json()["id"]
    response = client.put(f"/api/datasets/{dataset}/files/patients.csv", content=b"Name\nAvery Stone\n")
    assert response.status_code == 422 and "patients.csv" in response.json()["problems"]
    assert client.get("/api/datasets").json() == [] and list((tmp_path / "ws").iterdir()) == []


def test_oversized_and_unexpected_files_are_refused(client, tmp_path, monkeypatch):
    monkeypatch.setattr(workspaces, "MAX_FILE_BYTES", 100)
    dataset = client.post("/api/datasets", json={"name": "Big", "headers": HEADERS}).json()["id"]
    assert client.put(f"/api/datasets/{dataset}/files/..%5Cevil.csv", content=b"x").status_code == 422
    assert "at most" in client.put(f"/api/datasets/{dataset}/files/patients.csv", content=b"x" * 101).json()["detail"]
    assert list((tmp_path / "ws").iterdir()) == []


def test_datasets_never_mix(client, tmp_path):
    folders = [write_folder(tmp_path / str(seed), random_tables(seed, 300)) for seed in (5, 6)]
    twin = upload(client, folders[0], "Twin")
    first, second = (upload(client, folder, folder.name) for folder in folders)
    assert all(finished(client, dataset)["status"] == "ready" for dataset in (twin, first, second))
    for dataset, folder in ((first, folders[0]), (second, folders[1])):
        assert count(client, dataset).json()["count"] == raw_answer(folder)
    # The same patients uploaded twice get unrelated IDs and dates, because each dataset has its own key.
    people = {}
    for dataset in (twin, first):
        connection = sqlite3.connect(tmp_path / "ws" / f"{dataset}.db")
        people[dataset] = {row[0] for row in connection.execute("SELECT patient_id FROM patient")}
        connection.close()
    assert people[twin].isdisjoint(people[first])
    # Questions asked of one dataset are not logged or remembered by another.
    assert client.get("/api/log", params={"dataset": twin}).json() == []
    assert len(client.get("/api/log", params={"dataset": first}).json()) == 1


def test_uploaded_datasets_keep_every_privacy_rule(client, tmp_path):
    dataset = upload(client, write_folder(tmp_path / "data", random_tables(5, 300)), "Guarded")
    finished(client, dataset)
    exact = count(client, dataset).json()["count"]
    values = [value for value in (5.6, 5.7, 5.8, 7.1, 50)]
    for value in values:
        question = {"start": RESEARCH_QUESTION["start"], "criteria": [
            RESEARCH_QUESTION["criteria"][0], RESEARCH_QUESTION["criteria"][1] | {"value": value}]}
        result = count(client, dataset, question).json()
        assert result["count"] is None or result["count"] >= 10
        assert result["outcome"] != "answered" or not 0 < abs(result["count"] - exact) < 10
    assert (result["outcome"], result["count"]) == ("refused", None)


def test_a_leak_blocks_activation(client, tmp_path, monkeypatch):
    monkeypatch.setattr(Loader, "_text", lambda self, text, field: text)
    tables = random_tables(5, 50)
    tables["medications"].append(drug(tables["patients"][0]["Id"], "2015-01-01", name="Given to Avery7 Stone7", code="1"))
    dataset = upload(client, write_folder(tmp_path / "data", tables), "Leaky")
    state = finished(client, dataset)
    assert state["status"] == "failed" and "original identifiers" in state["error"] and "Avery" not in state["error"]
    assert count(client, dataset).status_code == 404
    assert list((tmp_path / "ws").iterdir()) == []


def test_too_few_patients_and_broken_builds_fail_without_leaving_data(client, tmp_path, monkeypatch, caplog):
    small = write_folder(tmp_path / "small", {name: [] for name in COLUMNS} | {"patients": [person(n) for n in range(9)]})
    assert "at least 10" in finished(client, upload(client, small, "Small"))["error"]
    monkeypatch.setattr(Loader, "_lab", lambda self, *values: int("Avery7"))
    broken = write_folder(tmp_path / "broken", {name: [] for name in COLUMNS} | {"observations": [lab("x", "2020-01-01", 5)]})
    assert "unexpected error" in finished(client, upload(client, broken, "Broken"))["error"]
    assert "Avery" not in caplog.text and "ValueError" in caplog.text
    assert list((tmp_path / "ws").iterdir()) == []


def test_delete_erases_everything_and_only_that_dataset(client, tmp_path):
    folder = write_folder(tmp_path / "data", random_tables(5, 100))
    kept, removed = upload(client, folder, "Keep"), upload(client, folder, "Remove")
    assert finished(client, kept) and finished(client, removed)
    count(client, removed)
    assert client.delete(f"/api/datasets/{removed}").status_code == 204
    assert count(client, removed).status_code == 404 and client.delete(f"/api/datasets/{removed}").status_code == 404
    assert count(client, kept).status_code == 200
    assert {path.name.split(".")[0] for path in (tmp_path / "ws").iterdir()} == {kept}


def test_delete_during_a_build_stops_it(client, tmp_path, monkeypatch):
    began = []
    original = Loader._load_patients

    def slow(self):
        began.append(True)
        time.sleep(0.3)
        original(self)

    monkeypatch.setattr(Loader, "_load_patients", slow)
    dataset = upload(client, write_folder(tmp_path / "data", random_tables(5, 50)), "Stopped")
    while not began:
        time.sleep(0.01)
    assert client.delete(f"/api/datasets/{dataset}").status_code == 204
    assert described(client, dataset) is None
    deadline = time.monotonic() + 10
    while list((tmp_path / "ws").iterdir()) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert list((tmp_path / "ws").iterdir()) == []


def test_restart_keeps_ready_datasets_and_their_memory_and_erases_leftovers(tmp_path):
    folder = write_folder(tmp_path / "data", random_tables(5, 300))
    with TestClient(create_app(tmp_path / "none", tmp_path / "ws"), base_url="http://127.0.0.1") as client:
        dataset = upload(client, folder, "Lasting")
        finished(client, dataset)
        before = count(client, dataset).json()
    leftover = tmp_path / "ws" / "abc.work" / "raw"
    leftover.mkdir(parents=True)
    (leftover / "patients.csv").write_text("Avery Stone")
    (tmp_path / "ws" / "orphan.db").write_bytes(b"")
    with TestClient(create_app(tmp_path / "none", tmp_path / "ws"), base_url="http://127.0.0.1") as client:
        assert described(client, dataset)["status"] == "ready"
        assert count(client, dataset).json() == before
        assert len(client.get("/api/log", params={"dataset": dataset}).json()) == 2
    assert {path.name.split(".")[0] for path in (tmp_path / "ws").iterdir()} == {dataset}


def test_abandoned_uploads_are_erased(client, tmp_path, monkeypatch):
    client.post("/api/datasets", json={"name": "Left", "headers": HEADERS})
    monkeypatch.setattr(workspaces, "ABANDONED_AFTER", -1)
    assert client.get("/api/datasets").json() == [] and list((tmp_path / "ws").iterdir()) == []


def test_default_dataset_cannot_be_deleted_and_names_are_unique(tmp_path, key_file):
    folder = write_folder(tmp_path / "Main study", random_tables(5, 100))
    pipeline.build(folder, tmp_path / "out", key_file)
    with TestClient(create_app(tmp_path / "out", tmp_path / "ws"), base_url="http://127.0.0.1") as client:
        (default,) = client.get("/api/datasets").json()
        assert (default["id"], default["name"], default["removable"]) == ("default", "Main study", False)
        assert client.delete("/api/datasets/default").status_code == 422
        assert "already" in client.post("/api/datasets", json={"name": "main STUDY", "headers": HEADERS}).json()["detail"]


def test_explain_returns_the_sql_without_any_count(client):
    queries = client.post("/api/explain", json=RESEARCH_QUESTION).json()
    assert len(queries) == 5 and all(query["sql"].startswith("SELECT") for query in queries)
    assert queries[-1]["parameters"]["value"] == 5.7
