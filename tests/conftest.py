import csv
import random
from datetime import date, timedelta

import pytest

from clinical.ingest import COLUMNS

KEY = b"0123456789abcdef0123456789abcdef"


def lab(patient, day, value, unit="%", code="4548-4", kind="numeric"):
    return {"DATE": f"{day}T09:30:00Z", "PATIENT": patient, "ENCOUNTER": "", "CODE": code,
            "DESCRIPTION": f"Test {code}", "VALUE": str(value), "UNITS": unit, "TYPE": kind}


def drug(patient, day, name="24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", code="860975", stop=""):
    return {"START": f"{day}T08:00:00Z", "STOP": stop, "PATIENT": patient, "PAYER": "", "ENCOUNTER": "",
            "CODE": code, "DESCRIPTION": name, "REASONCODE": ""}


def diagnosis(patient, day="2000-01-01", code="44054006", name="Diabetes"):
    return {"START": str(day), "STOP": "", "PATIENT": patient, "ENCOUNTER": "", "CODE": code, "DESCRIPTION": name}


def person(number, birth="1970-05-20", **changes):
    row = {
        "Id": f"{number:08x}-1111-2222-3333-444444444444", "BIRTHDATE": str(birth), "DEATHDATE": "",
        "SSN": f"999-10-{number:04d}", "DRIVERS": f"S999{number:05d}", "PASSPORT": f"X{number:08d}X", "PREFIX": "",
        "FIRST": f"Avery{number}", "LAST": f"Stone{number}", "SUFFIX": "", "MAIDEN": "", "MARITAL": "M",
        "RACE": "white", "ETHNICITY": "nonhispanic", "GENDER": "FM"[number % 2], "ADDRESS": f"{number} Quarry Lane",
    }
    return row | changes


def write_folder(folder, tables):
    folder.mkdir(parents=True, exist_ok=True)
    for name, columns in COLUMNS.items():
        with open(folder / f"{name}.csv", "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, columns)
            writer.writeheader()
            writer.writerows(tables[name])
    return folder


def random_tables(seed, size=160):
    """Patients crowded around every boundary in the research question."""
    rng = random.Random(seed)
    tables = {name: [] for name in COLUMNS}
    for number in range(size):
        birth = rng.choice([date(1992, 2, 29), date(1990, 1, 1) + timedelta(rng.randrange(1500))])
        patient = person(number, birth)
        who = patient["Id"]
        tables["patients"].append(patient)
        if rng.random() < 0.85:
            tables["conditions"].append(diagnosis(who, birth + timedelta(9000)))
        turns_18 = date(birth.year + 18, 3, 1) if (birth.month, birth.day) == (2, 29) else birth.replace(year=birth.year + 18)
        start = turns_18 + timedelta(rng.choice([-400, -1, 0, 1, 700]))
        for later in rng.sample([0, 30, 60], rng.randint(1, 3)):
            tables["medications"].append(drug(who, start + timedelta(later)))
        for _ in range(rng.randint(0, 3)):
            tables["observations"].append(lab(who, start + timedelta(rng.choice([-5, 0, 1, 90])), rng.choice([5.6, 5.7, 5.8, 7.1])))
    for rows in tables.values():
        rng.shuffle(rows)
    return tables


@pytest.fixture
def key_file(tmp_path):
    path = tmp_path / "key"
    path.write_bytes(KEY)
    return path


@pytest.fixture
def make_folder(tmp_path):
    return lambda tables, name="data": write_folder(tmp_path / name, {column: [] for column in COLUMNS} | tables)
