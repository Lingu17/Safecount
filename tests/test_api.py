import copy
import json

import pytest
from conftest import random_tables
from fastapi.testclient import TestClient

from clinical import pipeline
from clinical.api import create_app
from clinical.cohort import funnel, open_read_only
from clinical.question import RESEARCH_QUESTION, parse_question
from clinical.rawcheck import raw_answer


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    from conftest import KEY, write_folder

    root = tmp_path_factory.mktemp("site")
    (root / "key").write_bytes(KEY)
    folder = write_folder(root / "data", random_tables(5, 300))
    pipeline.build(folder, root / "out", root / "key")
    with TestClient(create_app(root / "out"), base_url="http://127.0.0.1") as client:
        yield client, folder, root / "out"


def changed(path, value):
    question = copy.deepcopy(RESEARCH_QUESTION)
    target = question
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return question


def test_research_question(site):
    client, folder, _ = site
    result = client.post("/api/count", json=RESEARCH_QUESTION).json()
    assert result["outcome"] == "answered" and result["count"] == raw_answer(folder)


@pytest.mark.parametrize("question", [
    None, [], "x", {}, {"start": None, "criteria": []}, {"sql": "DROP TABLE patient"},
    changed(("start", "min_age"), -1), changed(("start", "min_age"), 18.5), changed(("start", "min_age"), True),
    changed(("start", "max_age"), 17), changed(("start", "kind"), "lab"), changed(("start", "name"), " "),
    changed(("start", "name"), "m" * 81), changed(("criteria",), [RESEARCH_QUESTION["criteria"][0]] * 9),
    changed(("criteria", 1, "compare"), "> 0 OR 1=1 --"), changed(("criteria", 1, "value"), "5.7"),
    changed(("criteria", 1, "value"), None), changed(("criteria", 1, "when"), "during"),
    changed(("criteria", 0, "value"), 3), changed(("criteria", 0, "exclude"), "yes"), changed(("start",), None),
])
def test_malformed_questions_get_a_plain_error(site, question):
    response = site[0].post("/api/count", json=question)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)


def test_broken_json_is_refused(site):
    assert site[0].post("/api/count", content="{oops", headers={"Content-Type": "application/json"}).status_code == 422


@pytest.mark.parametrize("name", ["no-such-code", "x' OR 1=1 --", "'; DROP TABLE patient; --"])
def test_unknown_and_hostile_names_look_like_small_groups(site, name):
    result = site[0].post("/api/count", json={"criteria": [{"kind": "diagnosis", "name": name}]}).json()
    assert (result["outcome"], result["count"], result["steps"]) == ("refused", None, [])


def test_nothing_in_the_api_identifies_a_patient(site):
    client = site[0]
    client.post("/api/count", json=RESEARCH_QUESTION)
    text = "".join(client.get(path).text for path in ("/api/overview", "/api/concepts", "/api/log"))
    assert "PT-" not in text and "Avery" not in text


@pytest.mark.parametrize("same_build", [True, False])
def test_an_accuracy_check_is_shown_only_for_its_own_build(make_folder, key_file, tmp_path, same_build):
    out = tmp_path / "out"
    report = pipeline.build(make_folder(random_tables(3)), out, key_file)
    check = {"dataset": report["dataset"] if same_build else "earlier", "questions": 5, "different": 0, "labs": 1, "diagnoses": 1}
    (out / pipeline.ACCURACY).write_text(json.dumps(check), encoding="utf-8")
    with TestClient(create_app(out), base_url="http://127.0.0.1") as client:
        assert client.get("/api/overview").json()["accuracy"] == (check if same_build else None)


def test_other_hosts_are_refused_and_headers_are_set(site):
    assert site[0].get("/", headers={"Host": "evil.example"}).status_code == 400
    assert "default-src 'self'" in site[0].get("/").headers["Content-Security-Policy"]


@pytest.mark.parametrize("criterion", [
    RESEARCH_QUESTION["criteria"][0], RESEARCH_QUESTION["criteria"][1], {"kind": "sex", "name": "F"},
    {"kind": "drug", "name": "metformin", "when": "after"}, {"kind": "lab", "name": "4548-4", "compare": "<=", "value": 5.7, "when": "before"},
])
def test_matches_plus_non_matches_equal_the_whole(site, criterion):
    connection = open_read_only(site[2] / pipeline.DATASET)
    start = RESEARCH_QUESTION["start"]
    sizes = [len(funnel(connection, parse_question({"start": start, "criteria": [criterion | {"exclude": flag}]}))[-1][1])
             for flag in (False, True)]
    whole = len(funnel(connection, parse_question({"start": start}))[-1][1])
    connection.close()
    assert sum(sizes) == whole


def test_key_question_uses_the_covering_index(site):
    connection = open_read_only(site[2] / pipeline.DATASET)
    plan = connection.execute("EXPLAIN QUERY PLAN SELECT DISTINCT pid FROM lab WHERE code = 'x' AND value > 1").fetchall()
    connection.close()
    assert "COVERING INDEX lab_by_code" in plan[0][3]


@pytest.mark.parametrize("by", ["sex", "race", "age"])
def test_breakdown_never_shows_a_small_group(site, by):
    result = site[0].post("/api/breakdown", json={"question": RESEARCH_QUESTION, "by": by}).json()
    assert result["groups"]
    assert all(group["count"] is None or group["count"] >= 10 for group in result["groups"])


@pytest.mark.parametrize("by, question", [("address", RESEARCH_QUESTION), ("age", {"criteria": [{"kind": "sex", "name": "F"}]})])
def test_impossible_breakdowns_get_a_plain_error(site, by, question):
    response = site[0].post("/api/breakdown", json={"question": question, "by": by})
    assert response.status_code == 422 and "breakdown" in response.json()["detail"]


@pytest.mark.parametrize("name", ["\ud800", "metformin\u0000", "a\nb"])
def test_unprintable_names_are_refused(site, name):
    question = {"start": {"kind": "drug", "name": name}, "criteria": []}
    assert site[0].post("/api/count", content=json.dumps(question), headers={"content-type": "application/json"}).status_code == 422


@pytest.mark.parametrize("origin, status", [("cross-site", 403), ("same-site", 403), ("same-origin", 200), ("none", 200)])
def test_other_websites_cannot_ask_questions(site, origin, status):
    assert site[0].post("/api/count", json=RESEARCH_QUESTION, headers={"sec-fetch-site": origin}).status_code == status


def test_huge_and_unmeasured_bodies_are_refused(site):
    assert site[0].post("/api/count", content=b" " * (1024**2 + 1)).status_code == 413
    assert site[0].post("/api/count", content=iter([b"{}"])).status_code == 413


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_pages_that_load_outside_scripts_are_off(site, path):
    assert site[0].get(path).status_code == 404
