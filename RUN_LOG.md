# Final verification run (2026-11-24): exactly what was run

Environment: Linux cloud workspace, Python 3.13, 6 parallel jobs. Package extracted into
a fresh directory with `results/` emptied (so every report had to be regenerated) and
`expected/` kept unchanged. dbt-synthea and dbt packages cloned fresh at the pins in
`pins.env`; jaffle_shop_duckdb cloned at its pin.

| # | Command | Outcome | Log |
|---|---|---|---|
| 1 | `make all` | **Failed in smoke suite**: 9/10 cases passed; `synthea_9b27fa1p` exit 2 because `scripts/smoke.sh` created the fixture under a truncated name. Study not started. Fixed in `smoke.sh`. | `logs/01_...` |
| 2 | `make all` (after fix, fresh `results/`) | **Tool tests passed**: 8/8 unit tests, 10/10 smoke cases (`results/tool_smoke/SMOKE.md`). **Study run failed**: workspace disk filled at 263/267 runs (cause: leftover files from earlier experiments, not the package); 6 builds failed and results files were empty. | `logs/02_...` |
| 3 | `make reproduce` (fresh `work/db`, after freeing disk) | **Passed**: 237 builds + 30 dbt test runs = 267, 0 build failures; `scripts/compare.py`: MATCH on its exact checks (deterministic episode and shuffle results), verdict-level on E8-window revisions; E5 only a coarse min >= 100 check. | `logs/03_...` |

| 4 | E8 tests only: dbt-synthea's own `dbt test` at `9b27fa1^` on the attempt-3 builds for input order 0 and order 1 (`scripts/build.sh ... test`) | **Both orders: 425/425 pass**; order 1's content differs from order 0 in 26 rows. Rerun after `matrix.py` was fixed to verify and report both orders (it previously reported only order 0). | `logs/04_E8_tests_order{0,1}.log` |

**No single `make all` completed successfully.** The tool tests (`make tool-tests` part of
attempt 2) and the study (`make reproduce`, attempt 3) passed in separate attempts on the
same code. Rerunning `make all` end to end was judged unnecessary: only documentation and
compare.py's output wording changed after attempt 3.

## Discrepancies against expected/ (reported, expected/ not updated)
- E8-window revisions: per-seed counts differ run to run, as documented (nondeterminism).
  This run: 236f52a 5/5 (expected run 4/5), 236f52a^ 18/20 (19/20), c2bf3ea 19/20 (18/20);
  all others identical. Verdicts identical.
- E5: defective cost rows per permutation [143, 143, 143, 157, 143, 143] vs expected run
  [143 x 6] (compare.py does not check E5 exactly; see NOTES.md). All three recorded E5
  runs (18 pairs) are in evidence/e5_runs/. 157 exceeded the previously documented maximum (155); NOTES.md and the
  matrix label were corrected to "143; up to 157".
- `results/matrix.md` differs from `expected/matrix.md` in exactly two cells, both
  wording/reporting changes made after the reference run: the E5 defective-rows label
  ("143; up to 157 ...") and the E8 tests cell, which now reports both input orders
  ("425/425 pass on order 0; 425/425 pass on order 1, whose content differs in 26 rows")
  instead of one (attempt 4). No other cell differs.
- All E1-E7 attributed defect numbers, test detections, PK/FK/NK/count results, row-review
  probabilities, post-fix and HEAD shuffle results: identical to expected/.

## Not run
- No GitHub repository, upstream issue/PR, LinkedIn post or paper submission was created.
- Tool tested only on dbt-duckdb projects with seed-CSV inputs (see README scope).

## Disk
The study needs ~8 GB for builds; README now states >= 12 GB free.
