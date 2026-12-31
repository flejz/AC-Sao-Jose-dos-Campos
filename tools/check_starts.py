"""Check that every starting place puts the car on a lane, on the road and facing along it: tools/check_starts.py BUILD_DIR [DIST_DIR]"""
import pickle, re, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import kn5
b = Path(sys.argv[1]); dist = Path(sys.argv[2]) if len(sys.argv) > 2 else b / "dist"
L = [l for l in pickle.load(open(b / "lanes.pkl", "rb"))["lanes"] if not l["connector"]]
P = np.vstack([l["p"][:-1] for l in L]); D = np.vstack([np.diff(l["p"], axis=0) for l in L]); D /= np.maximum(np.linalg.norm(D[:, :2], axis=1), 1e-9)[:, None]; S = []
for n in kn5.loads((b / "models/ground.kn5").read_bytes())["root"]["children"]:
    if n["type"] == 1 and n["name"].startswith(("AC_PIT", "AC_START", "AC_HOTLAP")):
        m = np.array(n["matrix"]).reshape(4, 4); S.append((n["name"], *m[3, :3], m[2, 0], m[2, 2]))
for f in dist.glob("extension/lua/new-modes/*/dados_largadas.lua"):
    for q in re.findall(r'nome = "([^"]+)", x = ([-\d.]+), y = ([-\d.]+), z = ([-\d.]+), dx = ([-\d.]+), dy = [-\d.]+, dz = ([-\d.]+)}', f.read_text(encoding="utf8")): S.append((q[0], *map(float, q[1:])))
bad = []
for n, x, y, z, dx, dz in S:
    d = np.hypot(P[:, 0] - x, P[:, 1] - z); k = d.argmin(); c = (D[k, 0] * dx + D[k, 1] * dz) / np.hypot(dx, dz)
    off = abs((x - P[k, 0]) * D[k, 1] - (z - P[k, 1]) * D[k, 0])
    if off > .5 or d[k] > 4 or not -.3 < y - P[k, 2] < .4 or c < .97: bad.append(f"{n}: {off:.1f} m beside the lane, {y - P[k, 2]:.2f} m above it, direction {c:.2f}")
print(len(S), "starting places, wrong:", len(bad), *bad[:10], sep="\n  "); sys.exit(bool(bad) or not S)
