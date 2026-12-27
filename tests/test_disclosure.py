"""The privacy gate, including an attacker that asks random questions and subtracts the answers."""

import random
import sqlite3
from itertools import combinations

import pytest

from clinical import disclosure
from clinical.question import RESEARCH_QUESTION, parse_question


class Scripted:
    """A gate whose cohorts we choose, so the arithmetic can be checked exactly."""

    def __init__(self, monkeypatch, people, ledger=":memory:"):
        monkeypatch.setattr(disclosure, "everyone", lambda _: frozenset(people))
        monkeypatch.setattr(disclosure, "funnel", lambda _, cohorts: [(i, frozenset(c)) for i, c in enumerate(cohorts.steps)])
        self.gate = disclosure.Gate(None, ledger, "dataset")

    def ask(self, *steps):
        return self.gate.ask(Steps(steps))


class Steps:
    def __init__(self, steps):
        self.steps = steps

    def as_json(self):
        return "{}"

    def fingerprint(self):
        return "question"


@pytest.fixture
def scripted(monkeypatch):
    return Scripted(monkeypatch, range(1, 201))


@pytest.mark.parametrize("size, outcome", [(0, "refused"), (9, "refused"), (10, "answered"), (11, "answered")])
def test_threshold(scripted, size, outcome):
    assert scripted.ask(range(1, size + 1))["outcome"] == outcome


def test_refusals_for_zero_and_nine_are_identical(scripted):
    assert scripted.ask(range(0)) == scripted.ask(range(1, 10))


@pytest.mark.parametrize("gap, outcome", [(0, "answered"), (1, "rounded"), (9, "rounded"), (10, "answered")])
def test_subtraction_boundary(scripted, gap, outcome):
    scripted.ask(range(1, 51))
    assert scripted.ask(range(1, 51 + gap))["outcome"] == outcome


def test_near_total_cohort_is_rounded(scripted):
    result = scripted.ask(range(1, 196))
    assert (result["outcome"], result["count"]) == ("rounded", 200)


def test_steps_do_not_reveal_a_small_drop(scripted):
    result = scripted.ask(range(1, 101), range(1, 55), range(1, 51))
    assert [step["count"] for step in result["steps"]] == [100, None]


def test_ledger_survives_a_restart(monkeypatch, tmp_path):
    first = Scripted(monkeypatch, range(1, 201), tmp_path / "ledger.db")
    first.ask(range(1, 51))
    first.gate.close()
    again = Scripted(monkeypatch, range(1, 201), tmp_path / "ledger.db")
    assert again.ask(range(1, 53))["outcome"] == "rounded"
    again.gate.close()


def test_log_never_stores_a_count(scripted):
    scripted.ask(range(1, 51))
    assert set(scripted.gate.recent()[0]) == {"id", "asked_at", "question", "outcome"}


@pytest.mark.parametrize("seed", range(20))
def test_attacker_cannot_subtract_exact_answers(seed, scripted):
    rng = random.Random(seed)
    exact = [frozenset(range(1, 201))]
    for _ in range(60):
        base = rng.choice(exact)
        changed = set(base)
        for pid in rng.sample(range(1, 201), rng.choice([1, 3, 9, 10, 40])):
            changed ^= {pid}
        final = frozenset(rng.sample(sorted(changed), max(0, len(changed) - rng.choice([0, 2, 9, 10, 30]))))
        result = scripted.ask(changed, final)
        released = [(frozenset(changed), result["steps"][0]["count"])] if result["steps"] else []
        released.append((final, result["count"] if result["outcome"] == "answered" else None))
        for cohort, count in released:
            assert count is None or count == len(cohort) >= disclosure.MIN_COUNT
            exact += [cohort] if count is not None else []
    for a, b in combinations(set(exact), 2):
        if a < b or b < a:
            assert len(a ^ b) >= disclosure.MIN_COUNT


def test_receipt_is_the_same_question_same_receipt():
    dataset = sqlite3.connect(":memory:")
    dataset.executescript("CREATE TABLE patient (pid INTEGER, sex TEXT); CREATE TABLE first_event (kind, name, pid, first_date, age);"
                          "CREATE TABLE diagnosis (pid, code, start_date); CREATE TABLE lab (pid, code, taken_date, value);")
    gate = disclosure.Gate(dataset, ":memory:", "dataset")
    question = parse_question(RESEARCH_QUESTION)
    assert gate.ask(question)["receipt"] == gate.ask(question)["receipt"]
