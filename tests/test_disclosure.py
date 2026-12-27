"""The privacy gate, including an attacker that asks random questions and subtracts the answers."""

import random
import sqlite3
from fractions import Fraction
from itertools import combinations

import pytest

from clinical import disclosure
from clinical.equations import Equations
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


def test_three_overlapping_counts_cannot_expose_the_people_in_none(scripted):
    """200 - |A| - |B| + |A and B| = people in neither. No two of these cohorts are nested closely."""
    a, b = set(range(1, 121)), set(range(100, 196))
    assert scripted.ask(a)["outcome"] == "answered"
    assert scripted.ask(b)["outcome"] == "answered"
    assert len(set(range(1, 201)) - a - b) == 5
    result = scripted.ask(a & b)
    assert (result["outcome"], result["count"], result["message"]) == ("refused", None, disclosure.COMBINED)


@pytest.mark.parametrize("inside, outside", [(66, 200), (66, 76), (66, 78), (66, 84), (66, 85), (10, 200), (150, 200)])
def test_an_approximate_count_never_narrows_down_the_small_group(monkeypatch, inside, outside):
    """Every size that is close to an earlier count must get the same number, or the number is a clue."""
    shown = {}
    for size in range(inside + 1, outside):
        gate = Scripted(monkeypatch, range(1, 201))
        gate.ask(range(1, outside + 1))
        gate.ask(range(1, inside + 1))
        result = gate.ask(range(1, size + 1))
        if result["outcome"] == "rounded":
            shown.setdefault((result["count"], size - inside < 10, outside - size < 10), []).append(size)
    near_inside = {count for count, close, _ in shown if close}
    near_outside = {count for count, _, close in shown if close}
    assert len(near_inside) == len(near_outside) == 1


def test_a_refused_breakdown_is_logged(scripted):
    scripted.gate.break_down(Steps([range(5)]), "sex")
    assert scripted.gate.recent()[0]["outcome"] == "refused"


def _solvable(target, cohorts, size):
    """Independent check by exact fractions: is the target a combination of the answered cohorts?"""
    rows = [[Fraction(pid in cohort) for pid in range(1, size + 1)] for cohort in cohorts]
    goal = [Fraction(pid in target) for pid in range(1, size + 1)]
    rank = 0
    for column in range(size):
        pivot = next((r for r in range(rank, len(rows)) if rows[r][column]), None)
        if pivot is None:
            continue
        rows[rank], rows[pivot] = rows[pivot], rows[rank]
        rows[rank] = [value / rows[rank][column] for value in rows[rank]]
        for r in range(len(rows)):
            if r != rank and rows[r][column]:
                rows[r] = [x - rows[r][column] * y for x, y in zip(rows[r], rows[rank])]
        goal = [x - goal[column] * y for x, y in zip(goal, rows[rank])]
        rank += 1
    return not any(goal)


@pytest.mark.parametrize("seed", range(12))
def test_no_small_cell_can_be_solved_from_every_answer_together(seed, monkeypatch):
    rng = random.Random(seed)
    size = 60
    gate = Scripted(monkeypatch, range(1, size + 1))
    traits = [frozenset(rng.sample(range(1, size + 1), rng.randint(20, 45))) for _ in range(4)]
    exact = [frozenset(range(1, size + 1))]
    for _ in range(25):
        cohort = frozenset(range(1, size + 1))
        for trait in rng.sample(traits, rng.randint(1, 3)):
            cohort = cohort & trait if rng.random() < 0.6 else cohort - trait
        if gate.ask(cohort)["outcome"] == "answered":
            exact.append(cohort)
    cells = {}
    for pid in range(1, size + 1):
        cells.setdefault(tuple(pid in trait for trait in traits), set()).add(pid)
    small = [cell for cell in cells.values() if len(cell) < disclosure.MIN_COUNT]
    assert small and len(set(exact)) > 2
    assert not any(_solvable(cell, set(exact), size) for cell in small)


