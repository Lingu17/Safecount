"""Read the four CSV files, apply the cleaning rules and write the private dataset."""

import csv
import hashlib
import math
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from . import normalize as norm
from . import reference as ref
from . import store
from .errors import ClinicalError, InputFolderError
from .privacy import OLDEST_REPORTED_AGE, IdentityIndex

MIN_GROUP = 10
LONGEST_TEXT = 200
BATCH = 20_000

COLUMNS = {
    "patients": (
        "Id BIRTHDATE DEATHDATE SSN DRIVERS PASSPORT PREFIX FIRST LAST SUFFIX MAIDEN MARITAL RACE "
        "ETHNICITY GENDER ADDRESS"
    ).split(),
    "conditions": "START STOP PATIENT ENCOUNTER CODE DESCRIPTION".split(),
    "medications": "START STOP PATIENT PAYER ENCOUNTER CODE DESCRIPTION REASONCODE".split(),
    "observations": "DATE PATIENT ENCOUNTER CODE DESCRIPTION VALUE UNITS TYPE".split(),
}


class Person(NamedTuple):
    pid: int
    patient_id: str
    birth: date
    death: date | None
    shift: object


class Visit(NamedTuple):
    person: Person
    day: date
    shifted: str
    age: int


class Measure(NamedTuple):
    """Everything about a test and its written unit that is the same on every row."""

    target: str
    factor: tuple | None
    low: float
    high: float


class RowRejected(Exception):
    def __init__(self, rule, reason):
        super().__init__(rule)
        self.rule = rule
        self.reason = reason


def check_folder(folder):
    """Fail early, naming everything that is wrong with the folder at once."""
    problems = []
    for name, columns in COLUMNS.items():
        path = Path(folder) / f"{name}.csv"
        if not path.is_file():
            problems.append(f"{name}.csv is missing")
            continue
        with open(path, encoding="utf-8-sig", newline="") as handle:
            header = next(csv.reader(handle), [])
        missing = [column for column in columns if column not in header]
        if missing:
            problems.append(f"{name}.csv has no column {', '.join(missing)}")
    if problems:
        raise InputFolderError(f"cannot use {folder}: " + "; ".join(problems))


