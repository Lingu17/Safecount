<p align="center">
  <img src="docs/banner.png" alt="Safecount. Count patients. Reveal no one." width="100%">
</p>

<p align="center">
  <b>Raw hospital files in. One clean, private, countable dataset out.</b><br>
  Researchers learn how many patients match a question. They never learn who.
</p>

<p align="center">Created by <a href="https://github.com/Lingu17">Lingraj</a></p>

<p align="center">
  <a href="https://github.com/Lingu17/Safecount/actions/workflows/tests.yml"><img src="https://github.com/Lingu17/Safecount/actions/workflows/tests.yml/badge.svg" alt="Result of the latest automatic test run"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> &nbsp;|&nbsp;
  <a href="#proof">Proof</a> &nbsp;|&nbsp;
  <a href="#architecture">Architecture</a> &nbsp;|&nbsp;
  <a href="#privacy">Privacy</a> &nbsp;|&nbsp;
  <a href="#a-tour-of-the-app">Tour</a> &nbsp;|&nbsp;
  <a href="#api">API</a> &nbsp;|&nbsp;
  <a href="DESIGN.md">Design and AI log</a>
</p>

<p align="center">
  <img src="docs/demo.gif" alt="Three questions in a row: the first answers 66, the second about 70, and the third is withheld" width="100%">
</p>

<table align="center">
  <tr>
    <td align="center"><h3>66</h3>the answer, by<br>four methods</td>
    <td align="center"><h3>1,889,780</h3>rows compared with<br>the raw files, 0 wrong</td>
    <td align="center"><h3>31,000</h3>random questions,<br>0 different answers</td>
    <td align="center"><h3>25 of 25</h3>bad inputs and<br>attacks handled</td>
    <td align="center"><h3>252</h3>automated<br>tests passing</td>
  </tr>
</table>

## The question

> How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?

**66**, out of the 215 patients who started metformin.

| Four separate ways to get there | Answer |
|---|---|
| The Safecount pipeline | **66** |
| A plain reading of the raw files | **66** |
| SQL on the raw files | **66** |
| Replaying each patient's history day by day | **66** |

It is easy to get this wrong. Counting tests taken on the same day gives 70. Counting exactly 5.7% gives 68. The brief asks for a later day and a value above 5.7%.

## Quick start

You need Python 3.12 or newer. The pipeline itself installs nothing.

**1. Build the dataset.** One command loads, cleans, makes private, scans for leaks, answers the question and checks the answer.

```
python -m clinical run --data path/to/coherent-clinical-data-csv
```

**2. Open the app.**

```
pip install -r requirements.txt
python -m clinical serve
```

Go to http://127.0.0.1:8000/home.

It works on any folder with the same four files: `patients.csv`, `conditions.csv`, `medications.csv` and `observations.csv`. No patient IDs or answers are written into the pipeline.

## Proof

Every number here was measured on the supplied data. Each has a command, so you can check it yourself.

| Claim | Result | Command |
|---|---|---|
| The main answer is right | **66**, two more ways | `python tools/methods.py --data <folder>` |
| Nothing was lost or changed by mistake | **1,889,780** rows, 0 missing, 0 unexpected | `python tools/rowcheck.py --data <folder>` |
| Other questions are right too | **31,000** random questions over all 117 numeric lab tests, 0 different | `python tools/audit.py --data <folder> --questions 10000` |
| No identity got out | **458,000** stored values searched, 0 found | `python -m clinical run --data <folder>` |
| It survives bad data and hostile questions | **25 of 25** handled | `python -m clinical stress --data <folder>` |
| The code does what it says | **252** tests passing, also run by GitHub on every push | `python -m pytest` |

## Architecture

<p align="center">
  <img src="docs/architecture.png" alt="Raw files are cleaned and stripped of identity in one pass. Past that point only made-up IDs and shifted dates exist, in a read-only dataset behind a privacy gate." width="100%">
</p>

An original name is never written to the database, not even for a moment. If the leak scan finds a single match, or if *rows read = stored + rejected* fails for any file, nothing is published.

<details>
<summary><b>What each file does</b></summary>

| File | Job |
|---|---|
| `folder.py` | Checks that a folder or an upload really has the four files |
| `ingest.py` | Reads the four files and applies the rules |
| `normalize.py`, `reference.py` | Dates, ages, drug names, units |
| `rules.py` | Every cleaning rule and its reason |
| `privacy.py` | Made-up IDs, date shifts, leak scan |
| `pipeline.py`, `store.py` | Builds, checks and publishes the dataset |
| `question.py`, `cohort.py` | Checks a question, finds matching patients |
| `disclosure.py`, `equations.py` | Decide which numbers may leave |
| `rawcheck.py` | The plain reading of the raw files |
| `stress.py` | Bad inputs and attacks on our own system |
| `workspaces.py`, `served.py` | Uploaded datasets: checks, build, isolation, deletion |
| `api.py`, `static/` | The web API and the app, with no build step |

