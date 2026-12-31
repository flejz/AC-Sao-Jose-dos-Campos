"""Which stores still have no front of their own, street by street, and what they may be called.

Usage: python -X utf8 tools/street_names.py AREA PLACES.geojsonseq

PLACES comes from Overture Maps:  overturemaps download --bbox=WEST,SOUTH,EAST,NORTH -f geojsonseq --type=place -o PLACES.geojsonseq
Writes WORK/drafts/names.json (names of places in or near each building) for street_photos.py. A name in it is a hint for reading a sign, no proof that the shop is there.
"""
import collections, json, os, sys
from pathlib import Path

import shapely

ROOT = Path(__file__).resolve().parent.parent; WORK = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")); sys.path[:0] = [str(ROOT / "pipeline")]
import detail, network

area = sys.argv[1]; D = detail.load(str(WORK / "data"), area)["osm"]; read = lambda n: json.loads((ROOT / "survey" / area / n).read_text(encoding="utf8"))
G = {str(i): detail.polygon(p) for i, k, t, p in D if "building" in t and k == "way"}; ids = list(G); T = shapely.STRtree([G[i] for i in ids]); N = collections.defaultdict(list); inside = set()
for l in open(sys.argv[2], encoding="utf8"):
    f = json.loads(l.strip("\x1e \n")); q = f["properties"]
    if q.get("confidence", 0) < .4: continue
    p = shapely.Point(*map(float, network.project(*f["geometry"]["coordinates"]))); a = (q.get("addresses") or [{}])[0].get("freeform") or ""
    for n in T.query(p.buffer(18)):
        d = G[ids[n]].distance(p)
        if d < 18: N[ids[n]].append((round(d), q["names"]["primary"], a[:40]))
        if d == 0: inside.add(ids[n])
(WORK / "drafts").mkdir(exist_ok=True); (WORK / "drafts/names.json").write_text(json.dumps({k: sorted(v)[:14] for k, v in N.items()}, ensure_ascii=False), encoding="utf8")
signs, drawn = read("buildings.json"), read("fronts.json"); R = [(t["name"], shapely.LineString(p)) for i, k, t, p in D if k == "way" and t.get("highway") and t.get("name") and len(p) > 1]; S = shapely.STRtree([r[1] for r in R])
shops = {k for k in G if k in inside or signs.get(k, {}).get("sign") or signs.get(k, {}).get("shop:front", "none") != "none"}; left = collections.Counter(R[int(S.nearest(G[k]))][0] for k in shops - set(drawn))
print(len(shops), "buildings hold a store or office,", len(shops & set(drawn)), "of them have a front drawn from photos"); [print(n, s) for s, n in left.most_common()]
