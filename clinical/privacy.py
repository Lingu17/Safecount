"""Stable made-up IDs, per-patient date shifts, and the scan that proves no identity got out."""

import hashlib
import hmac
import re
import secrets
from datetime import timedelta
from pathlib import Path

MAX_SHIFT_DAYS = 365
OLDEST_REPORTED_AGE = 90

_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE)
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_WORD = re.compile(r"[^\W_][\w'-]*")
_NUMBER_COLUMNS = ("SSN", "DRIVERS", "PASSPORT")
_NAME_COLUMNS = ("FIRST", "LAST", "MAIDEN")


def load_or_create_key(path):
    """Read the secret that makes IDs stable between runs, creating it on first use."""
    path = Path(path)
    if path.exists():
        key = path.read_bytes()
        if len(key) < 32:
            raise ValueError(f"key file {path} is shorter than 32 bytes")
        return key
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    path.write_bytes(key)
    path.chmod(0o600)
    return key


class Pseudonymizer:
    """Keyed hashing: the same input always gets the same ID, and only the key holder can redo it."""

    def __init__(self, key):
        self._key = key

    def _digest(self, kind, value):
        return hmac.digest(self._key, f"{kind}:{value}".encode(), "sha256")

    def token(self, kind, value):
        """Return an ID such as PT-3f9a..., or None for a blank value."""
        if not value:
            return None
        return f"{kind}-{self._digest(kind, value)[:8].hex()}"

    def shift(self, patient):
        """Return this patient's date shift: 1 to 365 days, earlier or later, never zero."""
        number = int.from_bytes(self._digest("SHIFT", patient)[:8], "big") % (2 * MAX_SHIFT_DAYS)
        days = number - MAX_SHIFT_DAYS
        return timedelta(days=days if days < 0 else days + 1)


class IdentityIndex:
    """Every original identifier in patients.csv, searchable inside arbitrary text."""

    def __init__(self):
        self._words = set()
        self._phrases = set()
        self._cache = {}

    def add(self, patient):
        self._words.update(patient[c].lower() for c in _NUMBER_COLUMNS if patient[c])
        names = [patient[c].lower() for c in _NAME_COLUMNS if patient[c]]
        self._words.update(name for name in names if any(ch.isdigit() for ch in name))
        self._phrases.add(f"{patient['FIRST']} {patient['LAST']}".lower())
        self._phrases.add(patient["ADDRESS"].lower())
        self._phrases.discard("")

    # ONCALL_NOTE: a leak failure on a new data folder usually means free text holds a name.
    # A lone surname without digits is not matched, because "Brown" is also a urine colour.
    def find(self, text):
        """Return the kind of identifier found in the text, or None."""
        if text not in self._cache:
            self._cache[text] = self._search(text)
        return self._cache[text]

    def _search(self, text):
        if _UUID.search(text):
            return "original record ID"
        if _SSN.search(text):
            return "SSN pattern"
        lowered = text.lower()
        words = _WORD.findall(lowered)
        if not self._words.isdisjoint(words):
            return "name or ID number"
        if len(words) > 1 and any(phrase in lowered for phrase in self._phrases):
            return "full name or address"
        return None


def scan_database(connection, identities):
    """Check every distinct text value in every table. Return (values checked, findings)."""
    checked, findings = 0, []
    tables = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for table in tables:
        columns = [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")') if row[2] == "TEXT"]
        for column in columns:
            values = connection.execute(f'SELECT DISTINCT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL')
            for (value,) in values:
                checked += 1
                kind = identities.find(value)
                if kind:
                    findings.append(f"{table}.{column}: {kind}")
    return checked, findings


def scan_file(path, identities):
    """Check every line of a text output. Return (lines checked, findings)."""
    checked, findings = 0, []
    with open(path, encoding="utf-8") as lines:
        for checked, line in enumerate(lines, 1):
            kind = identities.find(line)
            if kind:
                findings.append(f"{Path(path).name} line {checked}: {kind}")
    return checked, findings