</details>

<details>
<summary><b>What cleaning did, file by file</b></summary>

| File | Rows read | Stored | Removed or rejected |
|---|---:|---:|---:|
| `patients.csv` | 3,539 | 3,539 | 0 |
| `conditions.csv` | 35,874 | 35,874 | 0 |
| `medications.csv` | 371,210 | 371,210 | 0 |
| `observations.csv` | 1,480,409 | 1,479,157 | 1,252 |

| Problem found | What we did | Rows |
|---|---|---:|
| Unit label contradicts the value, such as total protein of 68 g/dL | Repaired | 40,186 |
| One unit spelled several ways | Made consistent | 5,058 |
| ECG images and waveforms in the value column | Withheld | 2,144 |
| Exact copy of an earlier row | Removed and listed | 1,249 |
| Stop date before start date | Stop cleared | 70 |
| Value not possible in a living patient | Rejected and listed | 3 |

Every removed row is in `output/rejected_rows.csv` with its reason.

</details>

## Privacy

| Risk | What Safecount does |
|---|---|
| Names, addresses and ID numbers | Replaced by made-up IDs that cannot be rebuilt without a secret key. Birth dates are not stored |
| Exact dates | All of a patient's dates move together by 1 to 365 days, so the time between events stays exact |
| Small groups | Fewer than 10 patients is always withheld. Zero and nine look the same |
| Two safe answers that expose someone when subtracted | It remembers what it has told you. The new answer becomes approximate |
| Several answers combined like equations | It solves them first, and withholds any count that would expose 1 to 9 people |

**We attacked our own rules, and they failed at first.**

| Our own attack | Before | After |
|---|---:|---:|
| Working back from a rounded count to a small group | 40 of 1,800 | **0** |
| Adding up several answers to expose a small group | 91 of 4,000 | **0** |

**Safe should not mean silent.** An earlier version withheld 102 of 480 mixed questions only because it could not finish checking them. A better method finishes, and now withholds 1.

<details>
<summary><b>All 25 bad inputs and attacks</b></summary>

| What we tried | What happened |
|---|---|
| HbA1c of 48 labelled % (it is mmol/mol) | Rejected: outside the possible range in % |
| HbA1c in a unit that cannot be converted | Rejected: unit cannot be converted to % |
| HbA1c below zero | Rejected: outside the possible range in % |
| Lab value of infinity | Rejected: VALUE is not a number |
| Lab value that is a word | Rejected: VALUE is not a number |
| Test taken on 30 February | Rejected: DATE is not a real date |
| Test taken in the year 2190 | Rejected: DATE is in the future |
| Metformin given before birth | Rejected: START is before the patient was born |
| Metformin for a patient who does not exist | Rejected: PATIENT is not an accepted patient |
| Patient's name typed into a result | Rejected: VALUE contains a name or ID number |
| Social security number typed into a result | Rejected: VALUE contains a SSN pattern |
| The same patient row twice | Removed: same values as an earlier row |
| Diagnosis with no start date | Rejected: PATIENT, CODE or START is blank |
| Same patient ID with another identity | Rejected: Id was already loaded |
| Row with missing columns | Rejected: 1 columns, expected 6 |
| Research answer after all bad rows | Exact count of 66, unchanged from the clean run |
| Question that singles out one patient | Fewer than 10 patients match, so no count is given. |
| Telling 'nobody' apart from 'a few people' | Both refusals are identical |
| Subtracting two nearly identical questions | Given as about 70 |
| SQL injection in a diagnosis code | Fewer than 10 patients match, so no count is given. |
| Lab threshold of infinity | Refused: lab value must be an ordinary number |
| Drug name with a broken character | Refused: start name has a character that cannot be printed |
| Piling up conditions to isolate one person | Refused: at most 8 criteria are allowed |
| Extra field that asks for patient IDs | Refused: question has an unknown field: select |
| Deleting patients through a query | Blocked: the dataset is read-only |

</details>

## A tour of the app

