#!/bin/bash
# tools/game.sh AREA install        copy the last build into the game, with our own traffic once tools/traffic.sh has built it
# tools/game.sh AREA play [CAR]     start the game on it and leave it open
# tools/game.sh AREA views          photograph every view of survey/AREA/views.json in game, next to the real photo, and measure FPS; name another list of survey/AREA last to use that one
AREA=$1; . "$(dirname "$0")/env.sh"; T=$GAME/content/tracks/$TRACK; M=$GAME/extension/lua/new-modes/$MODE; FROM=$DIST/extension/lua/new-modes/$MODE; [ "$MODE" = "${TRACK}_traffic" ] && FROM=$OUT/own/extension/lua/new-modes/$MODE
[ -n "$TRACK" ] && [ -n "$MODE" ] || exit 1
open() { powershell -NoProfile -c "if(Get-Process acs -EA SilentlyContinue){exit 0}else{exit 1}"; }
run() { pwsh -NoProfile -File "$REPO/tools/game.ps1" -Track $TRACK -Mode $MODE -Game $GAME "$@"; }
case $2 in
install) open && { echo "FAILED: the game is open"; exit 1; }
  [ -f "$DIST/content/tracks/$TRACK/models.ini" ] || { echo "FAILED: no complete build in $DIST"; exit 1; }
  [ -f "$DIST/extension/lua/new-modes/$MODE/mode.lua" ] || { rm -rf "$T"; cp -r "$DIST/content" "$GAME/" && diff -rq "$DIST/content/tracks/$TRACK" "$T" && echo "installed $TRACK" || exit 1; [ "$MODE" = "${TRACK}_traffic" ] || { echo "no traffic mode yet: see tools/traffic.sh"; exit; }; bash "$REPO/tools/traffic.sh" $AREA install; exit; }
  rm -rf "$T" "$M"; cp -r "$DIST/content" "$DIST/extension" "$GAME/" && diff -rq "$DIST/content/tracks/$TRACK" "$T" && diff -rq "$DIST/extension/lua/new-modes/$MODE" "$M" && echo "installed $TRACK";;
play) run ${3:+-Car $3};;
views) [ "$3" = wheel-is-clear ] || { echo "Ask first: this opens the game. Run it only after the player says it is fine now: tools/game.sh $AREA views wheel-is-clear"; exit 1; }; open && { echo "FAILED: the game is open"; exit 1; }
  L=$REPO/survey/$AREA/${4:-views}.json; S=$OUT/${4:-views}; mkdir -p "$S"; rm -f "$S"/*.jpg
  "$PY" "$REPO/tools/pairs.py" lua "$L" "$S/" "$OUT/heights.pkl" > "$S/probe.lua" || exit 1
  trap 'cp "$FROM/mode.lua" "$M/mode.lua"' EXIT; cat "$S/probe.lua" >> "$M/mode.lua"
  run -Views -Seconds $((120 + 12 * $(grep -c heading "$L"))); "$PY" "$REPO/tools/pairs.py" sheet "$L" "$S/";;
*) sed -n 2,4p "$0"; exit 1;;
esac
