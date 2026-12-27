# Safecount

Safecount turns four raw patient CSV files into one private dataset that researchers can count but never look inside.

**Research question:** how many patients aged 18 or over when they started metformin, with type 2 diabetes, had an HbA1c above 5.7% after their first metformin date?
**Answer: 66**, reached in four separate ways: the pipeline, a plain reading of the raw files, SQL on the raw files, and a day-by-day replay of each patient's history.

## Run it

You need Python 3.12 or newer. The pipeline itself installs nothing.

```
python -m clinical run --data path/to/coherent-clinical-data-csv
```

This loads, cleans, makes private, scans for leaks, answers the question and checks the answer. It works on any folder with the same four files. Results go to `output/`. `python -m clinical --data <folder>` does the same.

```
python -m clinical stress --data path/to/folder        # plant 10 bad rows, make 6 attacks, show each response
python -m clinical ask questions/early_hypertension.json
pip install -r requirements.txt
python tools/audit.py --data path/to/folder            # compare 1,500 random questions with the raw files, shown on Data quality
python tools/methods.py --data path/to/folder          # answer the main question in two more ways
python -m clinical serve                               # home page at http://127.0.0.1:8000/home
```

## Add your own dataset in the browser

Open **Datasets**, name the dataset and drop in `patients.csv`, `conditions.csv`, `medications.csv` and `observations.csv`. Wrong or missing columns are explained before anything is uploaded. The same pipeline then runs in the background, with live row counts and timings, and a dataset with even one leak is never opened.

Each dataset is one file, `data/workspaces/<id>.db`, with its own ledger beside it. Its secret key exists only while it is being built. The uploaded files are erased when processing ends, whether it worked or not. Switch datasets from the top bar.

## While you work

After each count you can read the exact query, print a one-page report, copy the result or download a receipt. The previous answer stays beside the new one. Any question in the log can be asked again with one click.

## Tests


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
| Original identifiers found in output | 0, across 458,277 values |
| Full run | 29 to 53 seconds, depending on what else is running |
| Stored rows compared one by one with the raw files (patient, code, dates, age, number) | 1,889,780, with 0 missing and 0 unexpected |
| Random questions compared with the raw files | 6,000 across every numeric lab test, with 0 different answers |
| Finding matching patients | about 5 ms per question |
| Full dataset uploaded in the browser (341 MB) | ready in 43 seconds, same answer |
| Privacy check | about 15 ms over the first 50 questions, about 150 ms by the 200th |
| Attacks handled | 16 of 16 |
| Automated tests | 242 passing |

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
| `disclosure.py`, `equations.py` | Decide which numbers may leave |
| `rawcheck.py` | The independent second answer |
| `stress.py` | Attacks on our own system |
| `workspaces.py`, `served.py` | Uploaded datasets: checks, background build, isolation, deletion |
| `tools/audit.py` | Random questions, checked against the raw files |
| `tools/methods.py` | The main question by SQL and by replay |

`secrets/pseudonym.key` is created on the first run. It keeps made-up IDs stable between runs. Never share it, and never commit it.

## 60-second demo

1. Run `python -m clinical run --data ...`. Point at the row totals, the leak scan and **66, confirmed**.
2. Open the home page and press **above 9.4%** to see the plaster cover a small group. Then open the app and press **Count patients**. Same 66, with the path that led there. Break it down by age: the small groups are withheld.
3. Select the HbA1c field on the wristband and change "above" to "at least". The answer becomes **≈ 70**: the exact number would expose a group of fewer than 10 people.
4. Change 5.7 to 9.4. The count is withheld, and nobody can tell 0 from 9.
5. Open **Safety** and show the 16 attacks. Open **Datasets** to show that anyone can add their own files.

Design, limits and AI log on one page: [DESIGN.md](DESIGN.md). More detail: [NOTES.md](NOTES.md). Decisions: [DECISIONS.md](DECISIONS.md).

Data: Coherent Data Set, MITRE, CC BY 4.0. All patients are synthetic. The data is not included here.
