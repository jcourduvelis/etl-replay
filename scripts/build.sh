#!/bin/bash
# build.sh CODE_REV SEED_REV SHUFFLE_SEED OUT_DB [test]
#   Builds dbt-synthea models at CODE_REV using the Synthea seed CSVs from SEED_REV.
#   SHUFFLE_SEED=0 keeps CSV row order; otherwise rows (not header) are permuted with that RNG seed.
#   If 5th arg is 'test', instead runs `dbt test` (code at CODE_REV) against an existing OUT_DB copy.
set -u; HERE=$(cd $(dirname $0)/.. && pwd); WORK=${WORK:-$HERE/work}
export DO_NOT_TRACK=1 DBT_SEND_ANONYMOUS_USAGE_STATS=False
CODE=$1; SEEDREV=$2; S=$3; OUT=$4; MODE=${5:-build}; R=$WORK/dbt-synthea
W=$(mktemp -d /tmp/etlr_XXXXXX); git -C $R archive $CODE | tar -x -C $W
rm -rf $W/seeds; git -C $R archive $SEEDREV seeds | tar -x -C $W; mkdir -p $W/dbt_packages; cp -r $WORK/pkgs/* $W/dbt_packages/
if [ "$S" != 0 ]; then python3 - "$W" "$S" <<'PY'
import glob,random,sys
random.seed(int(sys.argv[2]))
import csv
for f in sorted(glob.glob(sys.argv[1]+'/seeds/synthea/*.csv')):
    L=open(f).read().splitlines(True); h,b=L[0],L[1:]
    # line shuffle is only valid if no record spans lines (verified for all dbt-synthea seeds)
    assert len(L)==sum(1 for _ in csv.reader(open(f,newline=''))), f'{f}: quoted newline; line shuffle invalid'
    random.shuffle(b); open(f,'w').writelines([h]+b)
PY
fi
printf "synthea_omop_etl:\n  outputs:\n    dev: {type: duckdb, path: %s, schema: dbt_synthea_dev}\n  target: dev\n" "$OUT" > $W/profiles.yml
if [ $MODE = test ]; then (cd $W && dbt test --profiles-dir . > $OUT.test.log 2>&1); RC=$?
else rm -f $OUT; (cd $W && dbt seed --profiles-dir . > $OUT.log 2>&1 && dbt run --profiles-dir . >> $OUT.log 2>&1); RC=$?; fi
rm -rf $W; echo "$CODE $SEEDREV $S $MODE rc=$RC" >> $(dirname $OUT)/builds.txt; exit $RC
