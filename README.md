# etl-replay: replaying real OMOP ETL bug fixes to see which checks catch them

Status: **Reproducible research artifact for an empirical case study; not peer-reviewed.**

> This is an exploratory case study and prototype. It replays eight historical fixes in one synthetic clinical-data pipeline and examines which checks detected the > > > associated output changes. It also includes a checker for a narrow setup: dbt projects using DuckDB and CSV seed inputs. It is not a general-purpose pipeline testing > tool or a new testing method.

> **Scope.** The study covers 8 replayed defects in one open-source ETL (dbt-synthea)
> on a 27-patient synthetic dataset. The included checker, `tools/dbt_order_check.py`,
> is tested only for **dbt projects on the dbt-duckdb adapter whose inputs are seed
> CSVs**. It is not a general dbt or enterprise ETL validation tool, and it is not a
> new testing method (see Related work). Every number in
`results/` is produced by the commands below from a fresh clone.

## What this does

For each of 8 historical defects in the OHDSI reference ETL
[dbt-synthea](https://github.com/OHDSI/dbt-synthea) (Synthea → OMOP CDM v5.4),
it builds the ETL output **just before** and **just after** the commit that fixed
the defect, using the same input data. The difference is exact, row-level ground
truth for what the defect did. It then measures which validation checks would
have flagged the buggy output:

| Check | Definition (see `scripts/checks.py` docstring for exact rules) |
|---|---|
| Existing tests (as of buggy commit) | dbt-synthea's own `dbt test` suite at the buggy commit; detects if a test fails on buggy and passes on fixed |
| Existing tests (as of fix commit) | same, with the test suite as of the fix commit (written with knowledge of the bug) |
| PK | duplicate surrogate primary keys |
| FK | orphan `visit_occurrence_id` / `person_id` references |
| NK | duplicates under documented natural keys (`KEYS` in `checks.py`); reported on buggy **and** fixed output |
| COUNT (oracle) | row count differs from the fixed version — an upper bound on count reconciliation |
| Row review | P(a uniform sample of n rows contains a visibly wrong row), perfect reviewer |
| Shuffle | rebuild with input CSV rows permuted; flag if output content changes |

## Scope and limits (read before citing any number)

- 8 defects, one ETL project, one synthetic dataset (the 27-patient Synthea seed
  shipped with dbt-synthea). Results are case-study evidence about these 8 defects,
  not general claims about ETL or migration validation.
- Defects were found by mining commit history and output diffs; commits labelled
  as DQD fixes were found by OHDSI's Data Quality Dashboard, which was **not run**
  here (it is an R package). The corpus therefore over-represents defects some
  rule checker could find.
- Commits before DuckDB support (June 2024) are not replayable with this harness.
- Comparisons exclude generated surrogate keys, so defects that only mis-link
  surrogate IDs without changing content are invisible to the ground-truth diff.
- Row-review probabilities assume a reviewer who never misses a wrong row.
- For the order-dependence defect (E8) the correct output of the buggy code is
  unknown; only shuffle sensitivity is measured, not per-row correctness.

## Standalone tool: `tools/dbt_order_check.py`

Checks whether a dbt project's output depends on the row order of its seed CSVs:
builds once as-is and K times with seed rows permuted, compares every user
relation in the target schema as a multiset of rows, and exits 0 (no change),
1 (order-dependent) or 2 (a build failed). Usable as a CI gate.

```bash
python3 tools/dbt_order_check.py --project path/to/project --profile <profile> \
    --schema <schema> --seeds-glob 'seeds/**/*.csv' -k 5 [--ignore-cols REGEX] [--dbt path/to/dbt]
```

**Supported scope (tested):** dbt projects using the **dbt-duckdb** adapter whose
inputs are **seed CSVs**. Not tested or supported: other adapters (Snowflake,
Databricks, Postgres, ...), source tables loaded outside dbt seeds.

**Smoke demonstration only (not a detection-performance evaluation):**

| Case | Expected | Result |
|---|---|---|
| jaffle_shop_duckdb @20cc904, unmodified | invariant | 0/5 changed, exit 0 |
| jaffle_shop + `tools/smoke_fixtures/order_rank_demo.sql` (tie-prone ROW_NUMBER) | dependent | 5/5 changed, exit 1, localized to `order_rank_demo` |
| jaffle_shop + `raw_notes.csv` seed with a quoted newline, commas, escaped quotes | invariant, seed loads | 0/5 changed, exit 0 |
| dbt-synthea `9b27fa1^` (E8 present), `--ignore-cols` surrogate keys | dependent | 3/3 changed, exit 1 |
| dbt-synthea HEAD `33fdbfa`, same flags | invariant | 0/3 changed, exit 0 |
| `--seeds-glob` matching no files | no verdict | exit 2 |
| `-k 0` | no verdict | exit 2 |
| models/seeds configured to a custom schema, so nothing lands in `--schema` | no verdict | exit 2 |
| `--first-seed 0` (would make the only 'permutation' the unpermuted baseline) | no verdict | exit 2 |
| a model with a SQL error | no verdict, useful diagnostic | exit 2; prints stdout and stderr tails (database error shown) |

Unit tests for the comparison logic (row order, ignored vs compared values and types,
internal catalog exclusion, row counts, `--first-seed` guard):
`python3 tools/tests/test_order_check.py` (8 tests, no dbt needed). The ignored-column
type test was checked against the previous behaviour, which it fails.

Reports are in `results/tool_smoke/` and are regenerated by `make tool-tests` (fixtures: `tools/smoke_fixtures/`, script: `scripts/smoke.sh`). Passing K permutations is evidence, not proof,
of order invariance. `--ignore-cols` trades false alarms from renumbered surrogate
keys against blindness to defects that mis-assign those columns (an earlier default
that ignored all `*_id` columns missed the jaffle_shop positive control).

## Related work

The underlying idea is established metamorphic testing: apply an input change
that should not alter meaning and check that the output does not change.
Examples applied to data systems include MetaCDP (metamorphic relations for
containerized ETL data pipelines; ur Rehman et al.) and pg_disorder (a PostgreSQL
test-only module that reverses or shuffles the row order of SELECTs without ORDER BY
to expose order-dependent tests). This package contributes a documented case in a
public clinical ETL and a small dbt-duckdb implementation, not a new testing method.

## Reproduce

Two independent parts, each one command:

| Command | What it regenerates | Time |
|---|---|---|
| `make reproduce` | **the study only**: 267 dbt runs, `results/{results.json,summary.md,matrix.md,e5_pair.json,verify_independent.json}`, then compares to `expected/` | ~1-1.5 h |
| `make tool-tests` | **the tool only**: 8 unit tests and the 10-case smoke suite, regenerating `results/tool_smoke/` (incl. `SMOKE.md`) | ~10 min |
| `make all` | both | |

`make` creates isolated environments: `.venv` (requirements.txt, dbt 1.9 for the study)
and `.venv-smoke` (requirements-smoke.txt, dbt 1.11, needed only because the pinned
jaffle_shop_duckdb project requires dbt >= 1.11). Manual steps for the study:


Requirements: Linux/macOS, Python 3.11+, git, network access to GitHub and PyPI, and **at least 12 GB free disk** (the study keeps ~265 DuckDB builds plus test copies, ~8 GB; virtual environments ~0.5 GB).

```bash
python3 -m venv .venv && . .venv/bin/activate   # isolated environment
pip install -r requirements.txt            # pinned versions
WORK=$PWD/work scripts/setup.sh            # clones dbt-synthea + pinned dbt packages (see pins.env)
WORK=$PWD/work PARALLEL=6 scripts/run_all.sh   # 267 dbt runs: 227 builds + 28 test runs (main) + 10 builds (E5 check) + 2 test runs (E8); ~1-1.5 h on 6 cores
python3 scripts/compare.py   # exact on deterministic results; verdict-level on E8-window revisions; E5 coarse (min >= 100) only
```

`N_LONG` / `N_SHORT` set the number of shuffle seeds (defaults 20 / 5).

Independent cross-check of headline numbers (pandas multisets, no shared code with
`checks.py`): `python3 scripts/verify_independent.py $PWD/work`. Manual judgments
(defect attribution, test relevance) and corrections to earlier exploratory numbers
are documented in `NOTES.md`.

## Files

- `NOTES.md` — every manual judgment, confounds, nondeterminism, and corrections to earlier numbers
- `manifest.csv` — the 8 defect episodes, fix commits, mechanism labels (manual)
- `pins.env`, `requirements.txt` — exact upstream commits and package versions
- `scripts/build.sh` — build one ETL version (code rev, seed rev, shuffle seed)
- `scripts/run_all.sh` — every build and test run used in the results
- `scripts/checks.py` — every check and metric; writes `results/results.json`, `results/summary.md`
- `scripts/e5_pair.py` — E5 confound check under shared permutations
- `scripts/matrix.py` — one-page which-check-caught-what matrix (`results/matrix.md`)
- `tools/dbt_order_check.py` — standalone order-invariance check (dbt-duckdb + seed CSVs)
- `tools/smoke_fixtures/` — fixtures used in the smoke demonstration (positive control, quoted-newline seed)
- `tools/tests/test_order_check.py` — unit tests for the tool's comparison logic
- `scripts/smoke.sh`, `requirements-smoke.txt` — the 10-case smoke suite and its environment
- `LICENSE`, `NOTICE` — Apache-2.0; copyright holder and third-party statement in NOTICE (author to confirm before publishing)
- `scripts/compare.py` — compare a run to `expected/` (see NOTES.md on nondeterminism)
- `evidence/e5_runs/` — all three recorded E5 confound-check runs (18 pairs) with a table
- `RUN_LOG.md`, `logs/` — exactly what was run in the final verification, including failed attempts
- `expected/` — results from the reference end-to-end run (`make reproduce`, 2026-11-24)
