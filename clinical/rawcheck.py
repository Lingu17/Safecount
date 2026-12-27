"""Answer the research question straight from the raw files.

This is a second opinion, so it deliberately shares no code with the pipeline: no cleaning
rules, no made-up IDs, no shifted dates and no database.
"""

import csv
from pathlib import Path


def _rows(folder, name):
    with open(Path(folder) / f"{name}.csv", encoding="utf-8-sig", errors="replace", newline="") as handle:
        yield from csv.DictReader(handle)


def _had_birthday_18(birth, day):
    return f"{int(birth[:4]) + 18}{birth[4:]}" <= day


def raw_answer(folder):
    births = {row["Id"]: row["BIRTHDATE"] for row in _rows(folder, "patients")}
    diabetic = {row["PATIENT"] for row in _rows(folder, "conditions") if row["CODE"] == "44054006"}
    first_dose = {}
    for row in _rows(folder, "medications"):
        if "metformin" in (row["DESCRIPTION"] or "").lower():
            day = row["START"][:10]
            first_dose[row["PATIENT"]] = min(day, first_dose.get(row["PATIENT"], day))
    eligible = {
        patient for patient, day in first_dose.items()
        if patient in diabetic and patient in births and _had_birthday_18(births[patient], day)
    }
    found = set()
    for row in _rows(folder, "observations"):
        if row["CODE"] != "4548-4" or row["PATIENT"] not in eligible or row["UNITS"] not in ("%", "mmol/mol"):
            continue
        value = row["VALUE"]
        is_number = value.replace(".", "", 1).isdigit()
        if not is_number:
            continue
        # The published formula that turns the international HbA1c unit into percent.
        percent = float(value) if row["UNITS"] == "%" else round(float(value) * 0.09148 + 2.152, 4)
        if percent > 5.7 and row["DATE"][:10] > first_dose[row["PATIENT"]]:
            found.add(row["PATIENT"])
    return len(found)
