"""Corner buildings that were drawn from one street only: lists the walls towards another street that are still guessed, longest first.

python -X utf8 tools/corners.py AREA [HOW MANY]     each line: building, direction and length of the open wall, its place, the street, and the photo that sees it best

Before that, buildings drawn on the wrong side: the photo they were drawn from stands more than 30 m behind the wall. Move "to" to the other side.
"""
import json, math, pickle, sys
from collections import Counter
from pathlib import Path
import numpy as np, shapely
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "tools")]
import buildings, detail, network, photos, shopfront
area, most = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 40
F = json.loads((ROOT / "survey" / area / "fronts.json").read_text(encoding="utf8")); D = detail.load(str(photos.WORK / "data"), area)["osm"] + detail.traced(photos.WORK / "data")
road = pickle.load(open(photos.WORK / "build" / area / "scene.pkl", "rb"))["road"]; shapely.prepare(road)
S = [(t["name"], shapely.LineString(p)) for _, k, t, p in D if k == "way" and t.get("highway") in ("trunk", "primary", "secondary", "tertiary", "residential", "unclassified", "living_street") and t.get("name") and len(p) > 1]; ST = shapely.STRtree([s for _, s in S])
B = {str(i): q for i, k, t, p in D if "building" in t and len(p) > 3 for q in [buildings.trimmed(str(i), t, p, road, Counter())] if q is not None}; ids = list(B); T = shapely.STRtree([B[i] for i in ids]); out = []
seen = {i["id"]: i["geometry"]["coordinates"] for f in (photos.WORK / "photos/near").glob("*.json") for i in json.loads(f.read_text())}
for n, f in F.items():
    if n not in B: continue
    R = shapely.get_coordinates(shapely.geometry.polygon.orient(B[n], 1).exterior)
    faces = [(float(np.hypot(*(b - a))), math.degrees(math.atan2((b - a)[1], (b - a)[0])) % 360, (a + b) / 2, np.array([(b - a)[1], -(b - a)[0]])) for a, b in zip(R, R[1:])]
    if f["photo"] in seen:
        c = np.array(network.project(*seen[f["photo"]]), float); front = [float((c - m) @ nn / L) for w in f["walls"] for L, to, m, nn in faces if L > 2 and abs((w["to"] - to + 180) % 360 - 180) < 40]
        if front and max(front) < -30: print(n, "is drawn on the wrong side? Its photo", f["photo"], f"stands {-max(front):.0f} m behind the wall")
    for L, to, m, nn in faces:
        if L < 6 or any(abs((w["to"] - to + 180) % 360 - 180) < 40 for w in f["walls"]): continue
        ray = shapely.LineString([m + nn / L * .3, m + nn / L * 14])
        if any(ids[k] != n for k in T.query(ray, predicate="intersects")): continue
        k = int(ST.nearest(shapely.Point(m + nn / L * 7)))
        if S[k][1].distance(ray) < .1: out.append((L, n, to, m, nn / L, S[k][0]))
out.sort(key=lambda o: -o[0]); print(len(out), "walls towards a street are still guessed on", len({o[1] for o in out}), "drawn buildings")
for L, n, to, m, nn, name in out[:most]:
    best = None
    for i in photos.near(*(m + nn * 9), 28):
        v = m - (i["x"], i["z"]); d = float(np.hypot(*v)); off = abs((math.degrees(math.atan2(v[0], -v[1])) - i["computed_compass_angle"] + 180) % 360 - 180)
        if d > 5 and off < 42 and -v @ nn / d > .35: s = -v @ nn / d * 2 - off / 40 + (i["captured_at"] > 1.6e12) * .6 - abs(d - 14) / 20; best = max(best or (-9, ""), (s, i["id"]))
    print(n, f"to {to:.0f}, {L:.1f} m", f"at {m[0]:.0f},{m[1]:.0f}", name, "photo " + best[1] if best else "no photo")
