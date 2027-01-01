"""Look in the finished models for anything standing on the carriageway, or land lying over it: tools/check_road_clear.py BUILD_DIR

Every upright surface is cut at 0.5, 1.2 and 2.2 m above the road; ground surfaces must not rise above it. Also checks that far-away versions of things cannot show up close. Exits with an error if something is found.
"""
import collections, os, pickle, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import kn5, surface

PAINT = {"asphalt", "white", "yellow", "zebra", "wear", "arrows", "decals", "red"}  # belongs on the road; judged only where it stands upright
AIR = {"trees", "spray", "bloom"}  # see-through corners of flat trees, and twigs over the kerb that never hang below 3 m
b = Path(sys.argv[1]); road = pickle.load(open(b / "scene.pkl", "rb"))["road"].buffer(-.35); shapely.prepare(road)
net = pickle.load(open(b / "heights.pkl", "rb")); surface.settle(net); G = surface.Ground(net)
decks = shapely.union_all([shapely.LineString(c["xz"][i:i + 2]).buffer(14) for c in net["chains"] for i in np.flatnonzero(surface.layers(net, c) != 0)]); shapely.prepare(decks)


def on_road(q): return q[shapely.contains_xy(road, q[:, 0], q[:, 2]) & ~shapely.contains_xy(decks, q[:, 0], q[:, 2])]


def look(f):
    bad = []; rng = np.random.default_rng(1); m = kn5.loads(f.read_bytes())
    for n in m["root"]["children"]:
        if n["type"] != 2: continue
        k = m["materials"][n["material"]]["name"]; v = np.frombuffer(n["vertices"], "<f4").reshape(-1, 11)[:, :3].astype(float); t = np.frombuffer(n["indices"], "<u2").reshape(-1, 3).astype(int)
        if 0 < n["lod_in"] < np.hypot(*(np.ptp(v[:, [0, 2]], axis=0) / 2)): bad.append(("far version can show up close: " + k, v[:1, [0, 2]]))
        if k in AIR or not road.intersects(shapely.box(*v[:, [0, 2]].min(0), *v[:, [0, 2]].max(0))): continue
        if f.stem == "ground" and k not in PAINT and k != "concrete":
            q = on_road(np.vstack([np.einsum("ijk,j->ik", v[t], w) for w in rng.dirichlet((1, 1, 1), 6)])); h = q[:, 1] - G(q[:, 0], q[:, 2]); hit = q[(h > .03) & (h < 60)]
            if len(hit): bad.append(("land over road: " + k, hit[:, [0, 2]]))
        g = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); t = t[np.abs(g[:, 1]) < .7 * np.linalg.norm(g, axis=1)]  # upright faces only: a street on a hill also rises
        if not len(t): continue
        a, c = v[t].reshape(-1, 3), v[np.roll(t, -1, 1)].reshape(-1, 3); g = G(a[:, 0], a[:, 2]); q = []; rise = c[:, 1] - a[:, 1]
        for up in (.5, 1.2, 2.2): w = (g + up - a[:, 1]) / np.where(np.abs(rise) < 1e-6, 1e9, rise); ok = (w > 0) & (w < 1); q.append(a[ok] + (c[ok] - a[ok]) * w[ok, None])
        q = on_road(np.vstack(q))
        if len(q): bad.append((k, q[:, [0, 2]]))
    return bad


if __name__ == "__main__":
    bad = collections.defaultdict(list)
    with ProcessPoolExecutor(int(os.environ.get("SJC_JOBS", 4))) as pool:
        for part in pool.map(look, [f for f in sorted((b / "models").glob("*.kn5"), key=lambda f: -f.stat().st_size) if f.stem != "structures"]):
            for k, p in part: bad[k].append(p)
    print("the road is clear" if not bad else "ON THE ROAD:")
    for k, p in sorted(bad.items(), key=lambda e: -sum(map(len, e[1]))): p = np.vstack(p); c = collections.Counter(map(tuple, np.round(p).astype(int).tolist())); print(f"  {k}: {len(c)} places, most {c.most_common(6)}")
    sys.exit(bool(bad))
