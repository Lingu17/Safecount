"""Decide what may be said about a cohort. Every number that leaves the system passes here."""

import hashlib
import json
import sqlite3
import threading
from datetime import UTC, datetime

from . import __version__
from .cohort import everyone, funnel

MIN_COUNT = 10
ROUND_TO = 10

ANSWERED, ROUNDED, REFUSED = "answered", "rounded", "refused"

MESSAGES = {
    ANSWERED: None,
    ROUNDED: "Rounded to the nearest 10. The exact count, set beside an earlier answer, would describe fewer than 10 people.",
    REFUSED: "Fewer than 10 patients match, so no count is given.",
}

_LEDGER = """
CREATE TABLE IF NOT EXISTS release (cohort BLOB PRIMARY KEY, size INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS query_log (
    id INTEGER PRIMARY KEY, asked_at TEXT NOT NULL, question TEXT NOT NULL, outcome TEXT NOT NULL
);
"""


def _pack(cohort):
    bits = 0
    for pid in cohort:
        bits |= 1 << pid
    return bits


class Gate:
    """Remembers every cohort already counted, and refuses numbers that would expose a small group.

    A count is exact only when the cohort has at least 10 people and no earlier cohort sits
    inside it, or around it, with a gap of 1 to 9 people. Subtracting those two counts would
    describe that gap.
    """

    # ONCALL_NOTE: if ordinary questions keep coming back rounded, the ledger is full of close
    # cohorts from earlier questions. Rebuilding the dataset starts a new, empty ledger.
    def __init__(self, dataset, ledger_path, dataset_id):
        self._dataset = dataset
        self._dataset_id = dataset_id
        self._ledger = sqlite3.connect(ledger_path, check_same_thread=False)
        self._ledger.executescript(_LEDGER)
        self._lock = threading.Lock()
        self._everyone = _pack(everyone(dataset))
        rows = self._ledger.execute("SELECT cohort FROM release")
        self._released = {int.from_bytes(row[0], "big") for row in rows} | {self._everyone}

    def ask(self, question):
        """Answer a question with counts that are safe to publish, and log it."""
        with self._lock:
            steps = [(applied, _pack(cohort)) for applied, cohort in funnel(self._dataset, question)]
            outcome, count = self._decide(steps[-1][1])
            shown = [self._step(applied, cohort) for applied, cohort in steps[:-1]] if outcome != REFUSED else []
            self._log(question, outcome)
        return {"outcome": outcome, "count": count, "message": MESSAGES[outcome], "steps": shown, "receipt": self._receipt(question)}

    def _receipt(self, question):
        """Identify the question, data and code. It never covers the count, which could be guessed from it."""
        parts = {"question": question.fingerprint(), "dataset": self._dataset_id, "version": __version__}
        return parts | {"id": hashlib.sha256("|".join(parts.values()).encode()).hexdigest()[:16]}

    def _decide(self, cohort):
        size = cohort.bit_count()
        if size < MIN_COUNT:
            return REFUSED, None
        if any(self._exposes(cohort, earlier) for earlier in self._released):
            return ROUNDED, (size + ROUND_TO // 2) // ROUND_TO * ROUND_TO
        self._remember(cohort, size)
        return ANSWERED, size

    @staticmethod
    def _exposes(cohort, earlier):
        gap = cohort ^ earlier
        nested = cohort & earlier in (cohort, earlier)
        return nested and 0 < gap.bit_count() < MIN_COUNT

    def _step(self, applied, cohort):
        outcome, count = self._decide(cohort)
        return {"applied": applied, "count": count if outcome == ANSWERED else None}

    def _remember(self, cohort, size):
        if cohort in self._released:
            return
        self._released.add(cohort)
        packed = cohort.to_bytes((cohort.bit_length() + 7) // 8, "big")
        self._ledger.execute("INSERT OR IGNORE INTO release VALUES (?, ?)", (packed, size))
        self._ledger.commit()

    def _log(self, question, outcome):
        asked_at = datetime.now(UTC).isoformat(timespec="seconds")
        self._ledger.execute(
            "INSERT INTO query_log (asked_at, question, outcome) VALUES (?, ?, ?)",
            (asked_at, question.as_json(), outcome),
        )
        self._ledger.commit()

    def recent(self, limit=50):
        with self._lock:
            rows = self._ledger.execute(
                "SELECT id, asked_at, question, outcome FROM query_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{"id": r[0], "asked_at": r[1], "question": json.loads(r[2]), "outcome": r[3]} for r in rows]

    def close(self):
        self._ledger.close()
