"""Compute every reported result from the builds produced by run_all.sh.

Usage: python3 checks.py <WORK> <RESULTS_DIR>

Definitions (all comparisons exclude generated surrogate keys: columns ending in
_id other than *_concept_id and person_id, because ROW_NUMBER-generated keys are
renumbered between code versions):

  ground truth   buggy = output of code at C^, fixed = output of code at C, both
                 built from the Synthea seed CSVs at C. A row is defective if it
                 is in buggy EXCEPT ALL fixed (multiset difference).
  B_row          defective rows whose content does not occur anywhere in fixed.
                 These are the only rows a reviewer comparing one target row
                 against its correct record could flag (an exact duplicate of a
                 correct row matches its source record).
  L0 tests       dbt tests (a) as of the buggy commit and (b) as of the fix commit,
                 each run on buggy and on fixed output. A test 'detects' if it
                 fails on buggy and passes on fixed.
  PK             duplicate values of the table's own surrogate primary key.
  FK             orphan visit_occurrence_id / person_id references.
  NK             duplicates under the documented natural keys in KEYS below.
  COUNT          row count differs from the fixed version (i.e. reconciliation
                 against a perfect expected-count oracle; an upper bound on what
                 count reconciliation can achieve).
  ROW REVIEW     probability that a uniform sample of n rows (pooled over all
                 OMOP tables, without replacement) contains >=1 B_row row,
                 assuming the reviewer never misses a wrong row (hypergeometric).
  SHUFFLE        rebuild with seed-CSV rows permuted (RNG seed s); flag if any
                 content row differs from the unpermuted build (s=0).
"""
import duckdb, json, os, re, sys, glob, subprocess
from math import comb

WORK, OUT = sys.argv[1], sys.argv[2]
DB = f"{WORK}/db"; R = f"{WORK}/dbt-synthea"
os.makedirs(OUT, exist_ok=True)
SCH = "dbt_synthea_dev"
OMOP = ['person', 'observation_period', 'visit_occurrence', 'visit_detail', 'condition_occurrence',
        'drug_exposure', 'procedure_occurrence', 'device_exposure', 'measurement', 'observation',
        'death', 'note', 'specimen', 'location', 'care_site', 'provider', 'payer_plan_period',
        'cost', 'drug_era', 'condition_era', 'dose_era']

# Documented natural keys. Each mirrors the Synthea source table's identifying
# columns as far as they survive into OMOP. The source ENCOUNTER id does not
# survive (visit_source_value holds the encounter class), so the encounter is
# represented by the linked visit's start time, joined within the same build.
# Each element is a list of alternatives (first one present is used), so the
# same key works across schema versions (e.g. *_datetime vs *_date).
V = ('VISIT_START',)  # marker: visit start time via visit_occurrence join
KEYS = {
    'condition_occurrence': [['person_id'], ['condition_source_value'], ['condition_start_datetime', 'condition_start_date'], ['condition_type_concept_id'], V],
    'drug_exposure':        [['person_id'], ['drug_source_value'], ['drug_exposure_start_datetime', 'drug_exposure_start_date'], ['drug_type_concept_id'], V],
    'procedure_occurrence': [['person_id'], ['procedure_source_value'], ['procedure_datetime', 'procedure_date'], ['procedure_type_concept_id'], V],
    'device_exposure':      [['person_id'], ['device_source_value'], ['device_exposure_start_datetime', 'device_exposure_start_date'], V],
    'measurement':          [['person_id'], ['measurement_source_value'], ['measurement_datetime', 'measurement_date'], ['value_source_value'], V],
    'observation':          [['person_id'], ['observation_source_value'], ['observation_datetime', 'observation_date'], ['value_source_value', 'value_as_string'], V],
    'visit_occurrence':     [['person_id'], ['visit_concept_id'], ['visit_start_datetime', 'visit_start_date'], ['visit_end_datetime', 'visit_end_date']],
    'visit_detail':         [['person_id'], ['visit_detail_concept_id'], ['visit_detail_start_datetime', 'visit_detail_start_date'], ['visit_detail_end_datetime', 'visit_detail_end_date']],
    'payer_plan_period':    [['person_id'], ['payer_source_value'], ['payer_plan_period_start_date'], ['payer_plan_period_end_date']],
    'person':               [['person_source_value']],
    # cost: no source identifier survives into OMOP cost; no defensible key without lineage -> not checked
}