<table>
  <tr>
    <td width="50%"><img src="docs/answer.png" alt="The answer page showing 66 patients"><br><b>An answer you can follow.</b> The count, each step that led there, and a 95% interval.</td>
    <td width="50%"><img src="docs/withheld.png" alt="A withheld answer covered by a plaster"><br><b>A refusal that helps.</b> The plaster always means something is hidden. You can change the question from here.</td>
  </tr>
  <tr>
    <td><img src="docs/approximate.png" alt="An approximate answer of about 70"><br><b>A memory.</b> After an exact 66, a close question gets about 70, and the page says why.</td>
    <td><img src="docs/query.png" alt="The SQL behind a count"><br><b>Nothing up our sleeve.</b> The exact SQL behind every count, step by step.</td>
  </tr>
  <tr>
    <td><img src="docs/quality.png" alt="The data quality page"><br><b>Data quality.</b> Every rule, how many rows it touched, and the check against the raw files.</td>
    <td><img src="docs/safety.png" alt="The safety page listing attacks"><br><b>Safety.</b> The attacks we ran on ourselves, with each response.</td>
  </tr>
  <tr>
    <td><img src="docs/log.png" alt="The question log"><br><b>Question log.</b> Every question and outcome, never a count. Ask any of them again.</td>
    <td><img src="docs/datasets.png" alt="The datasets page"><br><b>Your own data.</b> Drop in four files. The full 341 MB set is ready in about 40 seconds, and the uploads are then erased.</td>
  </tr>
</table>

You can also break a count down by sex, age or race, print a one-page report, and download a receipt that lets someone else repeat it.

## API

The app uses a small JSON API, open only to the same computer.

| Request | Returns |
|---|---|
| `POST /api/count` | A count, or a reason there is none |
| `POST /api/breakdown` | The same group split by sex, age or race |
| `POST /api/explain` | The SQL a question runs |
| `GET /api/overview`, `/api/concepts`, `/api/log` | Cleaning totals, codes you can ask about, past questions |
| `/api/datasets` | Add, list and delete datasets |

<details>
<summary><b>Example: the main question</b></summary>

`POST /api/count`

```json
{
  "start": {"kind": "drug", "name": "metformin", "min_age": 18},
  "criteria": [
    {"kind": "diagnosis", "name": "44054006"},
    {"kind": "lab", "name": "4548-4", "compare": ">", "value": 5.7, "when": "after"}
  ]
}
```

The reply, with the receipt shortened:

```json
{
  "outcome": "answered",
  "count": 66,
  "message": null,
  "steps": [
    {"applied": "everyone", "count": 3539},
    {"applied": "start", "count": 215},
    {"applied": "age", "count": 215},
    {"applied": 0, "count": 215}
  ],
  "receipt": {"id": "a2fa92a3e89029a9"}
}
```

The same question from the command line: `python -m clinical ask questions/research_question.json`

</details>

## Speed

Measured on a Windows 11 laptop with Python 3.14.

| Step | Time |
|---|---|
| Full run on 1,891,032 rows | 47 seconds, or up to 75 with other work running |
| Finding the patients for the main question | 4 ms |
| Privacy check, first 60 questions | about 30 ms each |
| Privacy check, next 60 questions | about 100 ms each, 0.5 seconds at worst |

## Run the tests

```
pip install -r requirements-dev.txt
playwright install chromium
python -m pytest
```

Skip the second line if Microsoft Edge is installed.

## 60-second demo

1. Run the pipeline. Point at the row totals, the leak scan and **66, confirmed**.
2. Open the app and press **Count patients**. Same 66, with the path that led there.
3. Change "above" to "at least". The answer becomes **≈ 70**, because the exact number would expose a small group.
4. Change 5.7 to 9.4. The count is withheld, and nobody can tell 0 from 9.
5. Open **Safety** and show the 25 bad inputs and attacks.

## Limits, stated plainly

- There are no logins, so the app answers only on the same computer. It is for research counts, not patient care.
- A question very close to an earlier one gets an approximate count. Running the pipeline again starts a new memory.
- `secrets/pseudonym.key` is created on the first run and keeps made-up IDs stable. Never share it or commit it.

## More

| Document | What is in it |
|---|---|
| [DESIGN.md](DESIGN.md) | The design, limits, what we left out and the AI log, on one page |
| [NOTES.md](NOTES.md) | The same topics in more detail |
| [DECISIONS.md](DECISIONS.md) | Each decision, what we rejected and why |

## Author

Created by **Lingraj** ([@Lingu17](https://github.com/Lingu17)) for the Dumroo Hackathon 2026.

Data: Coherent Data Set, MITRE, CC BY 4.0. All patients are synthetic, and the data is not included here.
