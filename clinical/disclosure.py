"""Decide what may be said about a cohort. Every number that leaves the system passes here."""

import hashlib
import json
import sqlite3
import threading
from datetime import UTC, datetime

from . import __version__
from .cohort import everyone, funnel, groups
from .equations import Equations

# The smallest group that may be counted. Every check, message and page reads it from here.
MIN_COUNT = 10
ROUND_TO = 10

ANSWERED, ROUNDED, REFUSED = "answered", "rounded", "refused"
BROKEN_DOWN = "broken down"

MESSAGES = {
    ANSWERED: None,
    ROUNDED: f"Approximate, because the exact count and an earlier answer would together describe fewer than {MIN_COUNT} people.",
    REFUSED: f"Fewer than {MIN_COUNT} patients match, so no count is given.",
}
COMBINED = f"Combined with earlier answers, any number here could describe fewer than {MIN_COUNT} people, so none is given."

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

    A count is exact only when the cohort has at least 10 people and publishing it would not let
    anyone work out the size of a group of 1 to 9, whether by subtracting one earlier count or by
    combining many of them.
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
        self._released = {self._everyone}
        # A count that is unsafe now stays unsafe, because later answers only add to what is known.
        self._unsafe = set()
        self._equations = Equations(self._everyone, MIN_COUNT).with_count(self._everyone)
        for (packed,) in rows:
            cohort = int.from_bytes(packed, "big")
            self._released.add(cohort)
            self._equations = self._equations.with_count(cohort)

    def ask(self, question):
        """Answer a question with counts that are safe to publish, and log it."""
        with self._lock:
            steps = [(applied, _pack(cohort)) for applied, cohort in funnel(self._dataset, question)]
            outcome, count, message = self._decide(steps[-1][1])
            shown = [self._step(applied, cohort) for applied, cohort in steps[:-1]] if outcome != REFUSED else []
            self._log(question, outcome)
        return {"outcome": outcome, "count": count, "message": message, "steps": shown, "receipt": self._receipt(question)}

    def break_down(self, question, by):
        """Split a cohort by sex, race or age. Every group passes the same checks as any question."""
        with self._lock:
            cohort = _pack(funnel(self._dataset, question)[-1][1])
            whole, _, message = self._decide(cohort)
            if whole == REFUSED:
                self._log(question, REFUSED)
                return {"outcome": REFUSED, "message": message, "groups": []}
            shown = []
            for name, members in groups(self._dataset, question, by):
                outcome, count, _ = self._decide(cohort & _pack(members))
                shown.append({"group": name, "outcome": outcome, "count": count})
            self._log(question, BROKEN_DOWN)
        return {"outcome": BROKEN_DOWN, "message": None, "groups": shown}

    def _receipt(self, question):
        """Identify the question, data and code. It never covers the count, which could be guessed from it."""
        parts = {"question": question.fingerprint(), "dataset": self._dataset_id, "version": __version__}
        return parts | {"id": hashlib.sha256("|".join(parts.values()).encode()).hexdigest()[:16]}

    def _decide(self, cohort):
        """Return (outcome, count, message) for one cohort, and remember it if the count is exact."""
        size = cohort.bit_count()
        if size < MIN_COUNT:
            return REFUSED, None, MESSAGES[REFUSED]
        if cohort in self._released:
            return ANSWERED, size, None
        about = self._approximate(cohort)
        if about is not None:
            return ROUNDED, about, MESSAGES[ROUNDED]
        if cohort in self._unsafe:
            return REFUSED, None, COMBINED
        after = self._equations.with_count(cohort)
        if after.expose_a_small_group():
            self._unsafe.add(cohort)
            return REFUSED, None, COMBINED
        self._equations = after
        self._remember(cohort, size)
        return ANSWERED, size, None

    def _approximate(self, cohort):
        """Return a rounded count if an earlier cohort is 1 to 9 people away, otherwise None.

        Rounding the real size can give it away: after an exact 46, a 45 shown as 50 can only be 45.
        So the number is worked out from the earlier counts around this one, never from its own size.
        """
        size = cohort.bit_count()
        above = min(earlier.bit_count() for earlier in self._released if cohort & earlier == cohort)
        below = max((earlier.bit_count() for earlier in self._released if cohort & earlier == earlier), default=0)
        if above - size >= MIN_COUNT and size - below >= MIN_COUNT:
            return None
        if below and above - below < 2 * MIN_COUNT - 1:
            nearest = (above + below) // 2
        else:
            nearest = above if above - size < MIN_COUNT else below
        return (nearest + ROUND_TO // 2) // ROUND_TO * ROUND_TO

    def _step(self, applied, cohort):
        outcome, count, _ = self._decide(cohort)
        return {"applied": applied, "count": count if outcome == ANSWERED else None}

    def _remember(self, cohort, size):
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
