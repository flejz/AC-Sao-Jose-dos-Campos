"""Where is the next useful block? Per street: buildings along it that nobody surveyed yet, and how many of those a street photo shows.

python -X utf8 tools/coverage.py AREA [X,Z RADIUS]     needs a build of the area (for its roads)

The places of the photos are kept in WORK/drafts/coverage_AREA_....json; delete that file to ask Mapillary again. "seen" means a photo from 2020 or later
stands within 26 m, looks that way, and no other building is in between. A tree or a bus may still hide the front.
Landmarks with a model of their own and outlines under 30 m², which the map never builds, are left out, and so are those in a draft of a helper (WORK/drafts/fronts_TAG.json, facts_TAG.json).
"""
import json, os, pickle, sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "tools")]
import landmarks, mesh, photos, shopfront, survey

WORK = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")); area = sys.argv[1]
mid = np.array([float(v) for v in sys.argv[2].split(",", 1)]) if len(sys.argv) > 2 else np.array([-1200., -1850.]); reach = float(sys.argv[3]) if len(sys.argv) > 3 else 700.
kept = WORK / f"drafts/coverage_{area}_{mid[0]:.0f}_{mid[1]:.0f}_{reach:.0f}.json"
if not kept.exists():
    steps = np.arange(-reach, reach + 95, 190); spots = [mid + (x, z) for x in steps for z in steps]; found = {}
    for some in ThreadPoolExecutor(4).map(lambda p: photos.near(*p, 95), spots):
        for i in some: found[i["id"]] = [i["id"], i["x"], i["z"], i["computed_compass_angle"], i["captured_at"]]
    kept.parent.mkdir(exist_ok=True); kept.write_text(json.dumps(list(found.values())))
shots = [i for i in json.loads(kept.read_text()) if i[4] > 1577836800000]; at = np.array([i[1:3] for i in shots], float); turn = np.radians([i[3] for i in shots]); look = np.c_[np.sin(turn), -np.cos(turn)]; near = cKDTree(at)

net = pickle.load(open(WORK / f"build/{area}/heights.pkl", "rb")); line = np.vstack([c["xz"] for c in net["chains"]]); street, points = [], []
for c in net["chains"]:
    for i, (w, _) in enumerate(c["owner"]): q = c["xz"][:-1][c["seg"] == i]; points.append(q); street += [net["ways"][w]["road"]["name"] or "no name"] * len(q)
roads = cKDTree(np.vstack(points)); shape = {str(i): shapely.make_valid(shapely.Polygon(q)) for i, t, q in mesh.footprints(WORK / "data", net, line) if "building" in t and i not in landmarks.WHAT}
ids = list(shape); tree = shapely.STRtree(list(shape.values())); known = shopfront.survey().keys() | {k for k, v in survey.facts("buildings").items() if v.get("facade") or v.get("building")} | {k for f in (WORK / "drafts").glob("f*ts_*.json") if f.name.startswith(("fronts_", "facts_")) for k in json.loads(f.read_text(encoding="utf8"))}; streets = defaultdict(lambda: [0, 0, []])
left = {}
for k, g in shape.items():
    if g.geom_type != "Polygon" or g.area < 30 or k in known or np.hypot(*(np.array(g.centroid.coords[0]) - mid)) > reach: continue
    edge = shapely.get_coordinates(shapely.segmentize(g.exterior, 2)); d, n = roads.query(edge); j = d.argmin(); m = edge[j]
    if d[j] > 14: continue  # not along a street
    seen = False
    for p in near.query_ball_point(m, 26):
        v = m - at[p]; r = np.hypot(*v)
        if r > 4 and v @ look[p] / r > .5 and all(ids[u] == k for u in tree.query(shapely.LineString([at[p], m - v / r * .6]), predicate="intersects")): seen = True; break
    s = streets[street[n[j]]]; s[0] += 1; s[1] += seen
    if seen: s[2].append(m); left[k] = [*map(round, g.centroid.coords[0])]
print(f"{len(shots)} photos; not surveyed: {sum(s[0] for s in streets.values())} buildings, {sum(s[1] for s in streets.values())} of them seen")
(WORK / f"drafts/seen_{area}_{mid[0]:.0f}_{mid[1]:.0f}.json").write_text(json.dumps(left))  # building number: place; cut to pieces for tools/facades.py AREA list
for name, (n, seen, where) in sorted(streets.items(), key=lambda e: -e[1][1])[:25]:
    if seen: x, z = np.median(where, 0); print(f"{name:40s} seen {seen:3d} of {n:3d}   python tools/facades.py {area} {x:.0f},{z:.0f} 80 NAME")
