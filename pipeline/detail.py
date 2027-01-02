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
PLAZA, BIKE, GREEN, LOT, WALK, WATER, POOL, SAND = 8, 9, 2, 5, 1, 6, 10, 12  # kinds of ground, see mesh.ground_mesh


@lru_cache(None)
def load(data, area):
    f = Path(data) / f"detail_{area}.json"
    if not f.exists(): return None
    d = json.loads(f.read_text(encoding="utf8")); out = {"osm": [], "seen": defaultdict(list)}
    for e in d["osm"]:
        g = [q for q in (e.get("geometry") or ([e] if "lat" in e else [])) if q]
        if g: out["osm"].append((e["id"], e["type"], e.get("tags", {}), np.c_[network.project([q["lon"] for q in g], [q["lat"] for q in g])]))
    s, w, n, e = network.REGIONS[area]  # buildings of several outlines come without corners in the answer above
    out["osm"] += [(i, k, t, p) for (i, k, t, p), g in traced(data, "osm_rings.json", True) if w < g[0]["lon"] < e and s < g[0]["lat"] < n]
    for kind, lon, lat, _ in d["seen"]: out["seen"][kind].append((lon, lat))
    out["seen"] = {k: np.c_[network.project(*np.array(v).T)] for k, v in out["seen"].items()}
    return out


def traced(data, name="more_buildings.json", raw=False):
    """Buildings traced from satellite images where OpenStreetMap has none, in the form of load()["osm"]. The survey tools need both; the build gets them from mesh.footprints."""
    E = json.loads((Path(data) / name).read_text(encoding="utf8"))["elements"]; out = [(e["id"], "way", e["tags"], np.c_[network.project([q["lon"] for q in e["geometry"]], [q["lat"] for q in e["geometry"]])]) for e in E]
    return list(zip(out, (e["geometry"] for e in E))) if raw else out


def polygon(p):
    P = Polygon(p) if len(p) > 3 else Polygon()
    return P if P.is_valid else P.buffer(0)


@lru_cache(None)
def houses(data, area):
    """Outlines of every mapped building of an area, for measuring from streets to walls."""
    D = load(data, area); B = [polygon(p) for _, _, t, p in D["osm"] if "building" in t and t["building"] != "roof"]; pts = np.vstack([p for _, _, _, p in D["osm"]]); lo, hi = pts.min(0), pts.max(0)
    for e in json.loads((Path(data) / "more_buildings.json").read_text())["elements"]:
        p = np.c_[network.project([q["lon"] for q in e["geometry"]], [q["lat"] for q in e["geometry"]])]
        if (p[0] > lo).all() and (p[0] < hi).all(): B.append(polygon(p))
    B = np.array([q for q in B if q.area > 20], object); return B, shapely.STRtree(B)


def to_walls(P, way, B, T, reach=14.0):
    """Metres from points to the first wall in a direction, nan where there is none within reach."""
    ray = shapely.linestrings(np.stack([P, P + way * reach], 1)); a, b = T.query(ray, predicate="intersects"); gap = np.full(len(P), np.nan)
    np.fmin.at(gap, a, shapely.distance(shapely.points(P[a]), shapely.intersection(ray[a], B[b]))); return gap


