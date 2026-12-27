"""One published dataset, open for questions. Nothing here can reach another dataset."""

import threading

from . import __version__
from .cohort import everyone
from .disclosure import MIN_COUNT, Gate
from .errors import DatasetNotFound
from .question import RESEARCH_QUESTION
from .rules import RULES

_CONCEPTS = """
SELECT 'drug' AS kind, name AS code, name, NULL AS unit FROM first_event
    WHERE kind = 'drug' GROUP BY name HAVING COUNT(*) >= :least
UNION ALL
SELECT 'diagnosis', code, concept.name, NULL FROM concept
    WHERE kind = 'diagnosis' AND :least <=
        (SELECT COUNT(*) FROM first_event WHERE first_event.kind = 'diagnosis' AND first_event.name = concept.code)
UNION ALL
SELECT 'lab', code, concept.name, concept.unit FROM concept
    WHERE kind = 'lab' AND :least <=
        (SELECT COUNT(DISTINCT pid) FROM lab WHERE lab.code = concept.code AND lab.value IS NOT NULL)
ORDER BY 1, 3
"""


def _overview(name, report, dataset, attacks, verified, accuracy):
    rules = [effect | RULES[effect["rule"]]._asdict() for effect in report["rules"]]
    return {
        "name": name,
        "patients": len(everyone(dataset)),
        "min_count": MIN_COUNT,
        "version": __version__,
        "files": report["files"],
        "rules": sorted(rules, key=lambda rule: -rule["rows"]),
        "seconds": report["seconds"],
        "leak_scan": report["leak_scan"],
        "dataset": report["dataset"],
        "verified": verified,
        # A comparison made with an earlier build says nothing about this one.
        "accuracy": accuracy if accuracy and accuracy["dataset"] == report["dataset"] else None,
        "attacks": attacks,
        "research_question": RESEARCH_QUESTION,
    }


class ServedDataset:
    def __init__(self, name, report, dataset, ledger_path, attacks=(), verified=None, accuracy=None):
        self._dataset = dataset
        self._gate = Gate(dataset, ledger_path, report["dataset"])
        self._lock = threading.Lock()
        self._closed = False
        # Codes held by fewer than 10 patients are left out, because listing one admits it exists.
        rows = dataset.execute(_CONCEPTS, {"least": MIN_COUNT})
        self.concepts = [dict(zip(("kind", "code", "name", "unit"), row)) for row in rows]
        self.overview = _overview(name, report, dataset, list(attacks), verified, accuracy)

    def _use(self, action, *arguments):
        """Run one gate action. The lock means a dataset is never deleted halfway through an answer."""
        with self._lock:
            if self._closed:
                raise DatasetNotFound("this dataset has been deleted")
            return action(*arguments)

    def ask(self, question):
        return self._use(self._gate.ask, question)

    def break_down(self, question, by):
        return self._use(self._gate.break_down, question, by)

    def recent(self):
        return self._use(self._gate.recent)

    def close(self):
        with self._lock:
            if not self._closed:
                self._closed = True
                self._gate.close()
                self._dataset.close()
