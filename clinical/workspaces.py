"""Datasets uploaded in the browser. Each has its own database, secret key and question memory."""

import csv
import json
import logging
import os
import secrets
import shutil
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from .cohort import funnel, open_read_only
from .disclosure import MIN_COUNT
from .errors import ClinicalError, DatasetNotFound, UploadError
from .ingest import COLUMNS
from .pipeline import ACCURACY, ATTACKS, DATASET, LEDGER, REPORT, build_private, read_report
from .privacy import Pseudonymizer
from .question import RESEARCH_QUESTION, parse_question
from .rawcheck import raw_answer
from .served import ServedDataset

DEFAULT = "default"
FILES = {f"{name}.csv": name for name in COLUMNS}
LONGEST_NAME = 60
LONGEST_HEADER = 64 * 1024
MAX_FILE_BYTES = 1024**3
ABANDONED_AFTER = 15 * 60

UPLOADING, QUEUED, PROCESSING, READY, FAILED = "uploading", "queued", "processing", "ready", "failed"
log = logging.getLogger(__name__)


class Cancelled(Exception):
    """The dataset was deleted, or the server stopped, while it was being built."""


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


def _same_answer_as_raw(folder, database):
    """Compare the main count with the raw files. None means the raw files were too broken for the plain check."""
    try:
        raw = raw_answer(folder)
    except (KeyError, TypeError, ValueError):
        return None
    dataset = open_read_only(database)
    try:
        return len(funnel(dataset, parse_question(RESEARCH_QUESTION))[-1][1]) == raw
    finally:
        dataset.close()


class Workspace:
    """The state of one upload, from the first file to ready or failed."""

    def __init__(self, name):
        self.id = secrets.token_hex(6)
        self.name = name
        self.created_at = datetime.now(UTC).isoformat(timespec="seconds")
        self.status, self.error = UPLOADING, None
        self.rows, self.stages = {}, []
        self.report, self.verified = None, None
        self.cancelled = threading.Event()
        self.touched = self._stage_began = time.monotonic()

    @classmethod
    def saved(cls, facts):
        workspace = cls(facts["name"])
        for field in ("id", "created_at", "rows", "stages", "report", "verified"):
            setattr(workspace, field, facts[field])
        workspace.status = READY
        return workspace

    def advance(self, stage, source=None, rows=0):
        """Record progress. The loader calls this often, so it is also where a cancelled build stops."""
        if self.cancelled.is_set():
            raise Cancelled
        if not self.stages or self.stages[-1]["stage"] != stage:
            self.end_stage()
            self.stages.append({"stage": stage, "seconds": None})
        if source:
            self.rows[source] = rows

    def end_stage(self):
        now = time.monotonic()
        if self.stages:
            self.stages[-1]["seconds"] = round(now - self._stage_began, 1)
        self._stage_began = now

    def facts(self):
        return {field: getattr(self, field) for field in ("id", "name", "created_at", "rows", "stages", "report", "verified")}

    def describe(self):
        stages = [dict(stage) for stage in self.stages]
        if stages and stages[-1]["seconds"] is None:
            stages[-1]["elapsed"] = round(time.monotonic() - self._stage_began, 1)
        return {
            "id": self.id, "name": self.name, "status": self.status, "error": self.error, "created_at": self.created_at,
            "rows": dict(self.rows), "stages": stages, "verified": self.verified, "removable": True,
            "patients": self.report["files"]["patients"]["stored"] if self.report else None,
        }


