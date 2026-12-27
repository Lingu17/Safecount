"""Four separate ways of answering the research question must agree on awkward patients."""

import sys
from pathlib import Path

import pytest
from conftest import diagnosis, drug, lab, person, random_tables

from clinical.cohort import funnel, open_read_only
from clinical.pipeline import DATASET, build
from clinical.question import RESEARCH_QUESTION, parse_question
from clinical.rawcheck import raw_answer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from methods import by_replay, by_sql, load


@pytest.mark.parametrize("seed", range(12))
def test_four_methods_agree(seed, make_folder, key_file, tmp_path):
    folder = make_folder(random_tables(seed))
    build(folder, tmp_path / "out", key_file)
    dataset = open_read_only(tmp_path / "out" / DATASET)
    stored = len(funnel(dataset, parse_question(RESEARCH_QUESTION))[-1][1])
    dataset.close()
    rows = load(folder)
    assert stored == raw_answer(folder) == by_sql(*rows) == by_replay(*rows)
    assert stored > 0


@pytest.mark.parametrize("birth, day, value, expected", [
    ("1980-01-01", "2010-01-02", 5.8, 1),
    ("1980-01-01", "2010-01-01", 5.8, 0),
    ("1980-01-01", "2010-01-02", 5.7, 0),
    ("1992-01-01", "2010-01-02", 5.8, 1),
    ("1992-01-02", "2010-01-03", 5.8, 0),
])
def test_each_edge_of_the_question(make_folder, birth, day, value, expected):
    patient = person(1, birth)
    who = patient["Id"]
    rows = load(make_folder({"patients": [patient], "conditions": [diagnosis(who)],
                             "medications": [drug(who, "2010-01-01")], "observations": [lab(who, day, value)]}))
    assert by_sql(*rows) == by_replay(*rows) == expected
