"""Real positions and widths for areas modelled in full detail, from data/detail_AREA.json (see fetch_detail.py). Other areas keep the general rules."""
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely import LineString, Polygon

import network

FOOTWAY = 2.3   # metres of footway left on each side when a street's width is worked out from the walls beside it
PARKING = 2.2   # metres of a row of parked cars
PLAZA, BIKE, GREEN, LOT, WALK = 8, 9, 2, 5, 1  # kinds of ground, see mesh.ground_mesh


@lru_cache(None)
def load(data, area):
    f = Path(data) / f"detail_{area}.json"
    if not f.exists(): return None
    d = json.loads(f.read_text(encoding="utf8")); out = {"osm": [], "seen": defaultdict(list)}
    for e in d["osm"]:
        g = [q for q in (e.get("geometry") or ([e] if "lat" in e else [])) if q]
        if g: out["osm"].append((e["id"], e["type"], e.get("tags", {}), np.c_[network.project([q["lon"] for q in g], [q["lat"] for q in g])]))
    for kind, lon, lat, _ in d["seen"]: out["seen"][kind].append((lon, lat))
    out["seen"] = {k: np.c_[network.project(*np.array(v).T)] for k, v in out["seen"].items()}
    return out


def polygon(p):
    P = Polygon(p) if len(p) > 3 else Polygon()
    return P if P.is_valid else P.buffer(0)


def street_widths(ways, ch, data, area):
    """Widen streets to what the walls beside them leave: rows of parked cars fit where the general rule draws an alley. Returns how many changed."""
    D = load(data, area)
    if not D: return 0
    box = np.vstack([c["xz"] for c in ch]); lo, hi = box.min(0) - 40, box.max(0) + 40; B = [polygon(p) for _, _, t, p in D["osm"] if "building" in t and t["building"] != "roof"]
    for e in json.loads((Path(data) / "more_buildings.json").read_text())["elements"]:
        p = np.c_[network.project([q["lon"] for q in e["geometry"]], [q["lat"] for q in e["geometry"]])]
        if (p[0] > lo).all() and (p[0] < hi).all(): B.append(polygon(p))
    T = shapely.STRtree(B); near = defaultdict(list)
    for c in ch:
        d = np.gradient(c["xz"], axis=0); d /= np.maximum(np.hypot(*d.T), 1e-9)[:, None]; r = np.c_[-d[:, 1], d[:, 0]]
        for sg in (1, -1):
            i = np.arange(1, len(c["seg"]) - 1, 2); ray = shapely.linestrings(np.stack([c["xz"][i], c["xz"][i] + r[i] * 14 * sg], 1)); a, b = T.query(ray, predicate="intersects"); gap = np.full(len(i), np.nan)
            np.fmin.at(gap, a, shapely.distance(shapely.points(c["xz"][i[a]]), np.array(B, object)[b]))
            for k, g in zip(i, gap): near[c["owner"][c["seg"][k]][0], sg].append(g)
    wide = {}
    for w in range(len(ways)):
        s = [np.array(near.get((w, sg), [np.nan])) for sg in (1, -1)]
        if all(np.isfinite(v).mean() > .25 for v in s): wide[w] = sum(np.nanpercentile(v, 25) for v in s)
    usual = float(np.median([v for w, v in wide.items() if ways[w]["road"]["kind"] in ("residential", "tertiary")])); n = 0
    for w, q in enumerate(ways):
        r = q["road"]
        if r["layer"] or r["link"] or r["rank"] < 2 or r["roundabout"] or r["kind"] == "living_street": continue
        W = wide.get(w, usual if r["rank"] >= 4 else None)
        if W is None: continue
        want = W - 2 * FOOTWAY - (r["fwd"] + r["back"]) * r["lane"]; sides = [min(PARKING + .1, max(v, 0)) for v in ((want / 2,) * 2 if want > 2 * PARKING - .3 or not r["oneway"] else (want - .4, .4))]
        if sides[0] + sides[1] > r["right"] + r["left"] + .2: r["right"], r["left"] = max(sides[0], r["right"]), max(sides[1], r["left"]); n += 1
    print(f"streets widened to the walls beside them: {n} of {len(ways)}, measured {len(wide)}, usual width between walls {usual:.1f} m")
    return n


