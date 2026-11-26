"""Unit tests for dbt_order_check's comparison logic (no dbt needed).
Run: python3 tools/tests/test_order_check.py"""
import os, re, sys, tempfile, subprocess
import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import dbt_order_check as oc  # noqa: E402

TMP = tempfile.mkdtemp(prefix='oc_test_')


def db(name, sql):
    p = os.path.join(TMP, name + '.duckdb')
    con = duckdb.connect(p); con.execute('create schema s'); con.execute(sql); con.close()
    return p


def changed(a, b, ign=None, schema='s'):
    r = re.compile(ign) if ign else None
    return oc.diff(oc.snapshot(a, schema, r), oc.snapshot(b, schema, r))


def test_row_order_alone_is_not_a_change():
    a = db('o1', "create table s.t as select * from (values (1,'x'),(2,'y')) v(k,val)")
    b = db('o2', "create table s.t as select * from (values (2,'y'),(1,'x')) v(k,val)")
    assert changed(a, b) == {}


def test_compared_value_change_detected():
    a = db('v1', "create table s.t as select * from (values (1,'x'),(2,'y')) v(k,val)")
    b = db('v2', "create table s.t as select * from (values (1,'x'),(2,'z')) v(k,val)")
    assert 't' in changed(a, b)


def test_ignored_value_change_not_detected():
    a = db('i1', "create table s.t as select * from (values (1,'x'),(2,'y')) v(row_id,val)")
    b = db('i2', "create table s.t as select * from (values (7,'x'),(9,'y')) v(row_id,val)")
    assert changed(a, b, ign=r'_id$') == {}
    assert 't' in changed(a, b)            # but detected when not ignored


def test_ignored_column_type_change_not_detected():
    a = db('ty1', "create table s.t as select 1::integer as row_id, 'x' as val")
    b = db('ty2', "create table s.t as select 1::bigint  as row_id, 'x' as val")
    assert changed(a, b, ign=r'_id$') == {}
    assert 't' in changed(a, b)            # type change of a compared column is detected


def test_compared_column_type_change_detected():
    a = db('tc1', "create table s.t as select 1::integer as n")
    b = db('tc2', "create table s.t as select 1::double  as n")
    assert 't' in changed(a, b)            # text '1' vs '1.0' and type differ
    e = db('tc5', "create table s.t as select 1::integer as n")
    f = db('tc6', "create table s.t as select 1::bigint as n")   # same text '1', different type
    assert 't' in changed(e, f)


def test_internal_catalog_relations_excluded_in_main():
    p = os.path.join(TMP, 'main.duckdb')
    con = duckdb.connect(p); con.execute("create table t as select 1 as n"); con.close()
    assert set(oc.snapshot(p, 'main')) == {'t'}


def test_row_count_excludes_type_marker():
    a = db('rc1', "create table s.t as select * from (values (1),(2)) v(n)")
    b = db('rc2', "create table s.t as select * from (values (1),(2),(3)) v(n)")
    assert changed(a, b)['t']['row_count'] == [2, 3]


def test_first_seed_zero_rejected():
    proj = tempfile.mkdtemp(prefix='oc_proj_'); os.makedirs(os.path.join(proj, 'seeds'))
    open(os.path.join(proj, 'seeds', 'x.csv'), 'w').write('a\n1\n2\n')
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(HERE), 'dbt_order_check.py'), '--project', proj,
                        '--profile', 'p', '--schema', 's', '--seeds-glob', 'seeds/*.csv', '-k', '1', '--first-seed', '0'],
                       capture_output=True, text=True)
    assert r.returncode == 2 and 'first-seed' in r.stderr, (r.returncode, r.stderr)


if __name__ == '__main__':
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith('test_') and callable(fn):
            try: fn(); print('PASS', name)
            except Exception as e: fails += 1; print('FAIL', name, repr(e))
    print(f'{fails} failure(s)'); sys.exit(1 if fails else 0)
