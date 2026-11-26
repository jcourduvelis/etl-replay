"""Compare results/ to expected/. Exact on deterministic results; verdict-level on
revisions inside E8's window, whose outputs are nondeterministic even run to run
(see NOTES.md: 236f52a^ differed in 1 of 4 unpermuted reruns)."""
import json, sys
a = json.load(open('results/results.json')); b = json.load(open('expected/results.json')); bad = []
EXACT = ['attributed_tables', 'defective_by_table', 'defective_rows', 'B_row_visible_per_row', 'B_row_by_table', 'N_rows_buggy',
         'L0_tests_at_buggy_commit_detect', 'L0_tests_at_fix_commit_detect', 'PK_dups', 'FK_orphans', 'NK_detect',
         'COUNT_oracle_detect', 'ROW_REVIEW_P', 'ROW_REVIEW_P_best_single_table']
for c in b['episodes']:
    for k in EXACT:
        if a['episodes'][c][k] != b['episodes'][c][k]: bad.append(f'episode {c}: {k}')
E8_WINDOW = {'236f52a^', '236f52a', '4b958b2^', '4b958b2', 'ae79114^', 'ae79114', 'c2bf3ea', '9b27fa1^'}
for r, x in b['shuffle'].items():
    y = a['shuffle'][r]
    if r in E8_WINDOW:
        if y['n_seeds_changed'] < 0.6 * y['n_seeds']: bad.append(f'shuffle {r}: verdict changed ({y["n_seeds_changed"]}/{y["n_seeds"]})')
    elif (y['n_seeds_changed'], y['NK_dups_s0'], y['PK_dups_s0'], y['FK_orphans_s0']) != (x['n_seeds_changed'], x['NK_dups_s0'], x['PK_dups_s0'], x['FK_orphans_s0']):
        bad.append(f'shuffle {r}: deterministic result changed')
e5a, e5b = json.load(open('results/e5_pair.json')), json.load(open('expected/e5_pair.json'))
if min(e5a['defective_cost_rows_per_permutation']) < 100: bad.append('E5 defect not reproduced')
for r, x in b['shuffle'].items():
    if r in E8_WINDOW: print(f"  E8-window {r}: {a['shuffle'][r]['n_seeds_changed']}/{a['shuffle'][r]['n_seeds']} (expected run: {x['n_seeds_changed']}/{x['n_seeds']})")
print(f"  E5 (coarse sanity check only: min >= 100; NOT compared exactly): {e5a['defective_cost_rows_per_permutation']} (expected run: {e5b['defective_cost_rows_per_permutation']})")
print('MATCH: exact on deterministic episode/shuffle results; verdict-level on E8-window revisions; E5 coarse check only' if not bad else 'MISMATCH:\n  ' + '\n  '.join(bad))
sys.exit(1 if bad else 0)