def _separate(rows):
    """Solve equations with exact fractions, sharing no code with the real search."""
    solved = []
    for row in rows:
        for lead, other in solved:
            row = [a - row[lead] * b for a, b in zip(row, other)]
        lead = next((index for index, value in enumerate(row) if value), None)
        if lead is not None:
            row = [Fraction(value) / row[lead] for value in row]
            solved = [(first, [a - other[lead] * b for a, b in zip(other, row)]) for first, other in solved]
            solved.append((lead, row))
    return solved


def _exposed_by_any_sum(equations):
    """Try every group of 1 to 9 people, and ask whether the given counts add up to exactly that group."""
    solved = _separate([[int(cell & cohort > 0) for cell in equations.cells] for cohort in equations.cohorts])
    for size in range(1, len(equations.cells) + 1):
        for group in combinations(range(len(equations.cells)), size):
            if sum(equations.cells[index].bit_count() for index in group) < disclosure.MIN_COUNT:
                left = [int(index in group) for index in range(len(equations.cells))]
                for lead, row in solved:
                    left = [a - left[lead] * b for a, b in zip(left, row)]
                if not any(left):
                    return True
    return False


def _cells(sizes):
    cells, used = [], 0
    for size in sizes:
        cells.append(((1 << size) - 1) << used)
        used += size
    return cells


def test_a_small_group_hidden_in_a_sum_of_equations_is_found():
    """Each solved equation looks harmless alone, but two of them add up to a group of 3."""
    cells = _cells([1, 15, 2, 15, 15])
    equations = Equations(sum(cells), disclosure.MIN_COUNT)
    for members in (range(5), (0, 1, 2), (0, 4), (1, 3, 4)):
        equations = equations.with_count(sum(cells[index] for index in members))
    assert _exposed_by_any_sum(equations)
    assert equations.expose_a_small_group()


@pytest.mark.parametrize("seed", range(8))
def test_search_agrees_with_trying_every_sum(seed):
    rng = random.Random(seed)
    for _ in range(100):
        cells = _cells(rng.choice([1, 2, 3, 4, 12, 15]) for _ in range(rng.randint(5, 8)))
        equations = Equations(sum(cells), disclosure.MIN_COUNT).with_count(sum(cells))
        for _ in range(rng.randint(2, 6)):
            equations = equations.with_count(sum(cell for cell in cells if rng.random() < 0.5))
        assert equations.expose_a_small_group() == _exposed_by_any_sum(equations)


def test_a_search_that_is_too_long_counts_as_exposed(monkeypatch):
    cells = _cells([1, 15, 2, 15, 15])
    equations = Equations(sum(cells), disclosure.MIN_COUNT).with_count(cells[2])
    monkeypatch.setattr("clinical.equations.SEARCH_LIMIT", 0)
    assert equations.expose_a_small_group()


def test_cells_that_always_move_together_are_never_searched(monkeypatch):
    """Two groups of 6 seen only as a pair are really one group of 12, so no search is needed to clear them."""
    cells = _cells([6, 6, 15, 15])
    a, b, c, d = range(4)
    equations = Equations(sum(cells), disclosure.MIN_COUNT).with_count(sum(cells))
    for members in ((a, c), (b, c)):
        equations = equations.with_count(sum(cells[index] for index in members))
    assert not _exposed_by_any_sum(equations)
    monkeypatch.setattr("clinical.equations.SEARCH_LIMIT", 0)
    assert not equations.expose_a_small_group()


def test_an_unsafe_count_stays_refused_without_working_it_out_again(scripted, monkeypatch):
    a, b = set(range(1, 121)), set(range(100, 196))
    scripted.ask(a)
    scripted.ask(b)
    first = scripted.ask(a & b)
    monkeypatch.setattr(Equations, "with_count", None)
    assert scripted.ask(a & b) == first
    assert first["outcome"] == "refused"
