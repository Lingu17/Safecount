# Safecount: design on one page

**Idea.** A privacy system should be judged by attacks, so Safecount attacks itself. Raw files go through one pass that cleans each row and removes identity, a leak scan that can stop publication, and one gate that every number must pass. The answer, **66**, is reached in four separate ways that agree, all 1,889,780 stored rows match the raw files, and 31,000 random questions gave no different answer.

**Cleaning, with rows affected**

| Case | Decision | Rows |
|---|---|---|
| Exact repeats | Removed and listed | 1,249 |
| Impossible values | Rejected and listed | 3 |
| Unit label contradicts the value (total protein "68 g/dL" is really g/L) | Repaired | 40,186 |
| Unit spelled in different ways | One spelling | 5,058 |
| Images and waveforms in the value column | Withheld | 2,144 |
| Stop date before start date | Stop cleared | 70 |
| Blank optional fields | Kept blank, never guessed | 35,826 |
| Record for an unknown patient | Rejected | 0 |

Dates become calendar days as written, and brand names become ingredients. Each file must satisfy *read = stored + rejected*, or nothing is published.

**Privacy.** Names, addresses and ID numbers become keyed hashes. All of a patient's dates move together by 1 to 365 days. Age is worked out before shifting, so the answer does not change. Birth dates are not stored.

**Several queries that reveal one person.** We built this instead of only explaining it. The gate remembers every group it has counted and treats each exact count as an equation. If a new count would let someone work out a group of 1 to 9 people, it is approximated from earlier answers or withheld. For real use we would add logins, one memory per research team, and human review of unusual patterns.

**Our own feature.** That memory, and the 25 bad inputs and attacks we run on ourselves. The idea came from Denning's 1979 "tracker" attack and OpenSAFELY's rules on subtracting published counts.

**Limits.** No logins, so it answers only on the same computer. After about 60 varied questions, a check can take a few seconds. An exact answer that stays the same shows that an added condition removed nobody. A surname alone in free text is not caught. Shifted dates cannot answer seasonal questions.

**Left out, and why.** Random noise makes right answers look wrong. An AI chat box adds wrong answers and a new way in. Full OMOP conversion and Docker add parts that can break, and no better answer.

## AI log

**Used for.** An AI coding assistant compared the briefs, profiled the data, and wrote the code, tests and first drafts, under my direction.

**What it got wrong, and what changed**
- The first gate compared only pairs of counts, so three together could reveal a small group. An equation check was added.
- That check missed groups that appear only in sums: 91 leaks in 4,000 trials. Now 0.
- Rounded counts could give a group away. After an exact 66, a 65 shown as 70 can only be 65. This happened in 40 of 1,800 pairs. Now 0.
- A lab value of infinity was accepted, and a broken character in a drug name crashed the server. Both were fixed.
- A faster way to find repeats missed 58 of 1,249. It was measured and dropped.

**Rejected.** Most of a long feature list, random noise, an AI chat box, and early page designs that looked like templates.

More detail: [NOTES.md](NOTES.md).
