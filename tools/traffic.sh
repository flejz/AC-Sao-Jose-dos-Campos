#!/bin/bash
# tools/traffic.sh AREA build       put our own traffic mode together and test it without the game (about a minute)
# tools/traffic.sh AREA install     copy it into the game, next to the mode that is there; build the area first, its lamps give the clock
# tools/traffic.sh AREA play [CAR]  start the game with it. Ask the player first: this opens the game
AREA=$1; . "$(dirname "$0")/env.sh"; OWN=${TRACK}_traffic; FROM=$OUT/own/extension/lua/new-modes/$OWN; TO=$GAME/extension/lua/new-modes/$OWN
case $2 in
build) [ -f "$WORK/cars/hatch_white.kn5" ] || "$PY" -X utf8 "$PIPE/cars.py" "$WORK/cars" || exit 1
  [ -d "$WORK/ref/sp" ] && OTHER=$WORK/ref/sp; "$PY" -X utf8 "$PIPE/share.py" "$OUT" "$WORK/cars" "$WORK/buses" $OTHER && "$PY" -X utf8 "$REPO/tools/mode_test.py" "$FROM" "$GAME" || exit 1
  i=0; for at in ${SPOTS:--1215,-1743 -1130,-1350 -600,-2190 -1380,-2280}; do "$PY" -X utf8 "$REPO/tools/drive_test.py" "$OUT" "$at" 180 160 & p[i++]=$!; done; for q in ${p[@]}; do wait $q || bad=1; done; exit ${bad:-0};;
install) tasklist | grep -qi "^acs" && { echo "FAILED: the game is open"; exit 1; }; [ -f "$FROM/mode.lua" ] || { echo "FAILED: build it first"; exit 1; }
  rm -rf "$TO"; cp -r "$FROM" "$TO" && diff -rq "$FROM" "$TO" && echo "installed $OWN";;
play) pwsh -NoProfile -File "$REPO/tools/game.ps1" -Track $TRACK -Mode $OWN -Game "$GAME" ${3:+-Car $3};;
*) sed -n 2,4p "$0"; exit 1;;
esac