def centre(ways, pos, data, area, rounds=6):
    """Move the nodes of the streets to give both sides the same room to the walls, and room for a footway beside every wall: mapped centre lines are often a few metres off, which left one footway of 5 m and one of 1 m.
    All nodes are solved together, so streets stay smooth and junctions joined. Returns the new positions."""
    if not load(data, area): return pos
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import lsqr
    B, T = houses(data, area); index = {}; at = lambda k: index.setdefault(k, len(index)); E = [(at(a), at(b), q["road"]) for q in ways for a, b in zip(q["nodes"], q["nodes"][1:]) if a != b]
    home = np.array([pos[k] for k in index], float); I, J = np.array([e[:2] for e in E]).T; L = np.maximum(np.hypot(*(home[J] - home[I]).T), .1); stiff = np.minimum(3, (30 / L) ** .5); X = np.zeros_like(home)
    city = [not (r["layer"] or r["link"] or r["roundabout"]) for _, _, r in E]; e = np.repeat(np.arange(len(E)), [max(1, int(l / 5)) if c else 0 for l, c in zip(L, city)]); first = np.r_[0, np.flatnonzero(np.diff(e)) + 1]; f = (np.arange(len(e)) - np.repeat(first, np.diff(np.r_[first, len(e)])) + .5) / np.bincount(e)[e]
    hold = np.full(len(home), .12)  # pull towards the mapped place; highways, ramps and bridges stay where they are
    for a, b, r in E:
        if r["layer"] or r["link"] or r["rank"] < 2: hold[[a, b]] = 30
    need = np.array([network.width(r) / 2 + FOOTWAY for _, _, r in E])[e]
    for _ in range(rounds):
        now = home + X; d = now[J] - now[I]; d /= np.maximum(np.hypot(*d.T), 1e-6)[:, None]; side = np.c_[-d[:, 1], d[:, 0]][e]; P = now[I[e]] * (1 - f)[:, None] + now[J[e]] * f[:, None]
        l, r = to_walls(P, side, B, T), to_walls(P, -side, B, T); k = np.flatnonzero(l + r < 24); rows = [(k, side[k], np.clip(l - r, -4, 4)[k] / 2, .5)]  # samples, direction, how far to go, weight
        i, j = T.query(shapely.points(P), "dwithin", distance=need); q = shapely.get_coordinates(shapely.shortest_line(shapely.points(P[i]), shapely.boundary(B[j]))).reshape(-1, 2, 2); v = q[:, 0] - q[:, 1]; g = np.hypot(*v.T); inside = np.where(shapely.contains_xy(B[j], *P[i].T), -1, 1); ok = g > .01
        rows.append((i[ok], (v / np.maximum(g, .01)[:, None] * inside[:, None])[ok], np.minimum(need[i] - g * inside, 4)[ok], 1.5))
        R, C, V, W, n = [], [], [], [], 0
        def add(cols, vals, want):
            nonlocal n
            m = len(want); R.extend([np.arange(n, n + m)] * len(cols)); C.extend(cols); V.extend(vals); W.append(want); n += m
        for c in (0, 1): add([2 * I + c, 2 * J + c], [stiff, -stiff], np.zeros(len(E)))
        for k, u, go, w in rows:
            a, b, t = I[e[k]], J[e[k]], f[k]; add([2 * a, 2 * a + 1, 2 * b, 2 * b + 1], [w * u[:, 0] * (1 - t), w * u[:, 1] * (1 - t), w * u[:, 0] * t, w * u[:, 1] * t], w * (go + (u * (X[a] * (1 - t)[:, None] + X[b] * t[:, None])).sum(1)))
        add([np.arange(X.size)], [np.repeat(hold, 2)], np.zeros(X.size))
        X = lsqr(coo_matrix((np.concatenate(V), (np.concatenate(R), np.concatenate(C))), (n, X.size)).tocsr(), np.concatenate(W))[0].reshape(-1, 2); far = np.hypot(*X.T); X *= np.minimum(1, 5 / np.maximum(far, 1e-9))[:, None]
    print(f"streets centred between the walls: {len(index)} nodes, moved {np.median(far):.1f} m in the middle, {np.percentile(far, 95):.1f} m at most for 95 %"); return {**pos, **{k: tuple(home[i] + X[i]) for k, i in index.items()}}


def street_widths(ways, ch, data, area):
    """Fit streets to what the walls beside them leave: wider where rows of parked cars fit, narrower where no footway would be left. Returns how many changed."""
    if not load(data, area): return 0
    B, T = houses(data, area); near = defaultdict(list)
    for c in ch:
        d = np.gradient(c["xz"], axis=0); d /= np.maximum(np.hypot(*d.T), 1e-9)[:, None]; r = np.c_[-d[:, 1], d[:, 0]]; i = np.arange(1, len(c["seg"]) - 1, 2)
        for sg in (1, -1):
            for k, g in zip(i, to_walls(c["xz"][i], r[i] * sg, B, T)): near[c["owner"][c["seg"][k]][0], sg].append(g)
    wide, tight = {}, {}
    for w in range(len(ways)):
        v = np.array(near.get((w, 1), []) + near.get((w, -1), [])); v = v[np.isfinite(v)]
        if len(v) > 5: tight[w] = float(np.percentile(v, 8))
        s = [np.array(near.get((w, sg), [np.nan])) for sg in (1, -1)]
        if all(np.isfinite(v).mean() > .25 for v in s): wide[w] = sum(np.nanpercentile(v, 25) for v in s)
    usual = float(np.median([v for w, v in wide.items() if ways[w]["road"]["kind"] in ("residential", "tertiary")])); n = m = 0
    for w, q in enumerate(ways):
        r = q["road"]
        if r["layer"] or r["link"] or r["rank"] < 2 or r["roundabout"] or r["kind"] == "living_street": continue
        W = wide.get(w, usual if r["rank"] >= 4 else None)
        if w in tight: W = min(W or 99, 2 * tight[w] + .6)  # a wall close to one side also counts
        if W is None or W > 60: continue
        lanes = r["fwd"] + r["back"]; want = W - 2 * FOOTWAY - lanes * r["lane"]; sides = [min(PARKING + .1, max(v, 0)) for v in ((want / 2,) * 2 if want > 2 * PARKING - .3 or not r["oneway"] else (want - .4, .4))]
        if sides[0] + sides[1] > r["right"] + r["left"] + .2: r["right"], r["left"] = max(sides[0], r["right"]), max(sides[1], r["left"]); n += 1
        elif (w in wide or w in tight) and want < r["right"] + r["left"] - .1:  # the footways come first: give up parking, then width of the lanes
            k = max(want, .4) / (r["right"] + r["left"]); r["right"], r["left"] = r["right"] * k, r["left"] * k; r["lane"] = max(2.75, r["lane"] + min((wide.get(w, 99) - 2 * FOOTWAY - lanes * r["lane"]) - .4, 0) / lanes); m += 1
    print(f"streets fitted to the walls beside them: {n} wider and {m} narrower of {len(ways)}, measured {len(wide)}, usual width between walls {usual:.1f} m")
    return n + m


