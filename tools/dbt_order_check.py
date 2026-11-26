#!/usr/bin/env python3
"""dbt-order-check: does a dbt project's output depend on the row order of its inputs?

Builds the project once with seed CSVs as-is and K more times with the data rows
of every seed CSV randomly permuted (header kept), each into its own DuckDB file,
then compares every user table/view in the target schema as a multiset of rows
(row order itself never counts as a change). By default every column is compared.
Use --ignore-cols for generated surrogate keys whose renumbering you do not
consider a content change -- but note that excluding a column also hides
defects that mis-assign it (e.g. a tie-prone ROW_NUMBER giving rank 1 to a
different order_id). Exit codes: 0 = no permutation changed content; 1 = order-dependent;
2 = a build failed (no verdict). Usable as a CI gate.

Scope: dbt projects that use the dbt-duckdb adapter and take their inputs from
seed CSVs. Other adapters/inputs are not supported by this script.

Example:
  python3 dbt_order_check.py --project path/to/dbt-synthea --profile synthea_omop_etl \
      --schema dbt_synthea_dev --seeds-glob 'seeds/synthea/*.csv' -k 5 \
      --ignore-cols '^(?!.*concept_id$)(?!person_id$).*_id$'
"""
import argparse, collections, csv, glob, json, os, random, re, shutil, subprocess, sys, tempfile
import duckdb

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument('--project', required=True, help='dbt project directory')
p.add_argument('--profile', required=True, help='profile name used by dbt_project.yml')
p.add_argument('--schema', required=True, help='target schema to compare')
p.add_argument('--seeds-glob', default='seeds/**/*.csv', help='seed CSVs to permute (relative to project)')
p.add_argument('-k', type=int, default=5, help='number of permutations (default 5)')
p.add_argument('--first-seed', type=int, default=1, help='RNG seed of first permutation')
p.add_argument('--ignore-cols', default=None, help='regex of columns to exclude, e.g. generated surrogate keys (default: exclude nothing)')
p.add_argument('--dbt', default='dbt', help='dbt executable (default: dbt on PATH)')
p.add_argument('--keep', action='store_true', help='keep build directories')
p.add_argument('--json', help='write a JSON report here')
ENV = dict(os.environ, DO_NOT_TRACK='1', DBT_SEND_ANONYMOUS_USAGE_STATS='False')


def build(a, seed, outdir):
    w = os.path.join(outdir, f'proj_{seed}')
    shutil.copytree(a.project, w, ignore=shutil.ignore_patterns('target', 'logs', '*.duckdb', '*.duckdb.wal'))
    # every build, baseline included, goes through the same CSV round trip, so quoting
    # changes from re-serialization cannot masquerade as order dependence
    rng = random.Random(seed)
    for f in sorted(glob.glob(os.path.join(w, a.seeds_glob), recursive=True)):
        recs = list(csv.reader(open(f, newline='')))   # record-aware: quoted newlines stay intact
        head, body = recs[:1], recs[1:]
        if seed: rng.shuffle(body)
        with open(f, 'w', newline='') as fh:
            csv.writer(fh, lineterminator='\n').writerows(head + body)
    db = os.path.join(outdir, f'out_{seed}.duckdb')
    with open(os.path.join(w, 'profiles.yml'), 'w') as fh:
        fh.write(f"{a.profile}:\n  outputs:\n    dev: {{type: duckdb, path: '{db}', schema: {a.schema}}}\n  target: dev\n")
    for cmd in ([a.dbt, 'seed'], [a.dbt, 'run']):
        r = subprocess.run(cmd + ['--profiles-dir', '.'], cwd=w, env=ENV, capture_output=True, text=True)
        if r.returncode:
            print(f'ERROR: build failed (seed={seed}, {" ".join(cmd)}):\n--- stdout (tail) ---\n{r.stdout[-2000:]}'
                  f'\n--- stderr (tail) ---\n{r.stderr[-2000:]}', file=sys.stderr)
            sys.exit(2)
    return db


