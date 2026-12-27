# Safecount

Safecount turns four raw patient CSV files into one private dataset that researchers can count but never look inside.

**Research question:** how many patients aged 18 or over when they started metformin, with type 2 diabetes, had an HbA1c above 5.7% after their first metformin date?
**Answer: 66**, confirmed by a second program that reads the raw files and shares no code with the pipeline.

## Run it

You need Python 3.12 or newer. The pipeline itself installs nothing.

```
python -m clinical run --data path/to/coherent-clinical-data-csv
```

This loads, cleans, makes private, scans for leaks, answers the question and checks the answer. It works on any folder with the same four files. Results go to `output/`.

```
python -m clinical stress --data path/to/folder        # plant 10 bad rows, make 6 attacks, show each response
python -m clinical ask questions/early_hypertension.json
pip install -r requirements.txt
python -m clinical serve                               # web interface at http://127.0.0.1:8000
```

Tests:

```
pip install -r requirements-dev.txt
playwright install chromium                            # not needed if Microsoft Edge is installed
python -m pytest
```

## Measured results

Measured on a Windows 11 laptop with Python 3.14.

| Check | Result |
|---|---|
| Rows read | 1,891,032 |
| Rows stored | 1,889,780 |
| Exact repeats removed | 1,249 |
| Impossible values rejected | 3 |
| Original identifiers found in output | 0, across about 458,000 values |
| Full run | 31 to 50 seconds, depending on what else is running |
| One question | 4 to 17 ms |
| Attacks handled | 16 of 16 |
| Automated tests | 127 passing |

## How it fits together

```
4 CSV files -> ingest + normalize -> privacy -> leak scan -> clinical.db -> disclosure gate -> count
                      |                                                            |
               rejected_rows.csv                                         ledger of past cohorts
```

| File | Job |
|---|---|
| `ingest.py` | Reads the files and applies the rules |
| `normalize.py`, `reference.py` | Dates, ages, drug names, units |
| `rules.py` | Every cleaning rule and its reason |
| `privacy.py` | Made-up IDs, date shifts, leak scan |
| `question.py`, `cohort.py` | Checks a question, finds matching patients |
| `disclosure.py` | Decides which numbers may leave |
| `rawcheck.py` | The independent second answer |
| `stress.py` | Attacks on our own system |

`secrets/pseudonym.key` is created on the first run. It keeps made-up IDs stable between runs. Never share it, and never commit it.

## 60-second demo

1. Run `python -m clinical run --data ...`. Point at the row totals, the leak scan and **66, confirmed**.
2. Open the web page and press **Count patients**. Same 66, with the path that led there.
3. Change "above" to "at least". The answer becomes **≈ 70**: the exact number would expose a group of fewer than 10 people.
4. Change 5.7 to 9.4. The count is withheld, and nobody can tell 0 from 9.
5. Open **Safety** and show the 16 attacks.

Design, limits and AI log: [DESIGN.md](DESIGN.md). Decisions: [DECISIONS.md](DECISIONS.md).

Data: Coherent Data Set, MITRE, CC BY 4.0. All patients are synthetic. The data is not included here.
