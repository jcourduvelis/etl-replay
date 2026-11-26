# Notes on interpreting results (manual judgments are marked MANUAL)

## Defect attribution (MANUAL; encoded in manifest.csv `defect_tables`)
Fix commits sometimes change other things too. Rows in non-attributed tables are
reported separately (`other_changes_same_commit`) and excluded from defect mass.
- ae79114 (E5): 463 measurement rows differ because the same commit changed
  value_as_number from FLOAT to DECIMAL(18,3) (precision/representation). The
  defect is in cost (timestamp-vs-date join predicate). Because E8 is present at
  both revisions, buggy/fixed were also built under 5 shared input permutations
  (scripts/e5_pair.py). Three recorded runs, 18 buggy/fixed pairs, all bundled in
  evidence/e5_runs/ with a table: 143 defective cost rows in 14 pairs; 145, 152, 155
  and 157 in the other 4; the same 120 distinct defective row contents under all 6
  orders in every run. Report E5 as 143 rows (up to 157 under some input orders);
  E8 noise contributes at most ~14.
- 4b958b2 (E6): 13 cost / 2+2 visit rows differ because of E8 (order dependence):
  those tables are shuffle-unstable at both revisions. Defect = 663 drug_exposure rows.
- 236f52a (E7): whole-database typing change; cost/visit diffs are partly E8.

## Test relevance (MANUAL)
- tests@buggy-commit detect 0 of 7 replayable episodes (E1-E7).
- tests@fix-commit: relevant detections for E1 (89188d1, unit_concept completeness)
  and E3 (d9cb0f8, 8 tests on the changed fields). The 4 'detections' for E6
  (4b958b2) are not_null tests on the episode table, unrelated to the defect
  (drug_exposure 0-vs-NULL): NOT counted.

## Order dependence (E8)
- Intended invariant: the maintainers treated non-deterministic ROW_NUMBER use as
  a defect: branch `77-non-deterministic-use-of-row_number`, merged as PR #81
  (2024-10-31), made location_id/provider_id deterministic. The visit-level case
  remained until 9b27fa1 (2025-01-25), which removed
  `row_number() OVER (ORDER BY patient_id) AS visit_occurrence_id`. Issue #77's
  text was not retrieved (GitHub not reachable from the build environment) and
  should be read before citing it.
- Present (content changes under input-row permutation) in every tested revision
  from 236f52a^ (2024-06-14) through 9b27fa1^ (2025-01-19): 18-19/20 seeds at each of
  the 20-seed revisions and 4-5/5 at the 5-seed revisions, across two full runs. Absent at 9b27fa1
  (2025-01-25), at every later tested revision, and at HEAD 33fdbfa (0/20).
- Earlier revisions are not replayable (no DuckDB support before June 2024), so
  onset is unknown; 'at least ~7 months' is the supported lifetime.
- Run-to-run nondeterminism (no permutation): 236f52a^ rebuilt 4 times from the
  same unpermuted input gave cost row counts 1838, 1840, 1840, 1840 (58 content rows
  differ between run 1 and the others). 9b27fa1^ (4 reruns) and HEAD (4 reruns) were
  identical. So during part of E8's window, simply re-running the ETL could change
  the cost table. Consequence for reproduction: per-seed numbers for E8-window
  revisions vary between full runs (e.g. 236f52a^ 19/20 vs 18/20 seeds changed);
  scripts/compare.py checks these at verdict level and everything else exactly.
- PK and FK checks: no findings on any build. Cost row count varies by 1-2 across
  permutations in 18/20 seeds, so exact count reconciliation could flag it only if
  an exact expected count were available; no independent expected count was derived.
- The correct output of the buggy code is unknown, so row-review detection is NOT
  evaluated for E8.

## Natural keys
- Documented keys (checks.py KEYS) fire on correct output: e.g. at HEAD
  visit_occurrence 558, drug_exposure 18, visit_detail 4, condition_occurrence 1.
  Synthea encounter IDs do not survive into OMOP, and patients can have several
  encounters with identical times, so these are not true keys for visit tables.
