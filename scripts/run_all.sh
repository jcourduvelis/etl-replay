#!/bin/bash
# Reproduces every result. Usage: WORK=<dir> scripts/run_all.sh   (after scripts/setup.sh)
set -u; HERE=$(cd $(dirname $0)/.. && pwd); export WORK=${WORK:-$HERE/work}; DB=$WORK/db; mkdir -p $DB
P=${PARALLEL:-6}; B=$HERE/scripts/build.sh; R=$WORK/dbt-synthea; source $HERE/pins.env
HEADREV=$(git -C $R rev-parse --short $DBT_SYNTHEA_HEAD)
EPIS="89188d1 6383f36 d9cb0f8 d2a21bc ae79114 4b958b2 236f52a"
LONG="236f52a^ 4b958b2^ ae79114^ c2bf3ea 9b27fa1^ 9b27fa1 $HEADREV"      # 20 shuffle seeds each
SHORT="89188d1^ 89188d1 6383f36^ 6383f36 d9cb0f8^ d9cb0f8 d2a21bc^ d2a21bc ae79114 4b958b2 236f52a"  # 5 seeds
NL=${N_LONG:-20}; NS=${N_SHORT:-5}
# phase 1: ground-truth builds (buggy = C^, fixed = C, both with C's seeds) + all shuffle builds
J=$WORK/jobs1.txt; > $J
for c in $EPIS; do mkdir -p $DB/ep_$c; echo "$c^ $c 0 $DB/ep_$c/buggy.duckdb" >> $J; echo "$c $c 0 $DB/ep_$c/fixed.duckdb" >> $J; done
for r in $LONG;  do d=$DB/sh_${r//^/_p}; mkdir -p $d; for s in $(seq 0 $NL); do echo "$r $r $s $d/s$s.duckdb" >> $J; done; done
for r in $SHORT; do d=$DB/sh_${r//^/_p}; mkdir -p $d; for s in $(seq 0 $NS); do echo "$r $r $s $d/s$s.duckdb" >> $J; done; done
xargs -P $P -L 1 $B < $J
# phase 2: existing tests. a = tests@buggy-commit, b = tests@fix-commit; each on buggy and fixed outputs (copies)
J=$WORK/jobs2.txt; > $J
for c in $EPIS; do d=$DB/ep_$c
  for t in a_buggy a_fixed b_buggy b_fixed; do src=${t#*_}; cp $d/$src.duckdb $d/t_$t.duckdb; rev=$c; [ ${t%%_*} = a ] && rev=$c^; echo "$rev $c 0 $d/t_$t.duckdb test" >> $J; done; done
xargs -P $P -L 1 $B < $J
# phase 3: E5 confound check (buggy/fixed under 5 shared permutations) and E8 tests-before-fix on two input orders
D=$WORK/db/e5pair; mkdir -p $D; J=$WORK/jobs3.txt; > $J
for s in 1 2 3 4 5; do echo "ae79114^ ae79114 $s $D/bug_s$s.duckdb" >> $J; echo "ae79114 ae79114 $s $D/fix_s$s.duckdb" >> $J; done
xargs -P $P -L 1 $B < $J
D=$WORK/db/sh_9b27fa1_p; for s in 0 1; do cp $D/s$s.duckdb $D/t_s$s.duckdb; echo "9b27fa1^ 9b27fa1^ 0 $D/t_s$s.duckdb test"; done | xargs -P 2 -L 1 $B
python3 $HERE/scripts/checks.py "$WORK" "$HERE/results"
python3 $HERE/scripts/e5_pair.py "$WORK" > "$HERE/results/e5_pair.json"
python3 $HERE/scripts/verify_independent.py "$WORK" > "$HERE/results/verify_independent.json"
python3 $HERE/scripts/matrix.py "$WORK" "$HERE/results"
