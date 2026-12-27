"""Every cleaning decision, in one place, with the reason behind it."""

from typing import NamedTuple

from .disclosure import MIN_COUNT


class Rule(NamedTuple):
    action: str
    title: str
    why: str


REJECT, REMOVE, REPAIR, KEEP = "rejected", "removed", "repaired", "kept"

RULES = {
    "bad_shape": Rule(REJECT, "Wrong number of columns", "Values cannot be matched to columns safely."),
    "missing_field": Rule(REJECT, "Required value is blank", "Without a patient, code or start date the row has no meaning."),
    "bad_date": Rule(REJECT, "Not a real calendar date", "Guessing a date could move a test to the wrong side of a treatment."),
    "future_date": Rule(REJECT, "Date is in the future", "A record cannot describe something that has not happened."),
    "before_birth": Rule(REJECT, "Dated before the patient was born", "The date or the patient link is wrong, and we cannot tell which."),
    "unknown_patient": Rule(REJECT, "Patient is not in patients.csv", "Age and identity cannot be checked."),
    "repeated_patient": Rule(REJECT, "Patient ID already used", "The first row wins; a second identity must not overwrite it."),
    "bad_number": Rule(REJECT, "Numeric result is not a number", "The value cannot be compared or converted."),
    "unknown_unit": Rule(REJECT, "Unit cannot be converted", "Mixing units would make every threshold wrong."),
    "impossible_value": Rule(REJECT, "Value is not possible in a living patient", "Usually a unit mistake, such as 48 mmol/mol labelled as 48%."),
    "identity_in_text": Rule(REJECT, "Free text contains an identifier", "Names and ID numbers must never reach the dataset."),
    "exact_repeat": Rule(REMOVE, "Exact copy of an earlier row", "The same event was exported twice."),
    "unit_spelling": Rule(REPAIR, "Unit spelling made consistent", "[iU]/L and U/L are the same unit."),
    "unit_converted": Rule(REPAIR, "Value converted to the reference unit", "One unit per test, so thresholds mean the same thing."),
    "unit_mislabelled": Rule(REPAIR, "Unit label contradicted the value", "Total protein of 68 g/dL is impossible; 68 g/L is normal."),
    "stop_before_start": Rule(REPAIR, "Stop date earlier than start date, so stop cleared", "The start is still usable; the stop is not."),
    "payload_withheld": Rule(REPAIR, "Embedded image or waveform withheld", "An ECG can identify a person and cannot be checked for names."),
    "blank_optional": Rule(KEEP, "Optional value left blank", "Blank stop dates mean ongoing. Nothing is filled in by guesswork."),
    "overlapping_prescription": Rule(KEEP, "Same drug started at the same moment", "Stop dates or visits differ, so these are separate supplies."),
    "conflicting_result": Rule(KEEP, "Different numbers for one test at one moment", "Neither can be proved wrong, so both stay."),
    "after_death": Rule(KEEP, "Dated after the patient died", "Death certificates are written later; the rest is left visible."),
    "rare_group_merged": Rule(REPAIR, f"Race group under {MIN_COUNT} people merged into other", "A tiny group can single someone out."),
}
