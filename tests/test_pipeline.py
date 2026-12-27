import csv
import json
import random
import sqlite3
from datetime import date

import pytest
from conftest import diagnosis, drug, lab, person, random_tables

from clinical import pipeline
from clinical.cohort import funnel, open_read_only
from clinical.errors import InputFolderError, LeakError
from clinical.question import RESEARCH_QUESTION, parse_question
from clinical.rawcheck import raw_answer


def private_answer(output):
    connection = open_read_only(output / pipeline.DATASET)
    try:
        return len(funnel(connection, parse_question(RESEARCH_QUESTION))[-1][1])
    finally:
        connection.close()


def rows(output, sql):
    connection = sqlite3.connect(output / pipeline.DATASET)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def rejected(output):
    with open(output / pipeline.REJECTED, encoding="utf-8", newline="") as handle:
        return [row["rule"] for row in csv.DictReader(handle)]


@pytest.mark.parametrize("seed", range(6))
def test_private_answer_matches_raw_files(seed, make_folder, key_file, tmp_path):
    folder = make_folder(random_tables(seed))
    pipeline.build(folder, tmp_path / "out", key_file)
    assert private_answer(tmp_path / "out") == raw_answer(folder) > 0


@pytest.mark.parametrize("seed", range(4))
def test_both_answers_convert_the_international_hba1c_unit(seed, make_folder, key_file, tmp_path):
    tables = random_tables(seed)
    before = raw_answer(make_folder(tables, "percent"))
    for row in tables["observations"][::2]:
        row |= {"VALUE": f"{(float(row['VALUE']) - 2.152) / 0.09148:.4f}", "UNITS": "mmol/mol"}
    folder = make_folder(tables, "mixed")
    pipeline.build(folder, tmp_path / "out", key_file)
    assert private_answer(tmp_path / "out") == raw_answer(folder) == before > 0


def test_answer_survives_row_order_and_a_new_key(make_folder, key_file, tmp_path):
    tables = random_tables(3)
    pipeline.build(make_folder(tables), tmp_path / "a", key_file)
    for table in tables.values():
        random.Random(9).shuffle(table)
    pipeline.build(make_folder(tables, "shuffled"), tmp_path / "b", tmp_path / "other-key")
    assert private_answer(tmp_path / "a") == private_answer(tmp_path / "b")
    assert rows(tmp_path / "a", "SELECT MIN(patient_id) FROM patient") != rows(tmp_path / "b", "SELECT MIN(patient_id) FROM patient")


def test_same_input_and_key_give_the_same_file(make_folder, key_file, tmp_path):
    folder = make_folder(random_tables(1))
    first = pipeline.build(folder, tmp_path / "a", key_file)
    assert pipeline.build(folder, tmp_path / "b", key_file)["dataset"] == first["dataset"]


ONE = person(1)
WHO = ONE["Id"]


@pytest.mark.parametrize("table, row, rule", [
    ("observations", lab(WHO, "2015-02-30", 6), "bad_date"),
    ("observations", lab(WHO, "2190-01-01", 6), "future_date"),
    ("observations", lab(WHO, "1950-01-01", 6), "before_birth"),
    ("observations", lab("nobody", "2015-01-01", 6), "unknown_patient"),
    ("observations", lab("", "2015-01-01", 6), "missing_field"),
    ("observations", lab(WHO, "2015-01-01", "high"), "bad_number"),
    ("observations", lab(WHO, "2015-01-01", "nan"), "bad_number"),
    ("observations", lab(WHO, "2015-01-01", 48), "impossible_value"),
    ("observations", lab(WHO, "2015-01-01", 6, "mmol/L"), "unknown_unit"),
    ("observations", lab(WHO, "2015-01-01", "inf", "mg", "9999-9"), "bad_number"),
    ("observations", lab(WHO, "2015-01-01", "Spoke to Avery1 Stone1", "", kind="text"), "identity_in_text"),
    ("observations", lab(WHO, "2015-01-01", "SSN 999-10-0001", "", kind="text"), "identity_in_text"),
    ("medications", drug(WHO, "2015-01-01", stop="soon"), "bad_date"),
    ("medications", drug(WHO, "2015-01-01", name="Metformin for Stone1"), "identity_in_text"),
    ("conditions", diagnosis(WHO, ""), "missing_field"),
    ("patients", person(1, FIRST="Other"), "repeated_patient"),
    ("patients", person(2, DEATHDATE="1960-01-01"), "before_birth"),
])
def test_bad_row_is_rejected_with_its_reason(table, row, rule, make_folder, key_file, tmp_path):
    tables = {"patients": [ONE], "observations": [lab(WHO, "2015-01-01", 6.1)]}
    tables[table] = tables.get(table, []) + [row]
    report = pipeline.build(make_folder(tables), tmp_path / "out", key_file)
    assert rejected(tmp_path / "out") == [rule]
    assert report["files"][table]["rejected"] == 1


