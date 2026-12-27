"""Answer the research question in two more ways, straight from the raw files.

One loads the raw text into SQL. The other replays each patient's history in date order. Neither
shares code with the pipeline or with clinical/rawcheck.py.
Usage: python tools/methods.py --data <folder>
"""

import argparse
import csv
import sqlite3
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

DIABETES, HBA1C, LIMIT = "44054006", "4548-4", 5.7

SQL = """
WITH started AS (SELECT patient, MIN(day) AS day FROM medication WHERE name LIKE '%metformin%' GROUP BY patient)
SELECT COUNT(*) FROM started JOIN patient USING (patient)
WHERE date(birth, '+18 years') <= started.day
  AND EXISTS (SELECT 1 FROM diagnosis WHERE diagnosis.patient = started.patient AND code = :diabetes)
  AND EXISTS (SELECT 1 FROM test WHERE test.patient = started.patient AND test.day > started.day AND value > :limit)
"""


def read(folder, name, *columns):
    with open(folder / f"{name}.csv", encoding="utf-8-sig", newline="") as handle:
        return [tuple(row[column] for column in columns) for row in csv.DictReader(handle)]


def load(folder):
    """Return the raw rows the question needs, with only the time of day cut off."""
    patients = [(patient, birth[:10]) for patient, birth in read(folder, "patients", "Id", "BIRTHDATE")]
    diagnoses = read(folder, "conditions", "PATIENT", "CODE")
    medications = [(patient, day[:10], name) for patient, day, name in read(folder, "medications", "PATIENT", "START", "DESCRIPTION")]
    tests = [(patient, day[:10], float(value)) for patient, day, code, value, unit
             in read(folder, "observations", "PATIENT", "DATE", "CODE", "VALUE", "UNITS") if code == HBA1C and unit == "%"]
    return patients, diagnoses, medications, tests


def by_sql(patients, diagnoses, medications, tests):
    database = sqlite3.connect(":memory:")
    database.executescript(
        "CREATE TABLE patient (patient, birth); CREATE TABLE diagnosis (patient, code);"
        "CREATE TABLE medication (patient, day, name); CREATE TABLE test (patient, day, value);")
    database.executemany("INSERT INTO patient VALUES (?, ?)", patients)
    database.executemany("INSERT INTO diagnosis VALUES (?, ?)", diagnoses)
    database.executemany("INSERT INTO medication VALUES (?, ?, ?)", medications)
    database.executemany("INSERT INTO test VALUES (?, ?, ?)", tests)
    database.executescript("CREATE INDEX a ON diagnosis (patient, code); CREATE INDEX b ON test (patient, day);")
    (count,) = database.execute(SQL, {"diabetes": DIABETES, "limit": LIMIT}).fetchone()
    database.close()
    return count


def by_replay(patients, diagnoses, medications, tests):
    """Walk through each history once. On one day a test comes before a prescription, so it cannot count as later."""
    births = {patient: date.fromisoformat(birth) for patient, birth in patients}
    diabetic = {patient for patient, code in diagnoses if code == DIABETES}
    history = defaultdict(list)
    for patient, day, value in tests:
        history[patient].append((day, "1 test", value))
    for patient, day, name in medications:
        if "metformin" in name.lower():
            history[patient].append((day, "2 metformin", 0.0))
    return sum(_matches(births[patient], sorted(events)) for patient, events in history.items() if patient in diabetic)


def _matches(birth, events):
    started = False
    for day, kind, value in events:
        if started and kind == "1 test" and value > LIMIT:
            return True
        if not started and kind == "2 metformin":
            today = date.fromisoformat(day)
            if today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day)) < 18:
                return False
            started = True
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    rows = load(parser.parse_args().data)
    answers = {"SQL on the raw files": by_sql(*rows), "Replay of each patient's history": by_replay(*rows)}
    for method, count in answers.items():
        # A small count is hidden here too, so this tool cannot be used to get around the gate.
        print(f"{method:<36}{count if count >= 10 else 'fewer than 10'}")
    return 0 if len(set(answers.values())) == 1 else 1


if __name__ == "__main__":
    sys.exit(main())
