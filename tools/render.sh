#!/bin/bash
# tools/render.sh AREA [PHOTO ...] : draw every view of survey/AREA/views.json, or the places of the given photos, next to the real photo, with Blender. The game is not opened.
# CPU=1, FAR=150, TREES= and FROM= work as in look.sh.
AREA=$1; . "$(dirname "$0")/env.sh"; S=$OUT/render; mkdir -p "$S"; rm -f "$S"/*; B=$REPO/survey/$AREA/views.json
shift; [ $# = 0 ] || { B=$S/views.json; "$PY" "$REPO/tools/photos.py" of "$AREA" "$B" "$@" || exit 1; }
mapfile -t C < <("$PY" "$REPO/tools/pairs.py" cams "$B" "$S/" "$OUT/heights.pkl" | tr -d '\r'); [ ${#C[@]} -gt 0 ] || exit 1
D=${FROM:-$DIST}; M=$OUT/models; [ -n "$FROM" ] && M=$D/content/tracks/$TRACK
T=$D/content/tracks/$TRACK/extension/trees/trees.txt; [ -f "$T" ] && export TREES=${TREES-$T}
"$BLENDER" -b --factory-startup -P "$PIPE/render.py" -- "$M" "$S/r" "${C[@]}" 2>&1 | grep -iE "error|Traceb" | head
"$PY" "$REPO/tools/pairs.py" sheet "$B" "$S/"
