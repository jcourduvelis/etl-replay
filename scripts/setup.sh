#!/bin/bash
# Clean-room setup: clones dbt-synthea (full history) and pinned dbt packages into $WORK.
set -eu; HERE=$(cd $(dirname $0)/.. && pwd); source $HERE/pins.env
WORK=${WORK:-$HERE/work}; mkdir -p $WORK; cd $WORK
[ -d dbt-synthea ] || git clone -q $DBT_SYNTHEA_URL dbt-synthea
git -C dbt-synthea cat-file -e $DBT_SYNTHEA_HEAD || { echo "pinned HEAD missing"; exit 1; }
mkdir -p pkgs; cd pkgs
cl(){ [ -d $1 ] || git clone -q $2 $1; git -C $1 checkout -q $3; }
cl dbt_utils https://github.com/dbt-labs/dbt-utils.git $DBT_UTILS_SHA
cl dbt_expectations https://github.com/metaplane/dbt-expectations.git $DBT_EXPECTATIONS_SHA
cl dbt_date https://github.com/godatadriven/dbt-date.git $DBT_DATE_SHA
echo "setup ok: $WORK"
