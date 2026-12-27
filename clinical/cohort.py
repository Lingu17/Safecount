"""Find which patients match a question. The sets returned here never leave the server."""

import sqlite3
from pathlib import Path

from .question import COMPARISONS

# Event tables: (table, date column, how a name selects rows)
_EVENTS = {
    "diagnosis": ("diagnosis", "start_date", "event.code = :name"),
    "drug": ("prescription", "start_date", "event.code IN (SELECT code FROM drug_ingredient WHERE ingredient = :name)"),
    "lab": ("lab", "taken_date", "event.code = :name"),
}
_TIMING = {"before": "<", "after": ">"}


def open_read_only(path):
    """Open the dataset so that no query, however it was built, can change it."""
    connection = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False)
    connection.execute("PRAGMA query_only = ON")
    return connection


def _pids(connection, sql, parameters):
    return frozenset(row[0] for row in connection.execute(sql, parameters))


def everyone(connection):
    return _pids(connection, "SELECT pid FROM patient", {})


def _started(connection, start, low=None, high=None):
    sql = "SELECT pid FROM first_event WHERE kind = :kind AND name = :name AND age BETWEEN :low AND :high"
    limits = {"low": 0 if low is None else low, "high": 200 if high is None else high}
    return _pids(connection, sql, {"kind": start.kind, "name": start.name, **limits})


def _matching(connection, criterion, start):
    if criterion.kind == "sex":
        return _pids(connection, "SELECT pid FROM patient WHERE sex = :name", {"name": criterion.name})
    table, day, selects = _EVENTS[criterion.kind]
    sql = f"SELECT DISTINCT event.pid FROM {table} AS event"
    parameters = {"name": criterion.name}
    if criterion.when != "any":
        sql += (
            " JOIN first_event AS start ON start.pid = event.pid"
            f" AND start.kind = :start_kind AND start.name = :start_name AND event.{day} {_TIMING[criterion.when]} start.first_date"
        )
        parameters |= {"start_kind": start.kind, "start_name": start.name}
    sql += f" WHERE {selects}"
    if criterion.kind == "lab":
        sql += f" AND event.value {COMPARISONS[criterion.compare]} :value"
        parameters["value"] = criterion.value
    return _pids(connection, sql, parameters)


def funnel(connection, question):
    """Return [(what was applied, patients still matching)], from everyone to the final cohort."""
    cohort = everyone(connection)
    steps = [("everyone", cohort)]
    start = question.start
    if start:
        cohort = _started(connection, start)
        steps.append(("start", cohort))
        if start.min_age is not None or start.max_age is not None:
            cohort = _started(connection, start, start.min_age, start.max_age)
            steps.append(("age", cohort))
    for index, criterion in enumerate(question.criteria):
        matching = _matching(connection, criterion, start)
        cohort = cohort - matching if criterion.exclude else cohort & matching
        steps.append((index, cohort))
    return steps
