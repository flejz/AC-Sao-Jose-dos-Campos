"""Look in the finished models for buildings that do not reach the ground: tools/check_floating.py BUILD_DIR DATA AREA

Along every outline the lowest piece of wall is compared with the ground below it. A wall that starts higher than a person is an overhang, an upper floor
or the edge of an open roof, and is right as long as something of the same building (a post, a wall further in) stands on the ground. Exits with an error if light shows under more than a few walls.
"""
import sys
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import detail, kn5, landmarks, shopfront, survey

b = Path(sys.argv[1]); D = detail.load(sys.argv[2], sys.argv[3]); name = {i: t.get("name", "") for i, _, t, _ in D["osm"]}


def triangles(*files):
    """Corners of all triangles of some models, (n, 3, 3), and whether each stands upright."""
    out = []
    for n in (n for f in files for n in kn5.loads(f.read_bytes())["root"]["children"]):
        if n["type"] == 2: v = np.frombuffer(n["vertices"], "<f4").reshape(-1, 11)[:, :3].astype(float); out.append(v[np.frombuffer(n["indices"], "<u2").reshape(-1, 3).astype(int)])
    t = np.concatenate(out); g = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); s = np.linalg.norm(g, axis=1); return t[s > 1e-6], (np.abs(g[:, 1]) / np.maximum(s, 1e-9))[s > 1e-6] < .2


P, who, shape = [], [], {}
for i, k, t, p in D["osm"]:
    if "building" not in t or t["building"] == "roof" or len(p) < 4: continue
    shape[i] = shapely.make_valid(shapely.Polygon(p)).buffer(.3); line = shapely.LineString(p); q = shapely.get_coordinates(shapely.line_interpolate_point(line, np.arange(1, line.length, 2.0))); P.append(q); who += [i] * len(q)
P, who = np.vstack(P), np.array(who)
T, up = triangles(b / "models/ground.kn5"); T = T[~up]; tree = shapely.STRtree(shapely.points(P)); j, i = tree.query(shapely.polygons(T[:, :, [0, 2]]), "intersects"); ground = np.full(len(P), np.nan)
A, B, C = T[j, 0], T[j, 1], T[j, 2]; e, f, r = (B - A)[:, [0, 2]], (C - A)[:, [0, 2]], P[i] - A[:, [0, 2]]; w = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]; u, v = (r[:, 0] * f[:, 1] - r[:, 1] * f[:, 0]) / w, (e[:, 0] * r[:, 1] - e[:, 1] * r[:, 0]) / w
np.fmin.at(ground, i, A[:, 1] + u * (B - A)[:, 1] + v * (C - A)[:, 1])
T, up = triangles(*(b / "models").glob("city*.kn5")); T = T[up]; lo, hi = T[:, :, [0, 2]].min(1), T[:, :, [0, 2]].max(1); far = np.argmax(np.stack([np.hypot(*(T[:, a] - T[:, (a + 1) % 3])[:, [0, 2]].T) for a in range(3)]), 0); n = np.arange(len(T))
S = shapely.linestrings(np.stack([T[n, far][:, [0, 2]], T[n, (far + 1) % 3][:, [0, 2]]], 1)); s, i = tree.query(S, "dwithin", .35); foot = np.full(len(P), np.inf); np.minimum.at(foot, i, T[s, :, 1].min(1))
ok = np.isfinite(ground) & np.isfinite(foot); gap = np.where(ok, foot - ground, -9); HEAD = 2.2; walls = shapely.STRtree(shapely.points(T[:, :, [0, 2]].mean(1)))
for k in np.unique(who[gap > HEAD]):  # does anything of it stand on the ground?
    mine = who == k; low = T[walls.query(shape[k], "intersects"), :, 1]; g = ground[mine & ok]
    if len(low) and low.min() < g.max() + .05: gap[mine & (gap > HEAD)] = -9
bad = gap > .05; ids = np.unique(who[bad]); worst = sorted(((float(gap[who == k].max()), int(bad[who == k].sum()), int(k)) for k in ids), reverse=True)
print(f"walls looked at: {ok.sum()} places on {len(np.unique(who[ok]))} buildings; {len(ids)} buildings with a gap under a wall")
for g, m, k in worst[:25]: print(f"  {g:.1f} m, {m} places: {k} {name[k]} {'(own model)' if k in landmarks.WHAT else ''} at {P[who == k].mean(0).round().astype(int).tolist()}")
known = {str(e[0]) for e in D["osm"] + detail.traced(sys.argv[2])}; lost = [(k, v.get("at") or v.get("_at")) for k, v in {**survey.facts("buildings"), **shopfront.survey()}.items() if k not in known]
if lost: print(f"{len(lost)} surveyed buildings are not in the map data, give them the number of the building at that place:", lost[:10])
sys.exit(len(ids) > 5 or bool(lost))
