#!/bin/bash
# Build an area from map data to an installable track: tools/build.sh AREA [roads|models]
# SJC_JOBS=1 does one thing at a time: slower, for when little memory is free.
# "models" keeps the roads of the last build, which is enough after changes to buildings, trees or surfaces.
AREA=$1; . "$(dirname "$0")/env.sh"; mkdir -p "$OUT/models"; cd "$PIPE" || exit 1; D=$WORK/data; set -o pipefail
if [ "$2" != models ]; then
  { "$PY" network.py $D $OUT $AREA && "$PY" heights.py $D $OUT && "$PY" lanes.py $OUT && "$PY" sweep_points.py $OUT; } > $OUT/roads.log 2>&1 || { echo "ROADS FAILED"; tail -5 $OUT/roads.log; exit 1; }
  grep -E "chains, km|surveyed|largest gap|lanes \(" $OUT/roads.log
fi
"$PY" -c "import shopfront; shopfront.survey()" || exit 1  # a bad word in the survey shows now, not after ten minutes
[ "$SJC_JOBS" = 1 ] && export OPENBLAS_NUM_THREADS=1  # each process would reserve 1 GB for its threads
rm -f $OUT/models/*.kn5; alone() { [ "$SJC_JOBS" != 1 ] || wait $1; }
"$PY" -u mesh.py $D $OUT land > $OUT/land.log 2>&1 & a=$!; alone $a; "$PY" -u mesh.py $D $OUT city > $OUT/city.log 2>&1 & b=$!
wait $a || { echo "LAND FAILED"; tail -5 $OUT/land.log; kill $b; exit 1; }; wait $b || { echo "CITY FAILED"; tail -5 $OUT/city.log; exit 1; }
"$PY" buses.py stand $WORK/buses/show $D $OUT && "$PY" -X utf8 planting.py $D $OUT || { echo "BUSES OR TREES FAILED"; exit 1; }
grep -hE "kn5|trees|poles|missing| s$" $OUT/land.log $OUT/city.log
# the checks read different things, so they run side by side
{ "$PY" export.py $OUT $WORK/ref/sp $DIST && "$PY" "$REPO/tools/check_starts.py" $OUT $DIST; } > $OUT/export.log 2>&1 & a=$!; alone $a
"$PY" "$REPO/tools/check_road_clear.py" $OUT > $OUT/clear.log 2>&1 & b=$!; alone $b
"$BLENDER" -b --factory-startup -P sweep.py -- $OUT 2>&1 | grep -E 'SWEEP|Error|Traceback' > $OUT/sweep.log & c=$!; alone $c
"$PY" "$REPO/tools/check_floating.py" $OUT $D $AREA > $OUT/floating.log 2>&1 & d=$!
wait $a; bad=$?; wait $b $c $d; head -12 $OUT/floating.log | cut -c1-160; cat $OUT/export.log; cut -c1-260 $OUT/clear.log; grep -vE "largest at|sizes" $OUT/sweep.log | cut -c1-330; ! grep "SWEEP FAULT\|Error" $OUT/sweep.log || bad=1; exit $bad
