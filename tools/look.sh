#!/bin/bash
# tools/look.sh AREA OUT.jpg "X,Z,HEADING[,TILT]" ... : draw the map from any street position at eye height, with Blender
# CPU=1 leaves the graphics card alone (slower), FAR=150 draws only what is that near (less memory), TREES= leaves the trees out.
# FROM=D:/ac-sjc/build/dist-wide4 draws a kept copy of the map instead, also while a build is writing new models.
AREA=$1; . "$(dirname "$0")/env.sh"; O=$2; shift 2
mapfile -t C < <("$PY" - "$OUT/heights.pkl" "$PIPE" "$@" <<'P' | tr -d '\r'
import math, pickle, sys
sys.path.insert(0, sys.argv[2]); import surface
n = pickle.load(open(sys.argv[1], "rb")); surface.settle(n); G = surface.Ground(n)
for a in sys.argv[3:]: x, z, h, *t = map(float, a.split(",")); r = math.radians(h); print(f"{x},{float(G([x], [z])[0]) + 1.7:.2f},{z},{math.sin(r):.4f},{-math.cos(r):.4f},{t[0] if t else 5},60")
P
)
D=${FROM:-$DIST}; M=$OUT/models; [ -n "$FROM" ] && M=$D/content/tracks/$TRACK
T=$D/content/tracks/$TRACK/extension/trees/trees.txt; [ -f "$T" ] && export TREES=${TREES-$T}
"$BLENDER" -b --factory-startup -P "$PIPE/render.py" -- "$M" "$OUT/look" "${C[@]}" 2>&1 | grep -iE "error|Traceb" | head -3
"$PY" - "$O" "$OUT/look" ${#C[@]} <<'P'
import sys; from PIL import Image
n = int(sys.argv[3]); S = Image.new("RGB", (1800, 510 * ((n + 1) // 2)))
for i in range(n): S.paste(Image.open(f"{sys.argv[2]}{i}.png").convert("RGB").resize((897, 506)), (i % 2 * 903, i // 2 * 510))
S.save(sys.argv[1], quality=90); print(sys.argv[1])
P
