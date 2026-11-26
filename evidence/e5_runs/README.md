# E5 confound check: all recorded runs

Each run builds ae79114^ (buggy) and ae79114 (fixed) under the unpermuted input and
input permutations 1-5 (same permutation on both sides), and counts defective cost rows
(`scripts/e5_pair.py`). Six buggy/fixed pairs per run, 18 in total.

| Run | File | When (2026-11-24, workspace time) | Package state | Defective cost rows (orders 0-5) | Distinct defective contents in all 6 orders |
|---|---|---|---|---|---|
| A | runA_2026-11-24_1233.json | 12:33 | first clean-room run; the 10 E5 builds were run manually with the same `build.sh` arguments later added to `run_all.sh` | 143, 143, 152, 155, 143, 145 | 120 |
| B | runB_2026-11-24_1403_expected.json | 14:03 | reference run that produced `expected/` | 143, 143, 143, 143, 143, 143 | 120 |
| C | runC_2026-11-24_1752_final.json | 17:52 | final verification run (RUN_LOG.md, attempt 3) | 143, 143, 143, 157, 143, 143 | 120 |

Summary: 143 in 14 of 18 pairs; 145, 152, 155, 157 in the other 4. The same 120 distinct
defective row contents appear under every order in every run. Run A's build logs were
not retained (workspace cleanup); runs B and C are reproducible with `make reproduce`.
