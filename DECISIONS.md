# Decisions

- 2026-12-27: Problem 3 over trading and agents. Its answer can be proved, and it needs no live AI calls.
- 2026-12-27: Python standard library and SQLite for the pipeline over pandas or DuckDB. One command works with nothing to install.
- 2026-12-27: Keep near-duplicate prescriptions over merging them. Visits and stop dates differ, so merging would lose real events.
- 2026-12-27: Store age at each event over storing birth dates. It is safer, and date shifting cannot change who is 18.
- 2026-12-27: Round close cohorts over refusing them. Researchers still get a usable number.
- 2026-12-27: Plain HTML and JavaScript over React. No build step, and small enough to change live.
