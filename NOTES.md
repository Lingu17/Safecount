# Design notes, in full

The one-page version is [DESIGN.md](DESIGN.md).

**Idea.** A privacy system should be judged by attacks, so Safecount attacks itself. Every number passes through one gate, every build is scanned for identities, and the main answer is computed in four separate ways that agree. A further 31,000 random questions, covering every numeric lab test, gave the same counts as a plain reading of the raw files.

**What the data hid.** Total protein was labelled g/dL with values near 68, which only makes sense in g/L. Globulin had the opposite mistake. The "lab value" column held 2,144 ECG images and waveforms. 70 prescriptions stopped before they started. Two easy mistakes change the answer: counting same-day tests gives 70, and using "5.7 or above" gives 68. We read "had an HbA1c above 5.7%" as at least one later test. Looking only at the first later test gives 48, only at the last gives 35, and requiring every one gives 17. The answer stays 66 if diabetes must be recorded by the first metformin day.

**Cleaning.** Rows are rejected only when they cannot be trusted. Exact copies are removed. Near-copies are kept, because their visits or stop dates differ. Blanks are never filled in. Each file must satisfy *read = stored + rejected*, or nothing is published. The web page lists every rule with its row count.

**Privacy.** IDs are keyed hashes (HMAC-SHA256), so they are stable but cannot be rebuilt without the key. Each patient's dates shift together by 1 to 365 days. Age is calculated before shifting, because a shift across a leap year can change who counts as 18. Birth dates, locations and costs are not stored. Ages above 90 are stored as 90.

**Several queries that reveal one person.** Two safe counts, 66 and 68, reveal a group of 2 when subtracted. The gate remembers every cohort it has counted. If a new cohort sits inside or around an earlier one with a gap of 1 to 9 people, only an approximate count is given. That number is worked out from the earlier counts, never from the new one, because rounding the real size can reveal it: after an exact 66, a 65 shown as 70 can only be 65. Combining several overlapping counts is a harder attack, so the gate also keeps every exact count as an equation. If a new count would let someone solve for a group of 1 to 9 people, the count is withheld. Breakdowns by sex, age and race pass through the same gate, one group at a time. This was optional in the brief; we built it. For real use we would add logins, one ledger per researcher team, and human review of unusual question patterns.

**Our own feature.** The attack suite and the memory-keeping gate. The idea came from Denning's 1979 "tracker" attack on statistical databases and from OpenSAFELY's output rules, which warn about subtracting published counts. The step-by-step path shown with each answer is common in OHDSI cohort tools.

**Many datasets.** Researchers can upload their own four files. Every request names its dataset, and each dataset has its own database, ledger, key and date shifts, so nothing is shared. The key is never saved. Reading, cleaning and making private happen in one pass, row by row, so an original identity is never written to the database. That is why the page shows them as one stage.

**Limits**
- Answers slow down while a dataset is being built: about 100 ms, and up to 1.4 seconds.
- Erasing deletes files normally. It does not overwrite the disk.
- The attack suite runs only from the command line, because uploaded files are erased.
- The gate searches every sum of its equations that could describe a small group. If the search ran too long, it would withhold the answer instead of taking a risk. In four runs of 120 mixed questions, 1 answer was withheld because of earlier answers. Building the dataset again starts a new memory.
- The check slows as questions build up: over four runs, about 30 ms each for the first 60 mixed questions, and about 100 ms each for the next 60. The slowest took 0.5 seconds.
- An approximate answer admits that a close earlier cohort exists, and an unchanged exact answer admits that an added condition removed nobody.
- A surname without digits is caught only next to a first name, since "Brown" is also a colour in the results.
- Shifted dates cannot answer seasonal questions.
- There are no logins, so the server accepts connections only from the same computer. Requests from other websites are refused.

**Left out, and why.** Random noise: it would make correct answers look wrong. A chatbot that writes queries: it adds wrong answers and a new way in. Full OMOP conversion, Docker and a front-end framework: more to break, and no better answer.

## AI log

**Used for.** An AI coding assistant compared the three briefs, researched existing platforms, profiled the data, and wrote the code, tests and first draft of these documents, under my direction.

**What it got wrong, and what changed**
- The first loader took 38 seconds. Caching repeated visit lookups brought it to about 25.
- The report claimed rows were "kept and flagged" when they were only counted. The wording was corrected.
- The page left an old answer visible after the question was edited. Editing now clears it.
- The first privacy gate compared only pairs of counts, so three overlapping counts could reveal a small group. The equation check was added, with a separately written solver testing it.
- The equation check itself still missed groups that appeared only after adding several equations. An automated review pointed this out, and trying every sum on small random cases found 91 leaks in 4,000 sequences. The search now finds all of them.
- That search often ran out of steps, so it withheld 102 of 480 mixed questions that were safe. Cells that always appear together are now treated as one, which removes nearly all of the searching. A separate check with exact fractions found no error in 447,000 random cases, and 1,513 small groups hidden in real answers were all caught.
- Rounded counts could still give a small group away. In 40 of 1,800 tested pairs the rounded number fitted only one size. Approximate counts now depend only on earlier answers, and the same test finds none.
- The server failed on a drug name with a broken character, set no size limit on questions, and offered a documentation page that loads scripts from another website. All three were found by attacking it, and fixed.
- One idea for finding repeated rows faster missed 58 of the 1,249 repeats. It was measured and dropped.
- The first pages looked like a generic template. The final design uses one idea throughout: a pink plaster always means something is hidden.
- The dataset list first said "checked by run command" without knowing the result. The run now saves the comparison, and the page shows it.
- Deleting a dataset at the moment its build finished could have left its file behind. Both steps now share one lock.
- Tests exposed a crash when a code's only row was rejected, a lab value of infinity being accepted, and an unclear error for an empty question. All three were fixed.

**Rejected.** Most of a long feature list, random noise and an AI chat box. The time went into proving a smaller system.
