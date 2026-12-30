"""Check that every road can be driven in the exported models: road under the wheels, nothing in the way.

Usage: blender -b --factory-startup -P pipeline/sweep.py -- BUILD_DIR      (after sweep_points.py)
"""
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, str(Path(__file__).parent))
import kn5
b = Path(sys.argv[sys.argv.index("--") + 1])
V, T, N, base = [], [], [], 0
for f in (b / "models").glob("*.kn5"):
    for n in kn5.loads(f.read_bytes())["root"]["children"]:
        if n["type"] == 2 and n["name"][0].isdigit():  # only surfaces the car can touch
            v = np.frombuffer(n["vertices"], "<f4").reshape(-1, 11)[:, :3]; t = np.frombuffer(n["indices"], "<u2").reshape(-1, 3).astype(int)
            V.append(v); T.append(t + base); N += [n["name"].split("_")[0]] * len(t); base += len(v)
tree = BVHTree.FromPolygons(np.vstack(V).tolist(), np.vstack(T).tolist(), all_triangles=True)
P = np.load(b / "sweep.npy"); bad = defaultdict(list); down = Vector((0, -1, 0))
for off in (-.9, 0, .9):
    Q = P[:, 2:5] + np.c_[P[:, 5] * off, np.zeros(len(P)), P[:, 6] * off]; last = None
    for k, q in enumerate(Q):
        h, _, i, _ = tree.ray_cast(Vector((q[0], q[1] + 2, q[2])), down, 12)
        at = (int(P[k, 1]), q[0], q[1], q[2])
        if h is None: bad["nothing under the wheel"].append(at)
        elif N[i] != "1ROAD": bad["on " + N[i]].append((*at, h.y - q[1]))
        elif abs(h.y - q[1]) > .12: bad["road height differs over 12 cm"].append((*at, h.y - q[1]))
        same = k and (P[k, :2] == P[k - 1, :2]).all()
        if same and h is not None and last is not None and abs((h.y - last) - (q[1] - Q[k - 1][1])) > .06: bad["bump over 6 cm in 1 m"].append((*at, h.y - last))
        last = h.y if h is not None else None
        if same:
            for up in (.5, 1.5):
                a = Vector(Q[k - 1]) + Vector((0, up, 0)); d = Vector(q) + Vector((0, up, 0)) - a
                if d.length > .01:
                    w, _, i, _ = tree.ray_cast(a, d.normalized(), d.length)
                    if w is not None: bad["blocked by " + N[i]].append(at)
print(f"SWEEP {len(P)} points x 3 tracks")
for what, r in sorted(bad.items(), key=lambda e: -len(e[1])):
    r = np.array(r); kinds = [int((r[:, 0] == k).sum()) for k in range(4)]
    cells = defaultdict(int)
    for x, z in np.round(r[:, [1, 3]] / 25) * 25: cells[int(x), int(z)] += 1
    if r.shape[1] > 4:
        real = np.abs(r[r[:, 0] != 3][:, 4]); print(f"SWEEP   sizes apart from turnarounds, cm: median {np.median(real) * 100:.0f}, 90% {np.percentile(real, 90) * 100:.0f}, largest {real.max() * 100:.0f}" if len(real) else "SWEEP   only on turnarounds")
        top = r[r[:, 0] != 3]; print("SWEEP   largest at", [(round(q[1]), round(q[3]), round(q[4] * 100)) for q in top[np.argsort(-np.abs(top[:, 4]))][:1500:60]])
    if "blocked" in what: print("SWEEP   apart from turnarounds at", np.round(r[r[:, 0] != 3][:, :4], 1).tolist()[:12])
    print(f"SWEEP {what}: {len(r)} (lanes {kinds[0]}, junction paths {kinds[1]}, centre lines {kinds[2]}, turnarounds {kinds[3]}); {len(cells)} places, worst {sorted(cells.items(), key=lambda c: -c[1])[:8]}")
