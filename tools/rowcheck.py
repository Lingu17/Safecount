"""Compare every stored row with the raw files, one by one.

The dataset is built again in a temporary folder with a throwaway key. The expected made-up IDs, dates
and ages are then worked out here from the raw text, without the pipeline's cleaning code. A row the
pipeline rejects for a reason not known here shows up as missing, so nothing is dropped in silence.
Usage: python tools/rowcheck.py --data <folder>
"""

import argparse
import csv
import hmac
import secrets
import sqlite3
import sys
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]

from audit import plain_value

from clinical.pipeline import DATASET, build_private
from clinical.privacy import Pseudonymizer

STORED = {
    "conditions": "SELECT patient_id, code, start_date, stop_date, age FROM diagnosis JOIN patient USING (pid)",
    "medications": "SELECT patient_id, code, start_date, stop_date, age FROM prescription JOIN patient USING (pid)",
    "observations": "SELECT patient_id, code, taken_date, value, age FROM lab JOIN patient USING (pid)",
}


def raw_rows(folder, name):
    """Yield each raw row once."""
    seen = set()
    with open(folder / f"{name}.csv", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        for row in reader:
            key = hash(tuple(row))
            if key not in seen:
                seen.add(key)
                yield dict(zip(header, row))


class Expected:
    """What each raw row should have become under one key."""

    def __init__(self, folder, key):
        self.key = key
        self.people = {row["Id"]: self.person(row) for row in raw_rows(folder, "patients")}

    def person(self, row):
        number = int.from_bytes(self.digest("SHIFT", row["Id"]), "big") % 730 - 365
        shift = timedelta(number if number < 0 else number + 1)
        return f"PT-{self.digest('PT', row['Id']).hex()}", date.fromisoformat(row["BIRTHDATE"][:10]), shift

    def digest(self, kind, value):
        return hmac.new(self.key, f"{kind}:{value}".encode(), "sha256").digest()[:8]

    def row(self, name, row):
        """Return the stored form of one row, or None when it should not be stored."""
        patient, birth, shift = self.people[row["PATIENT"]]
        day = date.fromisoformat((row.get("START") or row.get("DATE"))[:10])
        age = min(day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day)), 90)
        if name == "observations":
            last = plain_value(row)
            if last is None and row["TYPE"] == "numeric" and row["VALUE"]:
                return None
        else:
            stop = date.fromisoformat(row["STOP"][:10]) if row["STOP"] else None
            last = (stop + shift).isoformat() if stop and stop >= day else None
        return patient, row["CODE"], (day + shift).isoformat(), last, age


def compare(folder, database, expected):
    """Print one line per file and return how many rows differ."""
    different = 0
    for name, sql in STORED.items():
        wanted = Counter(expected.row(name, row) for row in raw_rows(folder, name))
        del wanted[None]
        stored = Counter(database.execute(sql))
        missing, unexpected = (wanted - stored).total(), (stored - wanted).total()
        print(f"{name + '.csv':<18}{stored.total():>10,} rows stored, {missing} missing, {unexpected} unexpected")
        different += missing + unexpected
    return different


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    folder, key = parser.parse_args().data, secrets.token_bytes(32)
    with tempfile.TemporaryDirectory(prefix="clinical-rowcheck-") as output:
        build_private(folder, output, Pseudonymizer(key))
        database = sqlite3.connect(Path(output) / DATASET)
        try:
            different = compare(folder, database, Expected(folder, key))
        finally:
            database.close()
    return 1 if different else 0


if __name__ == "__main__":
    sys.exit(main())
