#!/bin/bash
# Simulate traffic all over the map and list where cars get stuck: scan.sh PYTHON BUILD_DIR ENGINE_DIR [SPACING_M]
here=$(dirname "$0")
PYTHONPATH=$here "$1" - "$2" "${4:-1500}" > "$2/places.txt" <<'P'
import pickle, sys
import numpy as np
L = pickle.load(open(sys.argv[1] + "/lanes.pkl", "rb"))["lanes"]
P = np.array([l["p"][len(l["p"]) // 2, :2] for l in L if not l["connector"]]); out = []
for p in P[np.random.default_rng(1).permutation(len(P))]:
    if all(np.hypot(*(p - q)) > float(sys.argv[2]) for q in out):
        out.append(p)
print("\n".join(f"{x:.0f} {z:.0f}" for x, z in out))
P
tr -d '\r' < "$2/places.txt" | xargs -P 6 -I{} sh -c "set -- {}; '$1' $here/simulate.py $2 $3 \$1 \$2 200" > "$2/scan.txt" 2>&1
echo "$(grep -c around "$2/scan.txt") places, $(grep around "$2/scan.txt" | grep -c ' 0 waits') without jams"
grep around "$2/scan.txt" | grep -v ' 0 waits'
