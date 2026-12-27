"""A research question as plain data. Anything outside this small language is refused."""

import hashlib
import json
from dataclasses import asdict, dataclass, field

from .errors import QuestionError

# Facts about the person, which have no date. Each is a column of the patient table.
PATIENT_FIELDS = ("sex",)
KINDS = ("diagnosis", "drug", "lab", *PATIENT_FIELDS)
COMPARISONS = {">": ">", ">=": ">=", "<": "<", "<=": "<=", "=": "="}
# How an event date must compare with the start date.
TIMES = {"any": None, "before": "<", "after": ">"}
MAX_CRITERIA = 8
MAX_TEXT = 80


@dataclass(frozen=True)
class Start:
    """The event that puts a patient in the study: first dose of a drug, or first diagnosis."""

    kind: str
    name: str
    min_age: int | None = None
    max_age: int | None = None


@dataclass(frozen=True)
class Criterion:
    kind: str
    name: str
    compare: str | None = None
    value: float | None = None
    when: str = "any"
    exclude: bool = False


@dataclass(frozen=True)
class Question:
    start: Start | None = None
    criteria: tuple[Criterion, ...] = field(default_factory=tuple)

    def as_json(self):
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

    def fingerprint(self):
        return hashlib.sha256(self.as_json().encode()).hexdigest()


def _require(condition, message):
    if not condition:
        raise QuestionError(message)


def _object(data, allowed, label):
    _require(isinstance(data, dict), f"{label} must be an object")
    unknown = sorted(set(data) - set(allowed))
    _require(not unknown, f"{label} has an unknown field: {', '.join(map(str, unknown))[:MAX_TEXT]}")
    return data


def _name(value, label):
    _require(isinstance(value, str) and value.strip(), f"{label} needs a name or code")
    _require(len(value) <= MAX_TEXT, f"{label} name is longer than {MAX_TEXT} characters")
    _require(value.isprintable(), f"{label} name has a character that cannot be printed")
    return value.strip()


def _age(value, label):
    _require(value is None or type(value) is int and 0 <= value <= 90, f"{label} must be a whole number from 0 to 90")
    return value


def _start(data):
    if data is None:
        return None
    _object(data, ("kind", "name", "min_age", "max_age"), "start")
    _require(data.get("kind") in ("drug", "diagnosis"), "start kind must be drug or diagnosis")
    name = _name(data.get("name"), "start")
    if data["kind"] == "drug":
        name = name.lower()
    low, high = _age(data.get("min_age"), "min_age"), _age(data.get("max_age"), "max_age")
    _require(low is None or high is None or low <= high, "min_age is above max_age")
    return Start(data["kind"], name, low, high)


def _criterion(data, has_start):
    _object(data, ("kind", "name", "compare", "value", "when", "exclude"), "criterion")
    kind, when, exclude = data.get("kind"), data.get("when", "any"), data.get("exclude", False)
    _require(kind in KINDS, f"criterion kind must be one of {', '.join(KINDS)}")
    _require(when in TIMES, f"when must be one of {', '.join(TIMES)}")
    _require(when == "any" or has_start, "before and after need a start event")
    _require(when == "any" or kind not in PATIENT_FIELDS, f"{kind} has no date, so when must be any")
    _require(isinstance(exclude, bool), "exclude must be true or false")
    name = _name(data.get("name"), "criterion")
    if kind == "drug":
        name = name.lower()
    if kind != "lab":
        _require(data.get("compare") is None and data.get("value") is None, f"{kind} takes no value")
        return Criterion(kind, name, when=when, exclude=exclude)
    compare, value = data.get("compare"), data.get("value")
    _require(compare in COMPARISONS, "lab compare must be one of > >= < <= =")
    _require(type(value) in (int, float) and abs(value) < 1e9, "lab value must be an ordinary number")
    return Criterion(kind, name, compare, float(value), when, exclude)


def parse_question(data):
    """Check untrusted input and return a Question. Raises QuestionError with a plain message."""
    _object(data, ("start", "criteria"), "question")
    start = _start(data.get("start"))
    criteria = data.get("criteria") or []
    _require(isinstance(criteria, list), "criteria must be a list")
    _require(len(criteria) <= MAX_CRITERIA, f"at most {MAX_CRITERIA} criteria are allowed")
    _require(start is not None or criteria, "ask about at least one thing")
    return Question(start, tuple(_criterion(item, start is not None) for item in criteria))


RESEARCH_QUESTION = {
    "start": {"kind": "drug", "name": "metformin", "min_age": 18},
    "criteria": [
        {"kind": "diagnosis", "name": "44054006"},
        {"kind": "lab", "name": "4548-4", "compare": ">", "value": 5.7, "when": "after"},
    ],
}
