#!/bin/bash
# tools/render.sh AREA : draw every view of survey/AREA/views.json next to the real photo, with Blender. The game is not opened.
AREA=$1; . "$(dirname "$0")/env.sh"; S=$OUT/render; mkdir -p "$S"; rm -f "$S"/*; B=$REPO/survey/$AREA/views.json
mapfile -t C < <("$PY" "$REPO/tools/pairs.py" cams "$B" "$S/" "$OUT/heights.pkl" | tr -d '\r'); [ ${#C[@]} -gt 0 ] || exit 1
T=$DIST/content/tracks/$TRACK/extension/trees/trees.txt; [ -f "$T" ] && export TREES=${TREES-$T}
"$BLENDER" -b --factory-startup -P "$PIPE/render.py" -- $OUT/models "$S/r" "${C[@]}" 2>&1 | grep -iE "error|Traceb" | head
"$PY" "$REPO/tools/pairs.py" sheet "$B" "$S/"
