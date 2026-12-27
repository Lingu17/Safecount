from datetime import date

import pytest

from clinical import normalize as norm


@pytest.mark.parametrize("text, day", [
    ("2015-02-28", date(2015, 2, 28)),
    ("2015-02-28T23:59:59Z", date(2015, 2, 28)),
    ("2016-02-29", date(2016, 2, 29)),
    ("2015-02-29", None), ("2015-13-01", None), ("28/02/2015", None), ("", None), ("2015-02-28 junk", None),
])
def test_parse_day(text, day):
    assert norm.parse_day(text) == day


@pytest.mark.parametrize("birth, day, age", [
    (date(1990, 6, 1), date(2008, 5, 31), 17),
    (date(1990, 6, 1), date(2008, 6, 1), 18),
    (date(1992, 2, 29), date(2010, 2, 28), 17),
    (date(1992, 2, 29), date(2010, 3, 1), 18),
])
def test_age_on_birthday_boundaries(birth, day, age):
    assert norm.age_on(birth, day) == age


@pytest.mark.parametrize("description, ingredients", [
    ("24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", ("metformin",)),
    ("Acetaminophen 325 MG / oxyCODONE Hydrochloride 5 MG Oral Tablet", ("acetaminophen", "oxycodone")),
    ("Acetaminophen/Hydrocodone", ("acetaminophen", "hydrocodone")),
    ("Carbamazepine[Tegretol]", ("carbamazepine",)),
    ("NDA020503 200 ACTUAT Albuterol 0.09 MG/ACTUAT Metered Dose Inhaler", ("albuterol",)),
    ("Yaz 28 Day Pack", ("drospirenone", "ethinyl estradiol")),
    ("ferrous sulfate 325 MG Oral Tablet", ("ferrous sulfate",)),
    ("Vitamin B 12 5 MG/ML Injectable Solution", ("cyanocobalamin",)),
])
def test_generic_drug_names(description, ingredients):
    assert norm.drug_ingredients(description) == ingredients


def test_hba1c_converts_from_mmol_per_mol():
    scale, offset = norm.conversion("4548-4", "mmol/mol", "%")
    assert 48 * scale + offset == pytest.approx(6.5, abs=0.05)


def test_unknown_conversion_is_not_guessed():
    assert norm.conversion("4548-4", "mmol/L", "%") is None


@pytest.mark.parametrize("code, value, written, true_unit", [
    ("2885-2", 68.0, "g/dL", "g/L"), ("2885-2", 6.8, "g/dL", "g/dL"),
    ("10834-0", 2.7, "g/L", "g/dL"), ("10834-0", 27.0, "g/L", "g/L"),
])
def test_mislabelled_units(code, value, written, true_unit):
    assert norm.correct_label(code, value, written) == true_unit
