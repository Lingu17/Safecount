"""Ask many random questions of the private dataset and of the raw files, and compare.

The raw side is written the slow, obvious way and shares no cleaning code with the pipeline.
Usage: python tools/audit.py --data <folder> [--output output] [--questions 1500] [--seed 7]
"""

import argparse
import csv
import operator
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clinical.cohort import funnel, open_read_only
from clinical.pipeline import DATASET
from clinical.question import parse_question

DRUGS = ("metformin", "lisinopril", "simvastatin", "amlodipine", "hydrochlorothiazide", "clopidogrel", "digoxin",
         "warfarin", "furosemide", "acetaminophen", "fluticasone", "naproxen", "nitroglycerin")
# Tests whose units the pipeline never converts, so raw values can be compared as written.
LABS = ("4548-4", "2339-0", "6299-2", "2947-0", "2093-3", "2571-8", "8480-6", "8462-4", "39156-5", "29463-7", "8302-2", "718-7")
COMPARE = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le, "=": operator.eq}


def rows(folder, name):
    with open(folder / f"{name}.csv", encoding="utf-8-sig", newline="") as handle:
        yield from csv.DictReader(handle)


class RawFiles:
    def __init__(self, folder):
        self.people = {row["Id"]: (row["BIRTHDATE"], row["GENDER"]) for row in rows(folder, "patients")}
        self.events = {kind: defaultdict(lambda: defaultdict(list)) for kind in ("diagnosis", "drug", "lab")}
        for row in rows(folder, "conditions"):
            self.events["diagnosis"][row["CODE"]][row["PATIENT"]].append((row["START"][:10], None))
        for row in rows(folder, "medications"):
            for name in DRUGS:
                if name in row["DESCRIPTION"].lower():
                    self.events["drug"][name][row["PATIENT"]].append((row["START"][:10], None))
        for row in rows(folder, "observations"):
            if row["CODE"] in LABS and row["VALUE"]:
                self.events["lab"][row["CODE"]][row["PATIENT"]].append((row["DATE"][:10], float(row["VALUE"])))

    def count(self, question):
        start = question["start"]
        first = {patient: min(events)[0] for patient, events in self.events[start["kind"]][start["name"]].items()}
        matching = {patient for patient, day in first.items() if start["min_age"] <= self.age(patient, day) <= start["max_age"]}
        for criterion in question["criteria"]:
            has = {patient for patient in matching if self.meets(patient, first[patient], criterion)}
            matching = matching - has if criterion["exclude"] else has
        return len(matching)

    def age(self, patient, day):
        birth = self.people[patient][0]
        return min(int(day[:4]) - int(birth[:4]) - (day[5:] < birth[5:]), 90)

    def meets(self, patient, first, criterion):
        if criterion["kind"] == "sex":
            return self.people[patient][1] == criterion["name"]
        in_time = {"any": lambda day: True, "before": lambda day: day < first, "after": lambda day: day > first}[criterion["when"]]
        for day, value in self.events[criterion["kind"]][criterion["name"]].get(patient, ()):
            if in_time(day) and (value is None or COMPARE[criterion["compare"]](value, criterion["value"])):
                return True
        return False


def random_question(rng, raw):
    common = [code for code, patients in raw.events["diagnosis"].items() if len(patients) >= 30]
    names = {"drug": DRUGS, "diagnosis": common, "lab": LABS, "sex": "FM"}
    kind = rng.choice(["drug", "diagnosis"])
    start = {"kind": kind, "name": rng.choice(names[kind]), "min_age": rng.choice([0, 18, 45]), "max_age": rng.choice([64, 80, 90])}
    criteria = []
    for _ in range(rng.randint(0, 3)):
        kind = rng.choice(["lab", "lab", "drug", "diagnosis", "sex"])
        criterion = {"kind": kind, "name": rng.choice(names[kind]), "exclude": rng.random() < 0.25,
                     "when": "any" if kind == "sex" else rng.choice(["any", "before", "after"])}
        if kind == "lab":
            seen = rng.choice(list(raw.events["lab"][criterion["name"]].values()))
            criterion |= {"compare": rng.choice(list(COMPARE)), "value": rng.choice(seen)[1]}
        criteria.append(criterion)
    return {"start": start, "criteria": criteria}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--questions", type=int, default=1500)
    parser.add_argument("--seed", type=int, default=7)
    options = parser.parse_args()
    raw, rng = RawFiles(options.data), random.Random(options.seed)
    dataset = open_read_only(options.output / DATASET)
    different = large = 0
    for _ in range(options.questions):
        question = random_question(rng, raw)
        found = len(funnel(dataset, parse_question(question))[-1][1])
        large += found >= 10
        different += found != raw.count(question)
    dataset.close()
    print(f"{options.questions} random questions, {large} matching 10 or more patients, {different} different answers")
    return 1 if different else 0


if __name__ == "__main__":
    sys.exit(main())