class Workspaces:
    """Every dataset the server can answer from: the command-line one and the uploaded ones."""

    def __init__(self, folder, default_output):
        self._folder, self._default_output = Path(folder), Path(default_output)
        self._folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._served = {}
        self._uploads = {}
        # One build at a time keeps memory use flat and leaves the computer responsive.
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="build")
        self._recover()
        self._has_default = all((self._default_output / name).is_file() for name in (DATASET, REPORT))
        if self._has_default:
            self.get(DEFAULT)

    def _path(self, dataset_id, ending):
        return self._folder / f"{dataset_id}.{ending}"

    def _recover(self):
        """Load finished datasets, and erase whatever an interrupted upload or build left behind."""
        for path in self._folder.glob("*.json"):
            facts = json.loads(path.read_text(encoding="utf-8"))
            self._uploads[facts["id"]] = Workspace.saved(facts)
        for path in self._folder.glob("*.work"):
            shutil.rmtree(path)
        for path in self._folder.glob("*.db"):
            if path.name.split(".")[0] not in self._uploads:
                path.unlink()

    def list(self):
        with self._lock:
            self._drop_abandoned()
            shown = [workspace.describe() for workspace in self._uploads.values() if not workspace.cancelled.is_set()]
        shown.sort(key=lambda dataset: dataset["created_at"])
        return ([self._describe_default()] if self._has_default else []) + shown

    def _describe_default(self):
        facts = self.get(DEFAULT).overview
        rows = {name: total["read"] for name, total in facts["files"].items()}
        return {
            "id": DEFAULT, "name": facts["name"], "status": READY, "error": None, "created_at": None, "rows": rows,
            "stages": [], "verified": facts["verified"], "removable": False, "patients": facts["patients"],
        }

    def _drop_abandoned(self):
        for workspace in list(self._uploads.values()):
            if workspace.status == UPLOADING and time.monotonic() - workspace.touched > ABANDONED_AFTER:
                self._forget(workspace)

    def get(self, dataset_id):
        """Return the open dataset, opening it on first use."""
        with self._lock:
            if dataset_id not in self._served:
                self._served[dataset_id] = self._open(dataset_id)
            return self._served[dataset_id]

    def _open(self, dataset_id):
        if dataset_id == DEFAULT:
            if not self._has_default:
                raise DatasetNotFound("there is no dataset yet, upload one first")
            report = read_report(self._default_output)
            attacks, accuracy = (self._saved(name) for name in (ATTACKS, ACCURACY))
            dataset = open_read_only(self._default_output / DATASET)
            name, verified = report.get("folder", "Default dataset"), report.get("matches_raw_files")
            return ServedDataset(name, report, dataset, self._default_output / LEDGER, attacks or (), verified, accuracy)
        workspace = self._find(dataset_id)
        if workspace.status != READY:
            raise DatasetNotFound("this dataset is not ready yet")
        dataset = open_read_only(self._path(dataset_id, "db"))
        ledger = self._path(dataset_id, "ledger.db")
        return ServedDataset(workspace.name, workspace.report, dataset, ledger, verified=workspace.verified)

    def _saved(self, name):
        path = self._default_output / name
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def _find(self, dataset_id):
        workspace = self._uploads.get(dataset_id)
        if workspace is None or workspace.cancelled.is_set():
            raise DatasetNotFound("there is no such dataset, it may have been deleted")
        return workspace

    def create(self, name, headers):
        """Accept a new dataset if its name is free and all four first lines are right."""
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > LONGEST_NAME or not name.isprintable():
            raise UploadError(f"give the dataset a name of 1 to {LONGEST_NAME} characters")
        problems = check_headers(headers)
        problems |= {filename: "This file is missing." for filename in FILES if filename not in headers}
        if problems:
            raise UploadError("some files cannot be used", problems)
        name = name.strip()
        with self._lock:
            if name.casefold() in {dataset["name"].casefold() for dataset in self.list()}:
                raise UploadError(f"there is already a dataset called {name}")
            workspace = Workspace(name)
            (self._path(workspace.id, "work") / "raw").mkdir(parents=True)
            self._uploads[workspace.id] = workspace
        return workspace.describe()

    async def receive(self, dataset_id, filename, chunks):
        """Save one raw file. The build is queued when the fourth arrives; any failure erases the upload."""
        workspace = self._find(dataset_id)
        if workspace.status != UPLOADING or filename not in FILES:
            raise UploadError("this dataset is not waiting for that file")
        raw = self._path(dataset_id, "work") / "raw"
        try:
            await self._save(workspace, raw / f"{filename}.part", chunks)
            os.replace(raw / f"{filename}.part", raw / filename)
            self._check_saved(raw / filename)
        except BaseException as err:
            self._forget(workspace)
            if isinstance(err, OSError):
                raise UploadError(f"{filename} could not be saved, check the free disk space") from err
            raise
        if all((raw / expected).is_file() for expected in FILES):
            workspace.status = QUEUED
            self._worker.submit(self._build, workspace)
        return workspace.describe()

    async def _save(self, workspace, path, chunks):
        size = 0
        with open(path, "wb") as handle:
            async for chunk in chunks:
                size += len(chunk)
                if size > MAX_FILE_BYTES:
                    raise UploadError(f"files can be at most {MAX_FILE_BYTES // 1024**2:,} MB")
                handle.write(chunk)
                workspace.touched = time.monotonic()

    def _check_saved(self, path):
        with open(path, "rb") as handle:
            line = handle.readline(LONGEST_HEADER).decode("utf-8", "replace").rstrip("\r\n")
        problem = header_problem(path.name, line)
        if problem:
            raise UploadError("some files cannot be used", {path.name: problem})

    def _build(self, workspace):
        """Run the same pipeline as the command line. Failure of any kind leaves no data behind."""
        workspace.status = PROCESSING
        try:
            report, verified = self._run_pipeline(workspace)
            self._activate(workspace, report, verified)
        except Cancelled:
            self._forget(workspace)
        except (ClinicalError, csv.Error) as err:
            self._fail(workspace, str(err))
        except Exception as err:
            # The message of an unexpected error may quote a raw value, so only its place is logged.
            place = traceback.extract_tb(err.__traceback__)[-1]
            log.error("build failed: %s at %s:%s", type(err).__name__, Path(place.filename).name, place.lineno)
            self._fail(workspace, "Processing stopped because of an unexpected error. The server window shows where.")

    def _run_pipeline(self, workspace):
        work = self._path(workspace.id, "work")
        try:
            # This key is never written down, so nobody can recreate or link the made-up IDs.
            key = Pseudonymizer(secrets.token_bytes(32))
            report = build_private(work / "raw", work / "out", key, workspace.advance)
            if report["files"]["patients"]["stored"] < MIN_COUNT:
                raise ClinicalError(f"The dataset needs at least {MIN_COUNT} usable patients, because smaller groups are always withheld.")
            workspace.advance("verify")
            verified = _same_answer_as_raw(work / "raw", work / "out" / DATASET)
            os.replace(work / "out" / DATASET, self._path(workspace.id, "db"))
        finally:
            shutil.rmtree(work)
        return report, verified

    def _activate(self, workspace, report, verified):
        # delete() takes the same lock, so a dataset is either cancelled before this or erased after it.
        with self._lock:
            if workspace.cancelled.is_set():
                raise Cancelled
            workspace.end_stage()
            workspace.report, workspace.verified = report, verified
            self._path(workspace.id, "json").write_text(json.dumps(workspace.facts()), encoding="utf-8")
            workspace.status = READY

    def _fail(self, workspace, message):
        with self._lock:
            if workspace.cancelled.is_set():
                self._forget(workspace)
                return
            workspace.end_stage()
            self._path(workspace.id, "db").unlink(missing_ok=True)
            workspace.error, workspace.status = message, FAILED

    def _forget(self, workspace):
        """Erase every file of a dataset. The description goes first, so a restart finishes a failed erase."""
        with self._lock:
            served = self._served.pop(workspace.id, None)
            if served:
                served.close()
            for ending in ("json", "db", "ledger.db"):
                self._path(workspace.id, ending).unlink(missing_ok=True)
            work = self._path(workspace.id, "work")
            if work.exists():
                shutil.rmtree(work)
            self._uploads.pop(workspace.id, None)

    def delete(self, dataset_id):
        """Delete an uploaded dataset. One still being built stops at its next progress report."""
        if dataset_id == DEFAULT:
            raise UploadError("the default dataset cannot be deleted here")
        with self._lock:
            workspace = self._find(dataset_id)
            if workspace.status in (QUEUED, PROCESSING):
                workspace.cancelled.set()
            else:
                self._forget(workspace)

    def close(self):
        for workspace in list(self._uploads.values()):
            if workspace.status in (QUEUED, PROCESSING):
                workspace.cancelled.set()
        self._worker.shutdown(wait=True)
        for served in self._served.values():
            served.close()
