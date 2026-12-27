# Decisions

- 2026-12-27: Problem 3 over trading and agents. Its answer can be proved, and it needs no live AI calls.
- 2026-12-27: Python standard library and SQLite for the pipeline over pandas or DuckDB. One command works with nothing to install.
- 2026-12-27: Keep near-duplicate prescriptions over merging them. Visits and stop dates differ, so merging would lose real events.
- 2026-12-27: Store age at each event over storing birth dates. It is safer, and date shifting cannot change who is 18.
- 2026-12-27: Round close cohorts over refusing them. Researchers still get a usable number.
- 2026-12-27: Plain HTML and JavaScript over React. No build step, and small enough to change live.
- 2026-12-27: Solve equations over all past counts, over comparing pairs only. Three overlapping counts could reveal a small group.
- 2026-12-27: Keep the full 128-bit check for repeated rows over a shorter, faster one. The time saved was not worth any risk of losing a row.
- 2026-12-27: Question as an editable sentence over a form. It reads like the research question and needs no training.
- 2026-12-27: Stream uploads as raw request bodies over multipart forms. No extra package is needed.
- 2026-12-27: One background build at a time over several. Memory use stays flat and the page stays usable.
- 2026-12-27: Name the dataset in every request over one active dataset on the server. Two browser tabs cannot disturb each other.
- 2026-12-27: Round when a count cannot be proved safe in time, over answering it exactly. A lost exact number is better than a leaked person.
- 2026-12-27: Eliminate large cells first in the equation solver, over searching every equation. The search then has few equations left to combine.
- 2026-12-27: Home page at /home over replacing the app at /. Existing links and tests keep working.
- 2026-12-27: Stop the server after 3 seconds even if a browser connection is still open, over waiting for it. An abandoned tab could block shutdown forever.
- 2026-12-27: Show percentages, confidence intervals and exclusions only between two exact counts already on the page. They add nothing a reader could not work out, so the disclosure gate still covers them.
- 2026-12-27: Draw the metformin model on a plain canvas over adding a 3D library. There is no dependency to pin and it respects reduced motion.
