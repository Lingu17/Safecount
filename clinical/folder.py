"""The four files a dataset is built from, and the checks that a folder or an upload really has them."""

import csv
from pathlib import Path

from .errors import InputFolderError, UploadError

COLUMNS = {
    "patients": (
        "Id BIRTHDATE DEATHDATE SSN DRIVERS PASSPORT PREFIX FIRST LAST SUFFIX MAIDEN MARITAL RACE "
        "ETHNICITY GENDER ADDRESS"
    ).split(),
    "conditions": "START STOP PATIENT ENCOUNTER CODE DESCRIPTION".split(),
    "medications": "START STOP PATIENT PAYER ENCOUNTER CODE DESCRIPTION REASONCODE".split(),
    "observations": "DATE PATIENT ENCOUNTER CODE DESCRIPTION VALUE UNITS TYPE".split(),
}
FILES = {f"{name}.csv": name for name in COLUMNS}
LONGEST_HEADER = 64 * 1024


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


def header_problem(filename, line):
    """Explain why a file's first line is wrong for that file name, or return None."""
    name = FILES.get(filename)
    if name is None:
        return f"Not one of the four expected files: {', '.join(FILES)}."
    header = next(csv.reader([line.lstrip("\ufeff")]), [])
    complete = [other for other, columns in COLUMNS.items() if set(columns) <= set(header)]
    # Every conditions column also exists in medications, so the fullest match decides.
    likeliest = max(complete, key=lambda other: len(COLUMNS[other]), default=None)
    if likeliest == name:
        return None
    if likeliest:
        return f"This looks like {likeliest}.csv, not {filename}."
    missing = [column for column in COLUMNS[name] if column not in header]
    if len(missing) == len(COLUMNS[name]):
        return f"None of the expected columns were found. The first line should contain {', '.join(COLUMNS[name])}."
    return f"Missing column{'s' if len(missing) > 1 else ''}: {', '.join(missing)}."


def check_headers(headers):
    """Check the first line of each file. Return {file name: problem} for the files that cannot be used."""
    if not isinstance(headers, dict) or not all(isinstance(line, str) for line in headers.values()):
        raise UploadError("headers must map each file name to its first line")
    found = {filename: header_problem(filename, line[:LONGEST_HEADER]) for filename, line in headers.items()}
    return {filename: problem for filename, problem in found.items() if problem}