def areas(data, area):
    """Squares, pedestrian streets, bike paths, garden paths, service roads and green areas as (kind of ground, polygon); later ones lie on top."""
    D = load(data, area)
    if not D: return []
    out = defaultdict(list); closed = lambda p: len(p) > 3 and np.allclose(p[0], p[-1])
    for _, kind, t, p in D["osm"]:
        if kind != "way" or len(p) < 2: continue
        h = t.get("highway")
        if closed(p) and (t.get("landuse") in ("village_green", "grass", "meadow", "recreation_ground", "flowerbed") or t.get("leisure") in ("garden", "park") or t.get("natural") in ("wood", "scrub", "grassland", "heath")): out["green"].append((GREEN, polygon(p)))
        if t.get("leisure") == "park" and t.get("name") == "Praça Afonso Pena" and closed(p): P = polygon(p); out["plaza"].append((PLAZA, P.difference(P.buffer(-5.5))))  # stone paving around the garden
        if h == "pedestrian" or t.get("place") == "square": out["plaza"].append((WALK, polygon(p) if closed(p) else LineString(p).buffer(5.2, cap_style="flat")))  # plain paving; the striped stone is only seen around Praça Afonso Pena
        elif h == "service": out["lot"].append((LOT, LineString(p).buffer(1.6 if t.get("service") == "driveway" else 2.4, cap_style="flat")))
        elif h == "cycleway": out["bike"].append((BIKE, LineString(p).buffer(1.35, cap_style="flat")))
        elif h in ("footway", "path", "steps") and t.get("footway") not in ("sidewalk", "crossing") and t.get("surface") not in ("sand", "dirt", "ground", "grass"): out["path"].append((WALK, polygon(p) if t.get("area") == "yes" else LineString(p).buffer(1.1, cap_style="flat")))
        elif t.get("leisure") == "playground" and closed(p): out["path"].append((7, polygon(p)))
    if B := bays(data, area): P = shapely.union_all([LineString(p).buffer(2.4, cap_style="flat") for p in B]).buffer(6).buffer(-5.5); out["lot"].append((LOT, P))  # the ground between the bays of a bus terminal is paved too
    return [(k, q) for s in ("green", "plaza", "lot", "path", "bike") for k, P in out[s] for q in shapely.get_parts(P) if q.area > 6]


def bays(data, area):
    """Bus bays of the terminals, each as its line from the lane to the platform."""
    D = load(data, area); return [p for _, k, t, p in D["osm"] if k == "way" and t.get("highway") == "service" and t.get("psv") == "yes" and t.get("access") == "no" and len(p) < 4 and np.hypot(*(p[-1] - p[0])) < 20] if D else []


def points(data, area, *kinds):
    """Positions of objects seen in photos, one per object: detections closer than 3 m are the same thing."""
    D = load(data, area); P = [D["seen"][k] for k in kinds if D and k in D["seen"]]
    if not P: return np.zeros((0, 2))
    P = np.vstack(P); left = np.ones(len(P), bool); out = []
    for i, near in enumerate(cKDTree(P).query_ball_point(P, 3.0)):
        if left[i]: out.append(P[near].mean(0)); left[near] = False
    return np.array(out)


def crossings(data, area, net):
    """Zebra crossings: middle, direction of the street, half width of the carriageway. Mapped ones first, then those seen in photos."""
    D = load(data, area)
    if not D: return []
    A, Dn, W = [], [], []
    for c in net["chains"]:
        d = np.gradient(c["xz"], axis=0); A.append(c["xz"]); Dn.append(d / np.maximum(np.hypot(*d.T), 1e-9)[:, None]); lay = np.array([net["ways"][w]["road"]["layer"] for w, _ in c["owner"]])[c["seg"]]
        W.append(np.where(np.r_[lay, lay[-1]] == 0, np.array([network.width(net["ways"][w]["road"]) / 2 for w, _ in c["owner"]])[np.r_[c["seg"], c["seg"][-1]]], 0))
    A, Dn, W = np.vstack(A), np.vstack(Dn), np.concatenate(W); tree = cKDTree(A); out = []
    mapped = [p[0] for _, kind, t, p in D["osm"] if kind == "node" and (t.get("highway") == "crossing" or t.get("crossing") in ("zebra", "marked", "traffic_signals")) and t.get("crossing:markings") != "no" and t.get("crossing") != "unmarked"]
    for q, far in [(p, 4) for p in mapped] + [(p, 7) for p in points(data, area, "marking--discrete--crosswalk-zebra")]:
        d, i = tree.query(q)
        if d > far or not W[i] or any(np.hypot(*(A[i] - o[0])) < 9 and abs(Dn[i] @ o[1]) > .7 for o in out): continue
        out.append((A[i], Dn[i], W[i]))
    return out


def shopping(data, net):
    """Points along the streets that have mapped shops, banks or restaurants close by."""
    D = load(data, net["region"]); S = np.array([p.mean(0) for _, _, t, p in D["osm"] if t.get("shop") or t.get("amenity") in ("bank", "restaurant", "fast_food", "pharmacy", "cafe", "bar", "pub")])
    P = np.vstack([c["xz"] for c in net["chains"]]); return P[cKDTree(S).query(P)[0] < 45]


def squares(data, box):
    """Gardens of the city squares, where the oldest and tallest trees stand; None outside the areas in full detail."""
    P = [polygon(p) for f in Path(data).glob("detail_*.json") for _, _, t, p in load(data, f.stem[7:])["osm"] if t.get("leisure") == "park" and t.get("name", "").startswith("Praça")] if box[2] - box[0] < 6000 else []
    return shapely.union_all(P) if P else None


def spread(P, gap):
    """Indices of points at least gap apart."""
    keep = []
    for i, p in enumerate(P):
        if all(np.hypot(*(p - P[j])) >= gap for j in keep): keep.append(i)
    return keep
