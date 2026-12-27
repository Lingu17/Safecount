"""Break the pipeline on purpose: plant bad rows and hostile questions, then show what happened."""

import copy
import csv
import sqlite3
import tempfile
from pathlib import Path

from .cohort import open_read_only
from .disclosure import MIN_COUNT
from .errors import QuestionError
from .folder import COLUMNS, check_folder
from .pipeline import DATASET, REJECTED, ask, build
from .question import MAX_CRITERIA, RESEARCH_QUESTION, parse_question

SAMPLE_EVERY = 12


def _header_and_rows(path):
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.reader(handle)
        yield next(reader)
        yield from reader


def _copy_sample(folder, target):
    """Copy every metformin patient and one in twelve others, so the answer stays meaningful."""
    rows = _header_and_rows(folder / "medications.csv")
    header = next(rows)
    who, what = header.index("PATIENT"), header.index("DESCRIPTION")
    keep = {row[who] for row in rows if len(row) == len(header) and "metformin" in row[what].lower()}
    patients = _header_and_rows(folder / "patients.csv")
    identity = next(patients).index("Id")
    keep |= {row[identity] for number, row in enumerate(patients) if number % SAMPLE_EVERY == 0}
    for name in COLUMNS:
        rows = _header_and_rows(folder / f"{name}.csv")
        header = next(rows)
        column = header.index("Id" if name == "patients" else "PATIENT")
        with open(target / f"{name}.csv", "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(row for row in rows if len(row) == len(header) and row[column] in keep)


def _plan(patient):
    """Return [(what we planted, file, changed fields, rule that must catch it)]."""
    a1c = {"DATE": "2015-06-01T09:00:00Z", "PATIENT": patient["Id"], "CODE": "4548-4",
           "DESCRIPTION": "Hemoglobin A1c", "VALUE": "6.1", "UNITS": "%", "TYPE": "numeric"}
    drug = {"START": "2015-06-01T09:00:00Z", "PATIENT": patient["Id"], "CODE": "860975", "DESCRIPTION": "Metformin"}
    name = f"{patient['FIRST']} {patient['LAST']}"
    return [
        ("HbA1c of 48 labelled % (it is mmol/mol)", "observations", a1c | {"VALUE": "48"}, "impossible_value"),
        ("HbA1c in a unit that cannot be converted", "observations", a1c | {"UNITS": "mmol/L"}, "unknown_unit"),
        ("HbA1c below zero", "observations", a1c | {"VALUE": "-6.1"}, "impossible_value"),
        ("Lab value of infinity", "observations", a1c | {"VALUE": "Infinity"}, "bad_number"),
        ("Lab value that is a word", "observations", a1c | {"VALUE": "high"}, "bad_number"),
        ("Test taken on 30 February", "observations", a1c | {"DATE": "2015-02-30T09:00:00Z"}, "bad_date"),
        ("Test taken in the year 2190", "observations", a1c | {"DATE": "2190-01-01T09:00:00Z"}, "future_date"),
        ("Metformin given before birth", "medications", drug | {"START": "1850-01-01T09:00:00Z"}, "before_birth"),
        ("Metformin for a patient who does not exist", "medications", drug | {"PATIENT": "nobody"}, "unknown_patient"),
        ("Patient's name typed into a result", "observations",
         a1c | {"VALUE": f"Called {name}", "TYPE": "text"}, "identity_in_text"),
        ("Social security number typed into a result", "observations",
         a1c | {"VALUE": f"ID {patient['SSN']}", "TYPE": "text"}, "identity_in_text"),
        ("The same patient row twice", "patients", patient, "exact_repeat"),
        ("Diagnosis with no start date", "conditions", {"PATIENT": patient["Id"], "CODE": "44054006"}, "missing_field"),
        ("Same patient ID with another identity", "patients", patient | {"FIRST": "Someone", "LAST": "Else"}, "repeated_patient"),
        ("Row with missing columns", "conditions", None, "bad_shape"),
    ]


def _plant(target, plan):
    """Append each bad row and return the line number it landed on."""
    planted = []
    for label, name, fields, rule in plan:
        path = target / f"{name}.csv"
        with open(path, encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader)
            for _ in reader:
                pass
            line = reader.line_num + 1
        row = ["2015-06-01"] if fields is None else [fields.get(column, "") for column in header]
        with open(path, "a", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerow(row)
        planted.append((label, name, line, rule))
    return planted


def _row_results(output, planted):
    with open(output / REJECTED, encoding="utf-8", newline="") as handle:
        caught = {(row["source"], int(row["line"])): row for row in csv.DictReader(handle)}
    results = []
    for label, name, line, rule in planted:
        row = caught.get((name, line))
        passed = row is not None and row["rule"] == rule
        action = "Removed" if rule == "exact_repeat" else "Rejected"
        results.append((label, f"{action}: {row['reason']}" if row else "NOT CAUGHT", passed))
    return results


def _exposed(first, second):
    """Return True when two exact counts are so close that subtracting them describes a small group."""
    if "answered" != first["outcome"] or "answered" != second["outcome"]:
        return False
    return 0 < abs(first["count"] - second["count"]) < MIN_COUNT


def _said(answer):
    """Describe an answer the way a researcher sees it."""
    return {"answered": f"Exact count of {answer['count']}", "rounded": f"Given as about {answer['count']}"}.get(answer["outcome"], answer["message"])


def _refused_questions():
    """Questions that must be turned away before they reach the dataset."""
    lab = {"kind": "lab", "name": "4548-4", "compare": ">", "value": float("inf")}
    hostile = [
        ("Lab threshold of infinity", {"criteria": [lab]}),
        ("Drug name with a broken character", {"start": {"kind": "drug", "name": "\ud800"}}),
        ("Piling up conditions to isolate one person", {"criteria": [{"kind": "sex", "name": "F"}] * (MAX_CRITERIA + 1)}),
        ("Extra field that asks for patient IDs", {"criteria": [], "select": "patient_id"}),
    ]
    results = []
    for label, question in hostile:
        try:
            parse_question(question)
            results.append((label, "NOT REFUSED", False))
        except QuestionError as err:
            results.append((label, f"Refused: {err}", True))
    return results


def _one_patient_only(output):
    """Find a lab result that exactly one patient has, so the attack is real on any data."""
    connection = open_read_only(output / DATASET)
    try:
        found = connection.execute(
            "SELECT code, value FROM lab WHERE value IS NOT NULL"
            " GROUP BY code, value HAVING COUNT(DISTINCT pid) = 1 ORDER BY code, value LIMIT 1"
        ).fetchone()
    finally:
        connection.close()
    code, value = found or ("no-such-code", 0)
    return {"kind": "lab", "name": code, "compare": "=", "value": value}


def _question_results(output, clean_answer):
    """Ask hostile questions in order: the near-copy only matters once the real answer is out."""
    near_copy = copy.deepcopy(RESEARCH_QUESTION)
    near_copy["criteria"][1]["compare"] = ">="
    asked = [
        RESEARCH_QUESTION,
        {"criteria": [_one_patient_only(output)]},
        {"criteria": [{"kind": "diagnosis", "name": "no-such-code"}]},
        near_copy,
        {"criteria": [{"kind": "diagnosis", "name": "x' OR 1=1 --"}]},
    ]
    real, single, empty, near, injected = (ask(output, parse_question(question)) for question in asked)
    return [
        ("Research answer after all bad rows", f"{_said(real)}, unchanged from the clean run", real["count"] == clean_answer),
        ("Question that singles out one patient", single["message"], single["count"] is None),
        ("Telling 'nobody' apart from 'a few people'", "Both refusals are identical", {**single, "receipt": None} == {**empty, "receipt": None}),
        ("Subtracting two nearly identical questions", _said(near), not _exposed(real, near)),
        ("SQL injection in a diagnosis code", injected["message"], injected["count"] is None),
    ]


def _deletion_result(output):
    connection = open_read_only(output / DATASET)
    try:
        connection.execute("DELETE FROM patient")
    except sqlite3.OperationalError:
        return ("Deleting patients through a query", "Blocked: the dataset is read-only", True)
    finally:
        connection.close()
    return ("Deleting patients through a query", "NOT BLOCKED", False)


def run_stress(folder, key_file):
    """Return [(attack, response, passed)]. The raw sample exists only while this runs."""
    check_folder(folder)
    with tempfile.TemporaryDirectory(prefix="clinical-stress-") as workspace:
        sample, output = Path(workspace) / "sample", Path(workspace) / "output"
        sample.mkdir()
        _copy_sample(Path(folder), sample)
        build(sample, output, key_file)
        clean_answer = ask(output, parse_question(RESEARCH_QUESTION))["count"]
        rows = _header_and_rows(sample / "patients.csv")
        planted = _plant(sample, _plan(dict(zip(next(rows), next(rows)))))
        rows.close()
        build(sample, output, key_file)
        return [*_row_results(output, planted), *_question_results(output, clean_answer), *_refused_questions(), _deletion_result(output)]
