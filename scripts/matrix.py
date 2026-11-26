"""One-page matrix: which check caught, missed, was noisy on, or could not assess each defect.
Reads results.json / e5_pair.json plus the MANUAL judgments below (documented in NOTES.md)."""
import json, sys, re, os
W, OUT = sys.argv[1], sys.argv[2]
r = json.load(open(f'{OUT}/results.json')); e5 = json.load(open(f'{OUT}/e5_pair.json'))
E = {'E1': '89188d1', 'E2': '6383f36', 'E3': 'd9cb0f8', 'E4': 'd2a21bc', 'E5': 'ae79114', 'E6': '4b958b2', 'E7': '236f52a'}
RELEVANT_FIX_TESTS = {'89188d1': True, 'd9cb0f8': True}   # MANUAL: 4b958b2's 4 flips are unrelated episode-table tests
def tests_e8():
    d = f'{W}/db/sh_9b27fa1_p'; o = []
    for s in (0, 1):
        t = re.sub(r'\x1b\[[0-9;]*m', '', open(f'{d}/t_s{s}.duckdb.test.log').read())
        o.append(re.search(r'PASS=(\d+).*ERROR=(\d+).*TOTAL=(\d+)', t).groups())
    return o
L = ['| # | Defect | Kind | Defective rows | Tests before fix | Tests added with fix | PK | FK | Natural key | Row count (oracle) | Row review, n=60 pooled | Shuffle |',
     '|---|---|---|---|---|---|---|---|---|---|---|---|']
mech = {'E1': 'unit mapping omitted', 'E2': '0 vs NULL (convention)', 'E3': 'type/specialty/zip/0-vs-NULL', 'E4': 'join fan-out duplicates',
        'E5': 'timestamp-vs-date join', 'E6': '0 vs NULL (drug)', 'E7': 'datetime typed as date'}
for k, c in E.items():
    e = r['episodes'][c]; sh = r['shuffle'].get(f'{c}^', {})
    rows = f"{e['defective_rows']}" if k != 'E5' else ('143; up to 157 in some orders (3 runs)' )
    kind = 'sparse' if e['mass'] < 0.05 else 'whole-column'
    tb = 'missed' if not e['L0_tests_at_buggy_commit_detect'] else 'caught'
    tf = 'caught' if RELEVANT_FIX_TESTS.get(c) else ('missed (flips unrelated)' if e['L0_tests_at_fix_commit_detect'] else 'missed')
    pk = 'caught' if set(e['PK_dups']['buggy']) - set(e['PK_dups']['fixed']) else 'missed'
    fk = 'caught' if set(e['FK_orphans']['buggy']) - set(e['FK_orphans']['fixed']) else 'missed'
    nk = ('caught, over noisy baseline' if k == 'E4' else 'caught') if e['NK_detect'] else 'missed'
    ct = 'caught' if e['COUNT_oracle_detect'] else 'missed'
    rv = e['ROW_REVIEW_P']['n=60']
    rv = f"{rv:.2f}" + (' (50/58 rows are exact copies)' if k == 'E4' else '')
    shf = f"missed ({sh['n_seeds_changed']}/{sh['n_seeds']})" if sh and sh['n_seeds_changed'] == 0 else ('n/a: E8 also present' if sh else 'n/a')
    L.append(f"| {k} | {mech[k]} | {kind} | {rows} | {tb} | {tf} | {pk} | {fk} | {nk} | {ct} | {rv} | {shf} |")
t8 = tests_e8(); s8 = r['shuffle']['9b27fa1^']
# verify BOTH orders: tests 'miss' E8 only if every test passes on order 0 and on order 1,
# and order 1's content actually differs from order 0
ch1 = next(p['rows_changed'] for p in s8['per_seed'] if p['seed'] == 1)
assert ch1 > 0, 'order 1 did not change content; E8 test row would be meaningless'
both_pass = all(pa == tot and er == '0' for pa, er, tot in t8)
e8_tests = (f"missed ({t8[0][0]}/{t8[0][2]} pass on order 0; {t8[1][0]}/{t8[1][2]} pass on order 1, "
            f"whose content differs in {ch1} rows)") if both_pass else f"caught or errored: order0={t8[0]}, order1={t8[1]}"
L.append(f"| E8 | order-dependent ROW_NUMBER ties | sparse | {s8['rows_changed_min_max'][0]}-{s8['rows_changed_min_max'][1]} per order | {e8_tests} | n/a | missed | missed | missed | varies 1-2 rows; needs exact expected count | not assessable | **caught ({s8['n_seeds_changed']}/{s8['n_seeds']})** |")
L += ['', 'Row review = probability a uniform sample of 60 rows from the whole database contains a visibly wrong row, perfect reviewer.',
      'Row count (oracle) = count differs from the fixed version; an upper bound on count reconciliation.',
      "Natural key = increase in duplicates under documented keys vs the fixed version; keys also fire on correct output (see NOTES.md).",
      "Shuffle 'n/a: E8 also present' = the buggy revision is in E8's window, so shuffle sensitivity there reflects E8, not this defect.",
      'Scope: 8 replayed defects in one ETL (dbt-synthea), 27 synthetic patients. Not a general claim about ETL validation.']
open(f'{OUT}/matrix.md', 'w').write('\n'.join(L) + '\n'); print('\n'.join(L))
