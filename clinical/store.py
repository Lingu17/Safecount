"""The private SQLite dataset. Its schema has no column that could hold an original identity."""

SCHEMA = """
CREATE TABLE patient (
    pid INTEGER PRIMARY KEY,
    patient_id TEXT NOT NULL UNIQUE,
    name_id TEXT, address_id TEXT, ssn_id TEXT, licence_id TEXT, passport_id TEXT,
    sex TEXT, race TEXT, ethnicity TEXT, marital_status TEXT,
    deceased INTEGER NOT NULL
);
CREATE TABLE diagnosis (
    pid INTEGER NOT NULL REFERENCES patient,
    code TEXT NOT NULL, start_date TEXT NOT NULL, stop_date TEXT,
    age INTEGER NOT NULL, encounter_id TEXT
);
CREATE TABLE prescription (
    pid INTEGER NOT NULL REFERENCES patient,
    code TEXT NOT NULL, start_date TEXT NOT NULL, stop_date TEXT,
    age INTEGER NOT NULL, encounter_id TEXT, payer_id TEXT, reason_code TEXT
);
CREATE TABLE lab (
    pid INTEGER NOT NULL REFERENCES patient,
    code TEXT NOT NULL, taken_date TEXT NOT NULL,
    value REAL, value_text TEXT, unit TEXT,
    age INTEGER NOT NULL, encounter_id TEXT
);
CREATE TABLE concept (
    kind TEXT NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL, unit TEXT,
    PRIMARY KEY (kind, code)
) WITHOUT ROWID;
CREATE TABLE drug_ingredient (
    ingredient TEXT NOT NULL, code TEXT NOT NULL,
    PRIMARY KEY (ingredient, code)
) WITHOUT ROWID;
CREATE TABLE rejected_row (
    source TEXT NOT NULL, line INTEGER NOT NULL, rule TEXT NOT NULL,
    reason TEXT NOT NULL, patient_id TEXT
);
CREATE TABLE rule_effect (
    rule TEXT NOT NULL, source TEXT NOT NULL, rows INTEGER NOT NULL,
    PRIMARY KEY (rule, source)
) WITHOUT ROWID;
"""

# The first time each patient had each diagnosis or drug. Questions about "after starting
# a drug" and "age when diagnosed" read this instead of scanning every prescription.
FIRST_EVENTS = """
CREATE TABLE first_event (
    kind TEXT NOT NULL, name TEXT NOT NULL, pid INTEGER NOT NULL REFERENCES patient,
    first_date TEXT NOT NULL, age INTEGER NOT NULL,
    PRIMARY KEY (kind, name, pid)
) WITHOUT ROWID;
INSERT INTO first_event
    SELECT 'drug', ingredient, pid, MIN(start_date), MIN(age)
    FROM prescription JOIN drug_ingredient USING (code) GROUP BY ingredient, pid;
INSERT INTO first_event
    SELECT 'diagnosis', code, pid, MIN(start_date), MIN(age) FROM diagnosis GROUP BY code, pid;
"""

INDEXES = """
CREATE INDEX diagnosis_by_code ON diagnosis (code, pid, start_date);
CREATE INDEX prescription_by_code ON prescription (code, pid, start_date);
CREATE INDEX lab_by_code ON lab (code, pid, taken_date, value);
ANALYZE;
"""

FAST_BUILD = """
PRAGMA journal_mode = OFF;
PRAGMA synchronous = OFF;
PRAGMA cache_size = -200000;
PRAGMA temp_store = MEMORY;
"""
