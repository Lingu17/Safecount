"""One run: load, clean, make private, prove nothing leaked, publish, answer."""

import csv
import hashlib
import json
import os
import sqlite3
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .cohort import open_read_only
from .disclosure import MIN_COUNT, Gate
from .errors import ClinicalError, LeakError
from .ingest import Loader, check_folder
from .privacy import Pseudonymizer, load_or_create_key, scan_database, scan_file
from .question import RESEARCH_QUESTION, parse_question
from .rawcheck import raw_answer

DATASET, REPORT, REJECTED, LEDGER = "clinical.db", "run_report.json", "rejected_rows.csv", "ledger.db"
ATTACKS, ACCURACY = "attack_report.json", "accuracy_report.json"


def build(folder, output, key_file):
    """Build and publish the dataset with the key that keeps made-up IDs stable between runs."""
    check_folder(folder)
    return build_private(folder, output, Pseudonymizer(load_or_create_key(key_file)))


def _no_progress(stage, source=None, rows=0):
    """The command line prints one report at the end, so it ignores progress."""


def build_private(folder, output, pseudonymizer, progress=_no_progress):
    """Build and publish the dataset. Nothing is published unless every check passes."""
    check_folder(folder)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    drafts = {name: output / f"{name}.draft" for name in (DATASET, REPORT, REJECTED)}
    _discard(drafts.values())
    try:
        report = _write_drafts(folder, drafts, pseudonymizer, progress)
        _publish(output, drafts)
    finally:
        _discard(drafts.values())
    return report


def _write_drafts(folder, drafts, pseudonymizer, progress):
    started = time.perf_counter()
    connection = sqlite3.connect(drafts[DATASET])
    try:
        loader = Loader(folder, connection, pseudonymizer, progress=progress)
        loader.run()
        loaded = time.perf_counter()
        progress("leak_check")
        _write_rejected(drafts[REJECTED], loader.rejected)
        values, findings = scan_database(connection, loader.identities)
    finally:
        connection.close()
    report = {
        "folder": Path(folder).resolve().name,
        "files": loader.totals,
        "rules": [{"rule": rule, "source": source, "rows": rows} for (rule, source), rows in sorted(loader.effects.items())],
        "seconds": {"load": round(loaded - started, 1), "leak_scan": round(time.perf_counter() - loaded, 1)},
        "leak_scan": {"values_checked": values, "found": 0},
        "dataset": _fingerprint(drafts[DATASET]),
    }
    drafts[REPORT].write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name in (REJECTED, REPORT):
        findings += scan_file(drafts[name], loader.identities)[1]
    if findings:
        raise LeakError(f"{len(findings)} original identifiers reached the output, nothing was published: {findings[:5]}")
    return report


def _write_rejected(path, rejected):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("source", "line", "rule", "reason", "patient_id"))
        writer.writerows(rejected)


def _fingerprint(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _publish(output, drafts):
    try:
        # Earlier answers describe the earlier dataset, so the ledger starts again with the new one.
        (output / LEDGER).unlink(missing_ok=True)
        for name, draft in drafts.items():
            os.replace(draft, output / name)
    except PermissionError as err:
        raise ClinicalError(f"{output} is in use. Stop 'python -m clinical serve' and run again.") from err


def _discard(paths):
    for path in paths:
        path.unlink(missing_ok=True)


def read_report(output):
    path = Path(output) / REPORT
    if not path.is_file() or not (Path(output) / DATASET).is_file():
        raise ClinicalError(f"no dataset in {output}. Run 'python -m clinical run --data <folder>' first.")
    return json.loads(path.read_text(encoding="utf-8"))


def open_gate(output):
    """Open a published dataset. Return (read-only connection, privacy gate)."""
    report = read_report(output)
    dataset = open_read_only(Path(output) / DATASET)
    return dataset, Gate(dataset, Path(output) / LEDGER, report["dataset"])


def ask(output, question):
    """Put one question through the privacy gate of a published dataset."""
    dataset, gate = open_gate(output)
    try:
        return gate.ask(question)
    finally:
        gate.close()
        dataset.close()


def run(folder, output, key_file):
    """Build the dataset while a second process answers the same question from the raw files."""
    check_folder(folder)
    with ProcessPoolExecutor(max_workers=1) as pool:
        second_opinion = pool.submit(raw_answer, folder)
        report = build(folder, output, key_file)
        answer = ask(output, parse_question(RESEARCH_QUESTION))
        raw = second_opinion.result()
    report["matches_raw_files"] = agrees(answer, raw)
    (Path(output) / REPORT).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report, answer, raw


def agrees(answer, raw):
    """Compare the published answer with the raw count without printing a small raw count."""
    if raw < MIN_COUNT:
        return answer["count"] is None
    return answer["count"] == raw