def cols(con, db, t):
    return [r[0] for r in con.execute(
        f"select column_name from duckdb_columns() where database_name='{db}' and schema_name='{SCH}' "
        f"and table_name='{t}' order by column_index").fetchall()]


def tabs(con, db):
    return {r[0] for r in con.execute(
        f"select table_name from duckdb_tables() where database_name='{db}' and schema_name='{SCH}' "
        f"union select view_name from duckdb_views() where database_name='{db}' and schema_name='{SCH}'").fetchall()} & set(OMOP)


def content(con, db, t):
    return [c for c in cols(con, db, t) if not (c.endswith('_id') and not c.endswith('concept_id') and c != 'person_id')]


def att(con, path, alias):
    con.execute(f"attach '{path}' as {alias} (read_only)")


def diff(con, a, b, setwise=False):
    """rows in a not in b (multiset unless setwise), per table, on common content columns"""
    out = {}
    for t in sorted(tabs(con, a) & tabs(con, b)):
        cb = set(content(con, b, t)); cl = [c for c in content(con, a, t) if c in cb]
        if not cl: continue
        s = ",".join(f'cast("{c}" as varchar)' for c in cl)
        op = 'except' if setwise else 'except all'
        q = f'select count(*) from (select {s} from {a}.{SCH}."{t}" {op} select {s} from {b}.{SCH}."{t}")'
        if setwise:  # rows of a (with multiplicity) whose content is absent from b
            q = (f'select count(*) from {a}.{SCH}."{t}" x where not exists (select 1 from {b}.{SCH}."{t}" y where '
                 + " and ".join(f'cast(x."{c}" as varchar) is not distinct from cast(y."{c}" as varchar)' for c in cl) + ')')
        n = con.execute(q).fetchone()[0]
        if n: out[t] = n
    return out


def counts(con, db):
    return {t: con.execute(f'select count(*) from {db}.{SCH}."{t}"').fetchone()[0] for t in sorted(tabs(con, db))}


def pk_dups(con, db):
    o = {}
    for t in sorted(tabs(con, db)):
        if f'{t}_id' in cols(con, db, t):
            n = con.execute(f'select count(*)-count(distinct "{t}_id") from {db}.{SCH}."{t}"').fetchone()[0]
            if n: o[t] = n
    return o


def fk_orphans(con, db):
    o = {}; T = tabs(con, db)
    for t in sorted(T):
        c = cols(con, db, t)
        if 'visit_occurrence_id' in c and t != 'visit_occurrence' and 'visit_occurrence' in T:
            n = con.execute(f'select count(*) from {db}.{SCH}."{t}" x where x.visit_occurrence_id is not null and not exists '
                            f'(select 1 from {db}.{SCH}.visit_occurrence y where y.visit_occurrence_id=x.visit_occurrence_id)').fetchone()[0]
            if n: o[f'{t}.visit_occurrence_id'] = n
        if 'person_id' in c and t != 'person' and 'person' in T:
            n = con.execute(f'select count(*) from {db}.{SCH}."{t}" x where not exists '
                            f'(select 1 from {db}.{SCH}.person y where y.person_id=x.person_id)').fetchone()[0]
            if n: o[f'{t}.person_id'] = n
    return o


def nk_dups(con, db):
    o = {}; T = tabs(con, db)
    for t, key in KEYS.items():
        if t not in T: continue
        c = cols(con, db, t); sel = []; join = ''
        ok = True
        for alt in key:
            if alt is V:
                vc = cols(con, db, 'visit_occurrence') if 'visit_occurrence' in T else []
                vs = next((x for x in ('visit_start_datetime', 'visit_start_date') if x in vc), None)
                if 'visit_occurrence_id' not in c or not vs: ok = False; break
                join = f' left join {db}.{SCH}.visit_occurrence v on v.visit_occurrence_id=x.visit_occurrence_id'
                sel.append(f'v."{vs}"')
            else:
                k = next((x for x in alt if x in c), None)
                if k is None: ok = False; break
                sel.append(f'x."{k}"')
        if not ok: o[t] = 'key n/a'; continue
        s = ",".join(sel)
        n = con.execute(f'select coalesce(sum(n-1),0) from (select count(*) n from {db}.{SCH}."{t}" x{join} group by {s} having count(*)>1)').fetchone()[0]
        if n: o[t] = n
    return o


