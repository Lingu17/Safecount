"""The row check must pass on a good dataset and notice a single wrong row."""

import sqlite3
import sys
from pathlib import Path

import pytest
from conftest import KEY, random_tables

from clinical.pipeline import DATASET, build

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from rowcheck import Expected, compare


@pytest.mark.parametrize("damage, different", [
    ("SELECT 1", 0),
    ("DELETE FROM lab WHERE rowid = 1", 1),
    ("UPDATE prescription SET age = age + 1 WHERE rowid = 1", 2),
    ("UPDATE diagnosis SET start_date = '1999-01-01' WHERE rowid = 1", 2),
])
def test_every_damaged_row_is_noticed(make_folder, key_file, tmp_path, damage, different):
    folder = make_folder(random_tables(4))
    build(folder, tmp_path / "out", key_file)
    database = sqlite3.connect(tmp_path / "out" / DATASET)
    database.execute(damage)
    assert compare(folder, database, Expected(folder, KEY)) == different
    database.close()