def test_repairs_keep_the_row(make_folder, key_file, tmp_path):
    observations = [
        lab(WHO, "2015-01-01", 48, "mmol/mol"),
        lab(WHO, "2015-01-02", 68, "g/dL", "2885-2"),
        lab(WHO, "2015-01-03", 30, "[iU]/L", "1742-6"),
        lab(WHO, "2015-01-04", "iVBORw0KGgo" * 40, "", "29303009", "text"),
        lab(WHO, "2015-01-05", "", "%"),
    ]
    tables = {"patients": [ONE], "observations": observations, "medications": [drug(WHO, "2015-01-10", stop="2015-01-01T00:00:00Z")]}
    report = pipeline.build(make_folder(tables), tmp_path / "out", key_file)
    stored = rows(tmp_path / "out", "SELECT value, value_text, unit FROM lab ORDER BY taken_date")
    assert stored[0][0] == pytest.approx(6.54, abs=0.01) and stored[0][2] == "%"
    assert stored[1] == (6.8, None, "g/dL")
    assert stored[2] == (30.0, None, "U/L")
    assert stored[3][:2] == stored[4][:2] == (None, None)
    assert rows(tmp_path / "out", "SELECT stop_date FROM prescription") == [(None,)]
    done = {effect["rule"] for effect in report["rules"]}
    assert {"unit_converted", "unit_mislabelled", "unit_spelling", "payload_withheld", "stop_before_start"} <= done


def test_exact_repeat_is_removed_once(make_folder, key_file, tmp_path):
    repeat = lab(WHO, "2015-01-01", 6.1)
    tables = {"patients": [ONE], "observations": [repeat, repeat, lab(WHO, "2015-01-01", 6.2)]}
    pipeline.build(make_folder(tables), tmp_path / "out", key_file)
    assert rejected(tmp_path / "out") == ["exact_repeat"]


def test_dates_move_together_and_no_original_value_survives(make_folder, key_file, tmp_path):
    tables = {"patients": [ONE], "conditions": [diagnosis(WHO, "2014-01-01")], "medications": [drug(WHO, "2015-01-01")],
              "observations": [lab(WHO, "2016-01-01", 6.1)]}
    output = tmp_path / "out"
    pipeline.build(make_folder(tables), output, key_file)
    found = [date.fromisoformat(rows(output, sql)[0][0]) for sql in (
        "SELECT start_date FROM diagnosis", "SELECT start_date FROM prescription", "SELECT taken_date FROM lab")]
    assert [(b - a).days for a, b in zip(found, found[1:])] == [365, 365]
    assert found[0] != date(2014, 1, 1)
    published = b"".join(path.read_bytes() for path in output.iterdir()).lower()
    for column in ("Id", "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "ADDRESS", "BIRTHDATE"):
        assert ONE[column].lower().encode() not in published, column


def test_a_leak_stops_publication(make_folder, key_file, tmp_path, monkeypatch):
    folder = make_folder({"patients": [ONE]})
    monkeypatch.setattr(pipeline.Loader, "_text", lambda self, text, field: text)
    monkeypatch.setattr(pipeline.Pseudonymizer, "token", lambda self, kind, value: value or None)
    with pytest.raises(LeakError):
        pipeline.build(folder, tmp_path / "out", key_file)
    assert list((tmp_path / "out").iterdir()) == []


def test_missing_file_and_column_are_both_named(make_folder):
    folder = make_folder({})
    (folder / "patients.csv").unlink()
    (folder / "conditions.csv").write_text("START,STOP\n", encoding="utf-8")
    with pytest.raises(InputFolderError, match="patients.csv is missing.*conditions.csv has no column PATIENT"):
        pipeline.check_folder(folder)


def test_empty_files_publish_an_empty_dataset(make_folder, key_file, tmp_path):
    report = pipeline.build(make_folder({}), tmp_path / "out", key_file)
    assert report["files"]["patients"] == {"read": 0, "stored": 0, "rejected": 0}
    assert json.dumps(report)
