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
P = np.load(b / "sweep.npy"); bad = defaultdict(list); down = Vector((0, -1, 0)); names, parts = [], []
for f in (b / "models").glob("*.kn5"):
    for n in kn5.loads(f.read_bytes())["root"]["children"]:
        if n["type"] == 2 and n["name"][0].isdigit():  # only surfaces the car can touch
            v = np.frombuffer(n["vertices"], "<f4").reshape(-1, 11)[:, :3].copy(); t = np.frombuffer(n["indices"], "<u2").reshape(-1, 3).copy()
            parts.append((v, t, len(names), v[:, 0].min(), v[:, 0].max())); names.append(n["name"].split("_")[0])


def tree_of(x0, x1):
    V, T, N, base = [], [], [], 0
    for v, t, name, lo, hi in parts:
        if hi > x0 and lo < x1:
            V.append(v); T.append(t.astype(np.int32) + base); N.append(np.full(len(t), name)); base += len(v)
    return BVHTree.FromPolygons(np.vstack(V).tolist(), np.vstack(T).tolist(), all_triangles=True), np.concatenate(N)


cuts = np.quantile(P[:, 2], np.linspace(0, 1, 13)); cuts[-1] += 1; tree = None
for x0, x1 in zip(cuts, cuts[1:]):  # in strips, because the whole city at once needs many gigabytes
    del tree
    tree, N = tree_of(x0 - 15, x1 + 15); I = np.flatnonzero((P[:, 2] >= x0) & (P[:, 2] < x1)); S = P[I]
    for off in (-.9, 0, .9):
        Q = S[:, 2:5] + np.c_[S[:, 5] * off, np.zeros(len(S)), S[:, 6] * off]; last = None
        for k, q in enumerate(Q):
            h, _, i, _ = tree.ray_cast(Vector((q[0], q[1] + 2, q[2])), down, 12)
            at = (int(S[k, 1]), q[0], q[1], q[2])
            if h is None: bad["nothing under the wheel"].append(at)
            elif names[N[i]] != "1ROAD": bad["on " + names[N[i]]].append((*at, h.y - q[1]))
            elif abs(h.y - q[1]) > .12: bad["road height differs over 12 cm"].append((*at, h.y - q[1]))
            same = k and I[k] == I[k - 1] + 1 and (S[k, :2] == S[k - 1, :2]).all()
            if same and h is not None and last is not None and abs((h.y - last) - (q[1] - Q[k - 1][1])) > .06: bad["bump over 6 cm in 1 m"].append((*at, h.y - last))
            last = h.y if h is not None else None
            if same:
                for up in (.5, 1.5):
                    a = Vector(Q[k - 1]) + Vector((0, up, 0)); d = Vector(q) + Vector((0, up, 0)) - a
                    if d.length > .01:
                        w, _, i, _ = tree.ray_cast(a, d.normalized(), d.length)
                        if w is not None: bad["blocked by " + names[N[i]]].append(at)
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
fault = sorted({(what, int(round(q[1] / 10) * 10), int(round(q[3] / 10) * 10)) for what, r in bad.items() for q in r if q[0] == 0 and (what.startswith(("on ", "blocked", "nothing")) or what.startswith("road height") and abs(q[4]) > .5)})  # plain driving lanes only
if fault: print("SWEEP FAULT, a lane has a hole, a step or something standing on it:", fault[:12])
