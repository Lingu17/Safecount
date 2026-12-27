"""Pure cleaning functions. None of them touch files, the database or patient identity."""

import re
from datetime import date
from functools import lru_cache

from . import reference as ref

_TIMESTAMP = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?")
_BRAND = re.compile(r"\s*\[[^\]]*\]")
_LEADING_PACK = re.compile(
    r"^(?:NDA\d+\s+)?(?:Abuse-Deterrent\s+)?(?:\d+(?:\.\d+)?\s*(?:ML|HR|ACTUAT)\s+)?", re.IGNORECASE
)
_STRENGTH = re.compile(r"\s+\d.*$")
_FORM = re.compile(r"\s+(?:transdermal patch|macrocrystals|modified)$")


@lru_cache(maxsize=None)
def parse_day(text):
    """Return the calendar day as written, or None when it is not a real date."""
    match = _TIMESTAMP.fullmatch(text.strip())
    if not match:
        return None
    try:
        return date.fromisoformat(match[1])
    except ValueError:
        return None


def age_on(birth, day):
    """Completed years on a day. Someone born on 29 February turns a year older on 1 March."""
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


def _ingredient(text):
    name = _STRENGTH.sub("", _LEADING_PACK.sub("", text.strip())).lower()
    name = _FORM.sub("", re.sub(r"\s+", " ", name))
    if name in ref.KEEP_WHOLE:
        return name
    words = name.split()
    while len(words) > 1 and words[-1] in ref.SALTS:
        words.pop()
    name = " ".join(words)
    return ref.INGREDIENT_SPELLINGS.get(name, name)


@lru_cache(maxsize=None)
def drug_ingredients(description):
    """Reduce a branded or packaged drug name to its generic ingredients, sorted."""
    plain = _BRAND.sub("", description).strip()
    for brand, ingredients in ref.BRAND_TO_GENERIC.items():
        if plain.lower().startswith(brand):
            return ingredients
    parts = [piece for part in plain.split(" / ") for piece in _ingredient(part).split("/")]
    return tuple(sorted({part.strip() for part in parts if part.strip()}))


def standard_unit(unit):
    unit = unit.strip()
    return ref.UNIT_SPELLINGS.get(unit, unit)


def correct_label(code, value, unit):
    """Return the unit the value must really be in when its label contradicts it."""
    low, high, true_unit = ref.MISLABELLED.get((code, unit), (1, 0, unit))
    return true_unit if low <= value <= high else unit


def convert(code, value, unit, target):
    """Convert a value to the target unit, or return None when no safe conversion exists."""
    if unit == target:
        return value
    factor = ref.CONVERSIONS.get((code, unit, target)) or ref.CONVERSIONS.get((None, unit, target))
    if factor is None:
        return None
    return round(value * factor[0] + factor[1], 4)


def is_possible(code, value):
    low, high = ref.POSSIBLE_RANGE.get(code, (float("-inf"), float("inf")))
    return low <= value <= high