PATH = 1.3  # metres from the middle of a garden path to its edge
RED = {370811334, 370811335, 370811336, 370811342}  # paths of red tiles, by photo: the garden of Parque Vicentina Aranha
EARTH = ("sand", "dirt", "ground", "earth", "fine_gravel", "compacted")


def waters(data, D):
    """Ponds and lakes as (kind, polygon): single outlines, and those of several outlines with their islands from ponds.json."""
    out = [(WATER, polygon(p)) for _, k, t, p in D if k == "way" and t.get("natural") == "water" and len(p) > 3]; f = Path(data) / "ponds.json"
    for e in json.loads(f.read_text(encoding="utf8"))["elements"] if f.exists() else []:
        ring = lambda role: [polygon(np.c_[network.project([q["lon"] for q in m["geometry"]], [q["lat"] for q in m["geometry"]])]) for m in e["members"] if m["role"] == role]
        out.append((WATER, shapely.union_all(ring("outer")).difference(shapely.union_all(ring("inner")))))
    return out


def areas(data, area):
    """Squares, pedestrian streets, bike paths, garden paths, service roads and green areas as (kind of ground, polygon); later ones lie on top."""
    D = load(data, area)
    if not D: return []
    out = defaultdict(list); closed = lambda p: len(p) > 3 and np.allclose(p[0], p[-1])
    out["water"] = waters(data, D["osm"])
    for i, kind, t, p in D["osm"]:
        if kind == "node" and t.get("leisure") == "playground": out["sand"].append((SAND, shapely.Point(p[0]).buffer(8)))
        if kind != "way" or len(p) < 2: continue
        h = t.get("highway")
        if closed(p) and (t.get("landuse") in ("village_green", "grass", "meadow", "recreation_ground", "flowerbed") or t.get("leisure") in ("garden", "park") or t.get("natural") in ("wood", "scrub", "grassland", "heath")): out["green"].append((GREEN, polygon(p)))
        if t.get("leisure") == "park" and t.get("name") == "Praça Afonso Pena" and closed(p): P = polygon(p); out["plaza"].append((PLAZA, P.difference(P.buffer(-5.5))))  # stone paving around the garden
        if closed(p) and t.get("leisure") == "swimming_pool": out["water"].append((POOL, polygon(p)))
        if h == "pedestrian" or t.get("place") == "square": out["plaza"].append((WALK, polygon(p) if closed(p) else LineString(p).buffer(5.2, cap_style="flat")))  # plain paving; the striped stone is only seen around Praça Afonso Pena
        elif h == "service": out["lot"].append((LOT, LineString(p).buffer(1.6 if t.get("service") == "driveway" else 2.4, cap_style="flat")))
        elif h == "cycleway": out["bike"].append((BIKE, LineString(p).buffer(1.35, cap_style="flat")))
        elif h in ("footway", "path", "steps") and t.get("footway") not in ("sidewalk", "crossing") and t.get("surface") != "grass" and t.get("bridge") != "yes": g = polygon(p) if t.get("area") == "yes" else LineString(p).buffer(PATH if t.get("surface") in EARTH else PATH - .2, cap_style="round"); out["sand" if t.get("surface") in EARTH else "bike" if i in RED else "path"].append((SAND if t.get("surface") in EARTH else BIKE if i in RED else WALK, g))
        elif t.get("leisure") == "playground" and closed(p): out["sand" if t.get("surface") == "sand" else "path"].append((SAND if t.get("surface") == "sand" else 7, polygon(p)))
    if B := bays(data, area): P = shapely.union_all([LineString(p).buffer(2.4, cap_style="flat") for p in B]).buffer(6).buffer(-5.5); out["lot"].append((LOT, P))  # the ground between the bays of a bus terminal is paved too
    out["sand"] = [(SAND, shapely.union_all([P for _, P in out["sand"]]).difference(shapely.union_all([P for s in ("water", "plaza", "lot", "path", "bike") for _, P in out[s]])))] if out["sand"] else []
    return [(k, q) for s in ("green", "water", "plaza", "lot", "path", "bike", "sand") for k, P in out[s] for q in shapely.get_parts(P) if q.area > 6]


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