def failing_tests(log):
    if not os.path.exists(log): return None
    s = re.sub(r'\x1b\[[0-9;]*m', '', open(log).read())
    if 'Done.' not in s: return None
    return sorted(set(re.findall(r'(?:Failure|Error) in test (\S+)', s)))


def p_detect(N, B, n):
    if B == 0: return 0.0
    return 1.0 if n > N - B else round(1 - comb(N - B, n) / comb(N, n), 4)


def date(rev):
    return subprocess.run(['git', '-C', R, 'log', '-1', '--format=%cs', rev], capture_output=True, text=True).stdout.strip()


import csv
MAN = {r['fix_commit']: r for r in csv.DictReader(open(os.path.join(os.path.dirname(__file__), '..', 'manifest.csv')))}
res = {'episodes': {}, 'shuffle': {}}
# ---------- episodes E1-E7 ----------
for d in sorted(glob.glob(f'{DB}/ep_*')):
    c = d.split('ep_')[1]
    con = duckdb.connect(); att(con, f'{d}/buggy.duckdb', 'bug'); att(con, f'{d}/fixed.duckdb', 'fix')
    Bm, Bs, O = diff(con, 'bug', 'fix'), diff(con, 'bug', 'fix', setwise=True), diff(con, 'fix', 'bug')
    cb, cf = counts(con, 'bug'), counts(con, 'fix')
    N = sum(cb.values())
    at = MAN[c]['defect_tables']; A = set(Bm) if at == '*' else set(at.split(';'))
    Bm_other = {k: v for k, v in Bm.items() if k not in A}
    Bm = {k: v for k, v in Bm.items() if k in A}; Bs = {k: v for k, v in Bs.items() if k in A}
    Bsum = sum(Bm.values()); Brow = sum(Bs.values())
    best = max(((cb[k], Bs[k]) for k in Bs if Bs[k]), key=lambda x: x[1] / x[0], default=None)
    t = {k: failing_tests(f'{d}/t_{k}.duckdb.test.log') for k in ('a_buggy', 'a_fixed', 'b_buggy', 'b_fixed')}
    sub = lambda x, y: (sorted(set(x) - set(y)) if x is not None and y is not None else 'n/a')
    nb, nf = nk_dups(con, 'bug'), nk_dups(con, 'fix')
    res['episodes'][c] = {
        'buggy_rev': f'{c}^', 'fixed_rev': c, 'date': date(c),
        'N_rows_buggy': N, 'defective_rows': Bsum, 'mass': round(Bsum / N, 4) if N else None,
        'attributed_tables': sorted(A), 'defective_by_table': Bm, 'other_changes_same_commit': Bm_other, 'B_row_visible_per_row': Brow, 'B_row_by_table': Bs, 'missing_or_changed_in_buggy': O,
        'L0_tests_at_buggy_commit_detect': sub(t['a_buggy'], t['a_fixed']),
        'L0_tests_at_fix_commit_detect': sub(t['b_buggy'], t['b_fixed']),
        'L0_raw_fail_counts': {k: (len(v) if v is not None else 'n/a') for k, v in t.items()},
        'PK_dups': {'buggy': pk_dups(con, 'bug'), 'fixed': pk_dups(con, 'fix')},
        'FK_orphans': {'buggy': fk_orphans(con, 'bug'), 'fixed': fk_orphans(con, 'fix')},
        'NK_dups': {'buggy': nb, 'fixed': nf},
        'NK_detect': {k: (v, nf.get(k, 0)) for k, v in nb.items() if k in A and isinstance(v, int) and v > (nf.get(k, 0) if isinstance(nf.get(k, 0), int) else 0)},
        'COUNT_oracle_detect': {k: (cb[k], cf.get(k)) for k in cb if k in A and cb[k] != cf.get(k)},
        'ROW_REVIEW_P': {f'n={n}': p_detect(N, Brow, n) for n in (30, 60, 300)},
        'ROW_REVIEW_P_best_single_table': ({f'n={n}': p_detect(best[0], best[1], n) for n in (30, 60, 300)} if best else 'none visible'),
    }