- Detection is therefore reported only as an increase over the fixed version.
  E4 (d2a21bc): condition 12 vs 1, drug 23 vs 18, observation 3 vs 0,
  visit_detail 18 vs 5. A practitioner without the fixed version would face the
  baseline noise above.
- cost has no defensible key without lineage and is not checked.

## Row review
- 'pooled' samples uniformly over all OMOP rows; 'best single table' assumes the
  reviewer samples only the table where wrong rows are densest (an optimistic oracle).
- E4: only 8 of 58 defective rows differ from every correct row; the other 50 are
  exact copies of correct rows and cannot be flagged by comparing a row to its source.

## Corrections relative to the exploratory analysis
- Exploratory row-review probabilities used only affected tables as denominator;
  pooled values are much lower for sparse defects (e.g. E1 n=60: 0.29 pooled vs 0.985 best-table).
- Exploratory 'natural-key duplicate' check used all non-surrogate columns and
  fired on hundreds of legitimate cost rows; replaced by documented keys.
- Exploratory E4 'per-row visible = 0' was wrong: 8 rows are visible.

## Standalone tool (tools/dbt_order_check.py): changes found by the smoke tests
- First version also compared DuckDB internal catalog views when --schema main,
  giving a false ORDER-DEPENDENT on unmodified jaffle_shop. Fixed: only user
  relations in the build's own database are compared.
- First version ignored all *_id columns by default, which hid the positive control
  (a tie-prone ROW_NUMBER re-assigns order_id). Default now compares all columns;
  --ignore-cols is opt-in and its trade-off is documented.
- Build failures now exit 2 (no verdict), distinct from exit 1 (order-dependent).
- Review fixes (2026-11-24, after outside review): (a) exit 2 instead of a vacuous
  'invariant' when the seed glob matches nothing, no seed has >1 data row, nothing is
  found in --schema, or k < 1; (b) CSV rows are permuted as parsed records, so quoted
  newlines are safe, with the baseline put through the same round trip; (c) column
  types are part of the comparison. Re-smoke-tested: 8/8 cases as expected
  (README table; results/tool_smoke/).
- Study scripts: build.sh's line-based shuffle is valid only if no seed record spans
  lines; verified for all 29 dbt-synthea seed files, and build.sh now asserts it. The
  assertion does not change the permutations, so expected/ results are unaffected
  (the full study was not rerun after adding it).
- Reproduction now runs in an isolated .venv (make venv); pandas, used by
  verify_independent.py, is now pinned. Run count: 227 builds + 28 test runs (main),
  10 builds (E5 check), 2 test runs (E8) = 267.
- Second review fixes (2026-11-24): --first-seed < 1 rejected (exit 2); --ignore-cols
  now excludes ignored columns from the type comparison as well as values; build
  failures print both stdout and stderr tails. Tool refactored so snapshot()/diff()
  are testable; 8 unit tests added (tools/tests/), including one that fails on the
  previous ignored-column-type behaviour. Smoke suite re-run: 10/10 cases as expected.

## Final verification
The complete final code was verified from a fresh directory on 2026-11-24 (see
RUN_LOG.md): `make all` tool tests (8/8 unit, 10/10 smoke) and `make reproduce` (267 dbt
runs, 0 build failures; compare MATCH on its exact checks, E5 checked only coarsely, see
below). The tool tests and the study passed in separate attempts; no single `make all`
completed. After that run, only documentation changed:
the E5 wording here and in the matrix label ('up to 157'), the README disk requirement,
RUN_LOG.md itself, evidence/e5_runs/, the wording of compare.py's output (no logic
change), and matrix.py's E8 test cell, which now verifies and reports both input orders
(the two E8 test runs were redone for this: RUN_LOG.md attempt 4). expected/ is from the earlier reference run and was not updated.

## What compare.py checks
- Exact: every E1-E7 episode field used in the results (attributed defect rows, per-row
  visible rows, test detections, PK/FK/NK/count, row-review probabilities) and every
  shuffle result outside E8's window.
- Verdict only: E8-window shuffle results (changed in >= 60% of seeds).
- E5: coarse sanity check only (minimum defective cost rows >= 100). It does not compare
  E5 counts to expected/; they are printed side by side for inspection.
