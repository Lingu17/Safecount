# Design

**Idea.** A privacy system should be judged by attacks, so Safecount attacks itself. Every number passes through one gate, every build is scanned for identities, and the main answer is computed twice by separate code.

**What the data hid.** Total protein was labelled g/dL with values near 68, which only makes sense in g/L. Globulin had the opposite mistake. The "lab value" column held 2,144 ECG images and waveforms. 70 prescriptions stopped before they started. Two easy mistakes change the answer: counting same-day tests gives 70, and using "5.7 or above" gives 68.

**Cleaning.** Rows are rejected only when they cannot be trusted. Exact copies are removed. Near-copies are kept, because their visits or stop dates differ. Blanks are never filled in. Each file must satisfy *read = stored + rejected*, or nothing is published. The web page lists every rule with its row count.

**Privacy.** IDs are keyed hashes (HMAC-SHA256), so they are stable but cannot be rebuilt without the key. Each patient's dates shift together by 1 to 365 days. Age is calculated before shifting, because a shift across a leap year can change who counts as 18. Birth dates, locations and costs are not stored. Ages above 90 are stored as 90.

**Several queries that reveal one person.** Two safe counts, 66 and 68, reveal a group of 2 when subtracted. The gate remembers every cohort it has counted. If a new cohort sits inside or around an earlier one with a gap of 1 to 9 people, the count is rounded to the nearest 10. This was optional in the brief; we built it. For real use we would add logins, one ledger per researcher team, and human review of unusual question patterns.

**Our own feature.** The attack suite and the memory-keeping gate. The idea came from Denning's 1979 "tracker" attack on statistical databases and from OpenSAFELY's output rules, which warn about subtracting published counts. The step-by-step path shown with each answer is common in OHDSI cohort tools.

**Limits**
- The gate compares pairs of cohorts. Someone combining three or more overlapping counts could still work out a small group.
- Rounding admits that a close earlier cohort exists.
- A surname without digits is caught only next to a first name, since "Brown" is also a colour in the results.
- Shifted dates cannot answer seasonal questions.
- There are no logins, so the server accepts connections only from the same computer.

**Left out, and why.** Random noise: it would make correct answers look wrong. A chatbot that writes queries: it adds wrong answers and a new way in. Full OMOP conversion, Docker and a front-end framework: more to break, and no better answer.

## AI log

**Used for.** An AI coding assistant compared the three briefs, researched existing platforms, profiled the data, and wrote the code, tests and first draft of these documents, under my direction.

**What it got wrong, and what changed**
- The first loader took 38 seconds. Caching repeated visit lookups brought it to about 25.
- The report claimed rows were "kept and flagged" when they were only counted. The wording was corrected.
- The page left an old answer visible after the question was edited. Editing now clears it.
- Tests exposed a crash when a code's only row was rejected, a lab value of infinity being accepted, and an unclear error for an empty question. All three were fixed.

**Rejected.** A list of 500 features, random noise and an AI chat box. The time went into proving a smaller system.