# ---------- shuffle ----------
for d in sorted(glob.glob(f'{DB}/sh_*')):
    rev = d.split('sh_')[1].replace('_p', '^')
    seeds = sorted(int(os.path.basename(p)[1:-7]) for p in glob.glob(f'{d}/s*.duckdb'))
    con = duckdb.connect(); att(con, f'{d}/s0.duckdb', 's0'); c0 = counts(con, 's0'); per = []
    for s in [x for x in seeds if x > 0]:
        att(con, f'{d}/s{s}.duckdb', f's{s}')
        a, b = diff(con, 's0', f's{s}'), diff(con, f's{s}', 's0'); cs = counts(con, f's{s}')
        per.append({'seed': s, 'rows_changed': sum(a.values()) + sum(b.values()), 'tables': sorted(set(a) | set(b)),
                    'count_changes': {k: (c0[k], cs.get(k)) for k in c0 if c0[k] != cs.get(k)}})
        con.execute(f'detach s{s}')
    ch = [p for p in per if p['rows_changed']]
    res['shuffle'][rev] = {'date': date(rev), 'n_seeds': len(per), 'n_seeds_changed': len(ch),
                           'rows_changed_min_max': [min((p['rows_changed'] for p in per), default=0), max((p['rows_changed'] for p in per), default=0)],
                           'tables': sorted({t for p in ch for t in p['tables']}),
                           'n_seeds_count_changed': sum(1 for p in per if p['count_changes']),
                           'PK_dups_s0': pk_dups(con, 's0'), 'FK_orphans_s0': fk_orphans(con, 's0'), 'NK_dups_s0': nk_dups(con, 's0'),
                           'per_seed': per}
json.dump(res, open(f'{OUT}/results.json', 'w'), indent=1, default=str)

# ---------- human-readable summary ----------
L = ['# Results summary (generated by scripts/checks.py)', '', '## Episodes E1-E7: ground truth and detection', '',
     '| fix | date | rows | defective (attributed) | mass | per-row-visible | tests@buggy | tests@fix | PK | FK | NK | COUNT(oracle) | review pooled n=30/60/300 | review best table n=30/60/300 |',
     '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
for c, e in res['episodes'].items():
    f = lambda x: 'n/a' if x == 'n/a' else (str(len(x)) if x else '0')
    pk = 'hit' if set(e['PK_dups']['buggy']) - set(e['PK_dups']['fixed']) else '-'
    fk = 'hit' if set(e['FK_orphans']['buggy']) - set(e['FK_orphans']['fixed']) else '-'
    L.append(f"| {c} | {e['date']} | {e['N_rows_buggy']} | {e['defective_rows']} | {e['mass']} | {e['B_row_visible_per_row']} | "
             f"{f(e['L0_tests_at_buggy_commit_detect'])} | {f(e['L0_tests_at_fix_commit_detect'])} | {pk} | {fk} | "
             f"{','.join(e['NK_detect']) or '-'} | {','.join(e['COUNT_oracle_detect']) or '-'} | "
             f"{'/'.join(str(v) for v in e['ROW_REVIEW_P'].values())} | "
             f"{'/'.join(str(v) for v in e['ROW_REVIEW_P_best_single_table'].values()) if isinstance(e['ROW_REVIEW_P_best_single_table'], dict) else e['ROW_REVIEW_P_best_single_table']} |")
L += ['', 'tests@X = number of dbt tests that fail on buggy output and pass on fixed output (relevance judged manually; see NOTES.md).', 'Changes in non-attributed tables (co-occurring changes, E8 contamination) are in results.json under other_changes_same_commit.', '',
      '## Shuffle (input-order invariance)', '', '| rev | date | seeds changed | rows changed (min-max) | seeds with count change | tables |', '|---|---|---|---|---|---|']
for r, s in sorted(res['shuffle'].items(), key=lambda kv: kv[1]['date']):
    L.append(f"| {r} | {s['date']} | {s['n_seeds_changed']}/{s['n_seeds']} | {s['rows_changed_min_max'][0]}-{s['rows_changed_min_max'][1]} | {s['n_seeds_count_changed']} | {','.join(s['tables']) or '-'} |")
L += ['', '## Documented natural-key duplicates on each unpermuted build (false-positive baseline)', '', '| rev | date | NK duplicates |', '|---|---|---|']
for r, s in sorted(res['shuffle'].items(), key=lambda kv: kv[1]['date']):
    L.append(f"| {r} | {s['date']} | {s['NK_dups_s0'] or 'none'} |")
open(f'{OUT}/summary.md', 'w').write('\n'.join(L) + '\n')
print('\n'.join(L))