class Loader:
    """Holds the state shared by the four files while one dataset is built."""

    def __init__(self, folder, connection, pseudonymizer, today=None, progress=None):
        self.folder = Path(folder)
        self.db = connection
        self.ids = pseudonymizer
        self.today = today or date.today()
        self.progress = progress or (lambda stage, source=None, rows=0: None)
        self.identities = IdentityIndex()
        self.people = {}
        self.effects = Counter()
        self.rejected = []
        self.totals = {}
        self.names = defaultdict(Counter)
        self.units = dict(ref.REFERENCE_UNIT)
        # Rows from one visit sit together in the files, so a small cache avoids most repeat work.
        self._visit = lru_cache(maxsize=1024)(self._find_visit)
        self._id = lru_cache(maxsize=1024)(pseudonymizer.token)
        self._measure = lru_cache(maxsize=None)(self._find_measure)

    def run(self):
        self.db.executescript(store.FAST_BUILD + store.SCHEMA)
        self._load_patients()
        self._load("conditions", "diagnosis", self._diagnosis)
        self._load("medications", "prescription", self._prescription)
        self._load("observations", "lab", self._lab)
        self.progress("index")
        self._write_reference_tables()
        self.db.executescript(store.FIRST_EVENTS)
        self.db.commit()
        self.db.executescript(store.INDEXES)
        self._check_every_row_is_accounted_for()

    def _note(self, rule, source, rows=1):
        if rows:
            self.effects[rule, source] += rows

    def _reject(self, source, line, rule, reason, patient_id=None):
        self._note(rule, source)
        self.rejected.append((source, line, rule, reason, patient_id))

    def _rows(self, source):
        """Yield (line number, needed values) and reject repeats and broken rows on the way."""
        seen = set()
        read = 0
        self.progress("ingest", source, 0)
        with open(self.folder / f"{source}.csv", encoding="utf-8-sig", errors="replace", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader)
            wanted = [header.index(column) for column in COLUMNS[source]]
            for row in reader:
                read += 1
                if read % BATCH == 0:
                    self.progress("ingest", source, read)
                if len(row) != len(header):
                    self._reject(source, reader.line_num, "bad_shape", f"{len(row)} columns, expected {len(header)}")
                    continue
                digest = hashlib.blake2b("\x1f".join(row).encode(), digest_size=16).digest()
                if digest in seen:
                    self._reject(source, reader.line_num, "exact_repeat", "same values as an earlier row")
                    continue
                seen.add(digest)
                yield reader.line_num, [row[index] for index in wanted]
        self.progress("ingest", source, read)
        self.totals[source] = {"read": read}

    def _load_patients(self):
        accepted = {}
        for line, values in self._rows("patients"):
            row = dict(zip(COLUMNS["patients"], values))
            self.identities.add(row)
            try:
                birth, death = self._life(row, accepted)
            except RowRejected as err:
                self._reject("patients", line, err.rule, err.reason, self.ids.token("PT", row["Id"]))
                continue
            accepted[row["Id"]] = (row, birth, death)
            if not death:
                self._note("blank_optional", "patients")
        self._store_patients(accepted)

    def _life(self, row, accepted):
        if not row["Id"] or not row["BIRTHDATE"]:
            raise RowRejected("missing_field", "Id or BIRTHDATE is blank")
        if row["Id"] in accepted:
            raise RowRejected("repeated_patient", "Id was already loaded")
        birth = self._day(row["BIRTHDATE"], "BIRTHDATE")
        death = self._day(row["DEATHDATE"], "DEATHDATE") if row["DEATHDATE"] else None
        if death and death < birth:
            raise RowRejected("before_birth", "DEATHDATE is before BIRTHDATE")
        return birth, death

    def _store_patients(self, accepted):
        race_sizes = Counter(row["RACE"] for row, _, _ in accepted.values())
        rows = []
        # Numbering by made-up ID removes the original file order, which could link people back.
        order = sorted(accepted, key=lambda original: self.ids.token("PT", original))
        for pid, original in enumerate(order, 1):
            row, birth, death = accepted[original]
            person = Person(pid, self.ids.token("PT", original), birth, death, self.ids.shift(original))
            self.people[original] = person
            race = row["RACE"]
            if race != "other" and race_sizes[race] < MIN_GROUP:
                race = "other"
                self._note("rare_group_merged", "patients")
            full_name = " ".join(row[c] for c in ("PREFIX", "FIRST", "LAST", "SUFFIX", "MAIDEN") if row[c])
            rows.append((
                pid, person.patient_id, self.ids.token("NM", full_name), self.ids.token("AD", row["ADDRESS"]),
                self.ids.token("SS", row["SSN"]), self.ids.token("DL", row["DRIVERS"]),
                self.ids.token("PP", row["PASSPORT"]), row["GENDER"] or None, race or None,
                row["ETHNICITY"] or None, row["MARITAL"] or None, int(death is not None),
            ))
        self.db.executemany(f"INSERT INTO patient VALUES ({','.join('?' * 12)})", rows)
        self.totals["patients"]["stored"] = len(rows)

    def _load(self, source, table, clean):
        stored, batch, width = 0, [], {"diagnosis": 6, "prescription": 8, "lab": 8}[table]
        insert = f"INSERT INTO {table} VALUES ({','.join('?' * width)})"
        self._first_result, self._clashes, self._starts = {}, defaultdict(set), Counter()
        for line, values in self._rows(source):
            patient = values[COLUMNS[source].index("PATIENT")]
            try:
                batch.append(clean(*values))
            except RowRejected as err:
                known = self.people.get(patient)
                self._reject(source, line, err.rule, err.reason, known and known.patient_id)
                continue
            if len(batch) == BATCH:
                self.db.executemany(insert, batch)
                stored += len(batch)
                batch.clear()
        self.db.executemany(insert, batch)
        self.totals[source]["stored"] = stored + len(batch)
        self._count_clashes(source)

    def _count_clashes(self, source):
        repeats = sum(count - 1 for count in self._starts.values())
        self._note("overlapping_prescription", source, repeats)
        self._note("conflicting_result", source, sum(len(values) for values in self._clashes.values()))
        del self._first_result, self._clashes, self._starts

    def _compare_result(self, moment, number):
        first = self._first_result.setdefault(moment, number)
        if first != number:
            self._clashes[moment].update((first, number))

    def _day(self, text, field):
        day = norm.parse_day(text)
        if day is None:
            raise RowRejected("bad_date", f"{field} is not a real date")
        if day > self.today:
            raise RowRejected("future_date", f"{field} is in the future")
        return day

    def _find_visit(self, patient, start_text, field):
        person = self.people.get(patient)
        if person is None:
            raise RowRejected("unknown_patient", "PATIENT is not an accepted patient")
        day = self._day(start_text, field)
        if day < person.birth:
            raise RowRejected("before_birth", f"{field} is before the patient was born")
        age = min(norm.age_on(person.birth, day), OLDEST_REPORTED_AGE)
        return Visit(person, day, (day + person.shift).isoformat(), age)

    def _event(self, source, patient, code, start_text, field):
        """Run the checks every clinical row shares, then return the visit it belongs to."""
        if not patient or not code or not start_text:
            raise RowRejected("missing_field", f"PATIENT, CODE or {field} is blank")
        visit = self._visit(patient, start_text, field)
        if visit.person.death and visit.day > visit.person.death:
            self._note("after_death", source)
        return visit

    def _stop(self, source, person, start, stop_text):
        if not stop_text:
            self._note("blank_optional", source)
            return None
        stop = self._day(stop_text, "STOP")
        if stop < start:
            self._note("stop_before_start", source)
            return None
        return (stop + person.shift).isoformat()

    def _text(self, text, field):
        kind = self.identities.find(text)
        if kind:
            raise RowRejected("identity_in_text", f"{field} contains a {kind}")
        return text

    def _name(self, kind, code, description):
        names = self.names[kind, code] if (kind, code) in self.names else None
        if names is None or description not in names:
            self._text(code, "CODE")
            self._text(description, "DESCRIPTION")
            names = self.names[kind, code]
        names[description] += 1

    def _diagnosis(self, start, stop, patient, encounter, code, description):
        visit = self._event("conditions", patient, code, start, "START")
        stop_date = self._stop("conditions", visit.person, visit.day, stop)
        self._name("diagnosis", code, description)
        return visit.person.pid, code, visit.shifted, stop_date, visit.age, self._id("EN", encounter)

    def _prescription(self, start, stop, patient, payer, encounter, code, description, reason):
        visit = self._event("medications", patient, code, start, "START")
        stop_date = self._stop("medications", visit.person, visit.day, stop)
        self._name("drug", code, description)
        self._starts[visit.person.pid, start, code] += 1
        return (
            visit.person.pid, code, visit.shifted, stop_date, visit.age,
            self._id("EN", encounter), self._id("PY", payer), self._text(reason, "REASONCODE") or None,
        )

    def _lab(self, taken, patient, encounter, code, description, value, unit, kind):
        visit = self._event("observations", patient, code, taken, "DATE")
        number, text = None, None
        if not value:
            self._note("blank_optional", "observations")
        elif kind == "numeric":
            number, unit = self._number(code, value, unit)
            self._compare_result((visit.person.pid, taken, code), number)
        elif len(value) > LONGEST_TEXT:
            self._note("payload_withheld", "observations")
        else:
            text = self._text(value, "VALUE")
        if text is not None or number is None:
            unit = self._text(norm.standard_unit(unit), "UNITS")
        self._name("lab", code, description)
        return (
            visit.person.pid, code, visit.shifted, number, text, unit or None, visit.age,
            self._id("EN", encounter),
        )

    def _number(self, code, value, written_unit):
        try:
            number = float(value)
        except ValueError:
            number = math.nan
        if not math.isfinite(number):
            raise RowRejected("bad_number", "VALUE is not a number")
        unit = norm.standard_unit(written_unit)
        true_unit = norm.correct_label(code, number, unit) if (code, unit) in ref.MISLABELLED else unit
        measure = self._measure(code, true_unit)
        if measure.factor is None:
            raise RowRejected("unknown_unit", f"unit cannot be converted to {measure.target or 'no unit'}")
        if true_unit != measure.target:
            number = round(number * measure.factor[0] + measure.factor[1], 4)
        if not measure.low <= number <= measure.high:
            raise RowRejected("impossible_value", f"outside the possible range in {measure.target}")
        if true_unit != unit:
            self._note("unit_mislabelled", "observations")
        elif true_unit != measure.target:
            self._note("unit_converted", "observations")
        elif unit != written_unit:
            self._note("unit_spelling", "observations")
        return number, measure.target

    def _find_measure(self, code, unit):
        target = self.units.setdefault(code, unit)
        return Measure(target, norm.conversion(code, unit, target), *ref.POSSIBLE_RANGE.get(code, (-math.inf, math.inf)))

    def _write_reference_tables(self):
        concepts = []
        for (kind, code), names in self.names.items():
            # The most common wording wins; ties go to the alphabetically first.
            name = min(names, key=lambda text: (-names[text], text))
            if kind == "drug":
                ingredients = norm.drug_ingredients(name)
                name = " / ".join(ingredients)
                self.db.executemany("INSERT INTO drug_ingredient VALUES (?, ?)", [(i, code) for i in ingredients])
            name = ref.PLAIN_NAMES.get(code, name)
            concepts.append((kind, code, name, self.units.get(code) if kind == "lab" else None))
        self.db.executemany("INSERT INTO concept VALUES (?, ?, ?, ?)", concepts)
        self.db.executemany("INSERT INTO rejected_row VALUES (?, ?, ?, ?, ?)", self.rejected)
        self.db.executemany(
            "INSERT INTO rule_effect VALUES (?, ?, ?)",
            [(rule, source, rows) for (rule, source), rows in self.effects.items() if rows],
        )

    def _check_every_row_is_accounted_for(self):
        dropped = Counter(row[0] for row in self.rejected)
        for source, total in self.totals.items():
            total["rejected"] = dropped[source]
            if total["read"] != total["stored"] + total["rejected"]:
                raise ClinicalError(f"{source}: {total} does not add up, so the dataset was not published")