def snapshot(db, schema, ign=None):
    """Multiset of rows (as text) per user relation in `schema`, plus that relation's
    column names and types. Columns matching regex `ign` are excluded from both."""
    con = duckdb.connect(db, read_only=True); out = {}
    dbn = con.execute('select current_database()').fetchone()[0]
    # only user relations in this build's own database (excludes DuckDB catalog/internal views)
    rels = con.execute(f"select table_name from duckdb_tables() where database_name='{dbn}' and schema_name='{schema}' and not internal union "
                       f"select view_name from duckdb_views() where database_name='{dbn}' and schema_name='{schema}' and not internal").fetchall()
    for (t,) in rels:
        meta = [(c, ty) for (c, ty) in con.execute(
            f"select column_name, data_type from duckdb_columns() where database_name='{dbn}' and schema_name='{schema}' "
            f"and table_name='{t}' order by column_index").fetchall() if not (ign and ign.search(c))]
        if not meta: continue
        sel = ",".join(f'cast("{c}" as varchar)' for c, _ in meta)
        rows = collections.Counter(con.execute(f'select {sel} from "{dbn}"."{schema}"."{t}"').fetchall())
        rows[('__column_types__', tuple(meta))] = 1   # a schema/type change of a compared column counts as a change
        out[t] = rows
    con.close(); return out


def diff(base, cur):
    changed = {}
    for t in sorted(set(base) | set(cur)):
        b, c = base.get(t, collections.Counter()), cur.get(t, collections.Counter())
        x, y = sum((b - c).values()), sum((c - b).values())
        if x or y: changed[t] = {'rows_only_in_baseline': x, 'rows_only_in_permuted': y,
                                 'row_count': [sum(v for k, v in b.items() if k[:1] != ('__column_types__',)),
                                               sum(v for k, v in c.items() if k[:1] != ('__column_types__',))]}
    return changed


def die(msg):
    print(f'ERROR: {msg}', file=sys.stderr); sys.exit(2)


def main(argv=None):
    a = p.parse_args(argv)
    ign = re.compile(a.ignore_cols) if a.ignore_cols else None
    if a.k < 1: die('-k must be >= 1')
    if a.first_seed < 1: die('--first-seed must be >= 1 (seed 0 is the unpermuted baseline)')
    seed_files = glob.glob(os.path.join(a.project, a.seeds_glob), recursive=True)
    if not seed_files: die(f'--seeds-glob {a.seeds_glob!r} matched no files under {a.project}')
    nonempty = [f for f in seed_files if sum(1 for _ in csv.reader(open(f, newline=''))) > 2]
    if not nonempty: die('no matched seed file has more than one data row, so permutation cannot change anything')
    tmp = tempfile.mkdtemp(prefix='dbt_order_check_')
    print(f'permuting {len(seed_files)} seed file(s); building baseline + {a.k} permutations in {tmp} ...', flush=True)
    base = snapshot(build(a, 0, tmp), a.schema, ign)
    if not base: die(f'no user tables/views found in schema {a.schema!r} after the baseline build')
    report = {'relations_compared': sorted(base), 'permutations': []}
    print(f'comparing {len(base)} relations: {", ".join(sorted(base))}', flush=True)
    for s in range(a.first_seed, a.first_seed + a.k):
        changed = diff(base, snapshot(build(a, s, tmp), a.schema, ign))
        report['permutations'].append({'seed': s, 'changed_tables': changed})
        print(f"  permutation seed={s}: " + (', '.join(f"{t} (-{v['rows_only_in_baseline']}/+{v['rows_only_in_permuted']})" for t, v in changed.items()) or 'no change'), flush=True)
    n = sum(1 for r in report['permutations'] if r['changed_tables'])
    report['verdict'] = 'ORDER-DEPENDENT' if n else 'ORDER-INVARIANT (under the tested permutations)'
    print(f"{report['verdict']}: {n}/{a.k} permutations changed output content")
    if a.json: json.dump(report, open(a.json, 'w'), indent=1)
    if not a.keep: shutil.rmtree(tmp, ignore_errors=True)
    return 1 if n else 0


if __name__ == '__main__':
    sys.exit(main())
