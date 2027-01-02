"""Where the trees of the map stand, how tall they are and of which kind.

First come the trees seen in photos and those mapped in OpenStreetMap, then the crowns found in the 1 m canopy height map of Meta and the World
Resources Institute. Where that map shows closed canopy, single trees cannot be told apart and are spaced by their height. Kinds are a guess from height. A trunk that would stand on a road, crossing, building or beside a pole moves to the nearest free spot under its crown.

Usage: python pipeline/planting.py D:/ac-sjc/data D:/ac-sjc/build/centro      writes trees.txt, the list the game reads
"""
import json, pickle, sys, time
from pathlib import Path

import numpy as np
import rasterio, rasterio.features, shapely
from rasterio.transform import from_origin
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates, maximum_filter, uniform_filter
from scipy.spatial import cKDTree

import detail, kn5, mesh, network, parks, survey, treefile
from surface import Ground, settle

SHIFT = 1.7, -2.3  # metres the height map has to move east and south to fit the mapped buildings
LOW = 3.0  # metres; lower growth is hedge or grass
REAL = [0, 3, 4, 7, 12, 18, 60], [0, 3, 6, 11, 14.5, 18, 60]  # the height map squashes trees: beside power poles of 9 to 10 m half of 28 crowns in street photos reach 12 m, the map says 9. Left: map, right: metres
# kind: height and crown width of its model in metres
KINDS = {"sibipiruna": (11.0, 15.7), "street": (8.0, 9.0), "oiti": (8.0, 8.5), "ficus": (7.0, 9.0), "imperial": (16.0, 7.4), "jeriva": (9.0, 6.0), "ipe": (10.0, 12.7)}
KINDS |= {f"{k}_alta": KINDS[k] for k in ("sibipiruna", "street")}
PASS = 4.2  # metres kept free of leaves above a road


def canopy(data, box):
    """Height of the vegetation on a 1 m grid; row 0 is the north edge of the box."""
    X, Z = np.meshgrid(np.arange(box[0] + .5, box[2]), np.arange(box[1] + .5, box[3])); X, Z = X - SHIFT[0], Z - SHIFT[1]; lon, lat = network._TM.transform(X, -Z, direction="INVERSE")
    with rasterio.open(data / "canopy_height.tif") as d:
        x, y = rasterio.warp.transform("EPSG:4326", d.crs, lon.ravel(), lat.ravel()); c, r = ~d.transform * (np.array(x), np.array(y)); return np.interp(map_coordinates(d.read(1).astype(float), [r - .5, c - .5], order=1, cval=0), *REAL).reshape(X.shape)


def tops(H, rng):
    """Crowns: first every distinct top, then more trees wherever closed canopy is still bare. Spacing grows with the height. Returns row, column, height."""
    S = gaussian_filter(H, .8); r, c = np.nonzero((S == maximum_filter(S, 3)) & (S > LOW)); a, b = np.nonzero(H > LOW); few = rng.random(len(a)) < .3; a, b = a[few], b[few]; top = np.arange(len(r) + len(a)) < len(r)
    r, c = np.r_[r, a], np.r_[c, b]; h = H[r, c].clip(LOW); o = np.lexsort((-S[r, c] * rng.uniform(.8, 1, len(r)), ~top)); r, c, h, top = r[o], c[o], h[o], top[o]; P = np.c_[r, c].astype(float); gap = np.where(top, 1.4 + .3 * h, 1.7 + .36 * h); near = cKDTree(P); alive = np.ones(len(P), bool)
    for i in range(len(P)):
        if alive[i]: j = np.array(near.query_ball_point(P[i], gap[i])); alive[j[j > i]] = False
    return r[alive], c[alive], h[alive]


def mapped(data, box, area):
    """Trees seen in photos (survey/AREA/trees.json) and those of OpenStreetMap: place, height or 0, whether it is a palm, and 1 or 2 for pink or purple flowers."""
    out = {}
    for f in ("osm_context.json", f"detail_{area}.json"):
        if not (data / f).exists(): continue
        d = json.loads((data / f).read_text(encoding="utf8"))
        for e in d.get("elements") or d["osm"] if isinstance(d, dict) else d:
            t = e.get("tags", {})
            if t.get("natural") == "tree" and "lat" in e:
                try: h = float(t.get("height", "0").split()[0])
                except ValueError: h = 0
                out[e["id"]] = (e["lon"], e["lat"], h if 2 <= h <= 32 else 0, t.get("leaf_type") == "palm" or "palm" in " ".join(t.values()).lower() or t.get("genus", t.get("species", "")).startswith(("Roystonea", "Syagrus")))
    a = np.array(list(out.values()), float).reshape(-1, 4); x, z = network.project(a[:, 0], a[:, 1]); a = np.c_[x, z, a[:, 2:], 0 * x]
    seen = [(t["x"], t["z"], t["height"], t["palm"], ("", "pink", "purple").index(t.get("bloom", ""))) for f in sorted(survey.HERE.glob("*/trees.json")) for t in json.loads(f.read_text(encoding="utf8"))]; a = np.vstack([np.array(seen, float).reshape(-1, 5), a]); return a[(a[:, 0] > box[0] + 5) & (a[:, 0] < box[2] - 5) & (a[:, 1] > box[1] + 5) & (a[:, 1] < box[3] - 5)]


def obstacles(data, net, scene, road, feet):
    """Places where no trunk may stand, as (what, shapes)."""
    D = detail.load(str(data), net["region"]); stops = [p.mean(0) for _, k, t, p in D["osm"] if k == "node" and t.get("highway") == "bus_stop"] if D else []; side = lambda d: np.array([-d[1], d[0]])
    ends = [shapely.LineString([c - side(d) * (w + 2.5), c + side(d) * (w + 2.5)]).buffer(1.8) for c, d, w in detail.crossings(str(data), net["region"], net)]
    return {"park": parks.blocks(str(data), D["osm"], road, feet) if D else [], "path or pond": [q for k, q in detail.areas(str(data), net["region"]) if k in (detail.WATER, detail.SAND) or k == detail.WALK and q.buffer(-1.6).is_empty], "road": list(shapely.get_parts(road.buffer(.7))), "building": [f.buffer(.5) for f in feet], "bike lane or car park": [q.buffer(.3) for k, q in detail.areas(str(data), net["region"]) if k in (detail.BIKE, detail.LOT)], "crossing": ends,
            "stop": list(shapely.buffer(shapely.points(np.array(stops).reshape(-1, 2)), 2.6)), "pole": list(shapely.buffer(shapely.points(np.array([l[0] for l in scene["lamps"]])), .8))}


def furniture(out, G):
    """Points of everything that stands beside the streets, between knee and head height."""
    pts = []

    def walk(n):
        if n["type"] == 2: v = np.frombuffer(n["vertices"], "<f4").reshape(-1, 11)[:, :3]; g = v[:, 1] - G(v[:, 0], v[:, 2]); pts.append(v[(g > .3) & (g < 3)][:, [0, 2]])
        for c in n["children"]: walk(c)

    for f in ("furniture", "buses"):
        if (out / f"models/{f}.kn5").exists(): walk(kn5.loads((out / f"models/{f}.kn5").read_bytes())["root"])
    return np.unique(np.vstack(pts).round(1), axis=0)


def over_road(kind, size, gap, work):
    """Version of every tree that keeps the space above the road free: as it is, pruned high, then ever narrower. Returns kinds, width factors, and how far from the road the ones that never fit have to stand."""
    shape = {}
    for k in KINDS: H, W, lods, _ = treefile.load(work / f"trees/{k}.zip"); v = np.vstack([p["p"] for n, p, _ in lods[0] if "leaves" in n]); o = np.argsort(v[:, 1]); shape[k] = v[o, 1] * H, np.maximum.accumulate(np.hypot(v[o, 0], v[o, 2]) * W / 2)

    def reach(k, s): i = np.searchsorted(shape[k][0], PASS / s); return shape[k][1][i - 1] * s if i else 0.0  # how far leaves lower than PASS stick out

    kind, wide, need = kind.astype("U20"), np.ones(len(kind)), np.zeros(len(kind))
    for i in np.flatnonzero(gap < 15):
        k = kind[i]; high = k if k in ("imperial", "jeriva", "ipe") else ("street" if k in ("street", "oiti") else "sibipiruna") + "_alta"; size_ = lambda q: size[i] * KINDS[k][0] / KINDS[q][0]
        for q, w in ((k, 1), (high, 1), (high, .8), (high, .65), (high, .5)):
            if reach(q, size_(q)) * w <= gap[i]: size[i] = size_(q); kind[i] = q; wide[i] = w; break
        else: size[i] = size_(high); kind[i] = high; wide[i] = .65; need[i] = reach(high, size[i]) * .65 + .1
    return kind, wide, need


def choose(h, spike, palm, square, rng):
    """Kind of each tree. Palms are mapped as such or show as a thin spike in the height map; sibipiruna, the common tree of the old squares, makes the tall wide crowns."""
    u = rng.random(len(h)); k = np.where(h < 6, np.where(u < .82, "street", "oiti"), np.where(h < 9.5, np.select([u < .5, u < .85, u < .94], ["street", "sibipiruna", "oiti"], "ficus"), np.where(u < np.where(square, .9, .82), "sibipiruna", np.where(square, "sibipiruna", "ficus"))))
    return np.where(palm | spike, np.where(h > 10.5, "imperial", "jeriva"), k)


if __name__ == "__main__":
    t0 = time.time(); data, out = map(Path, sys.argv[1:3]); rng = np.random.default_rng(5); net = pickle.load(open(out / "heights.pkl", "rb")); settle(net); G = Ground(net); scene = pickle.load(open(out / "scene.pkl", "rb")); road, walk, _ = pickle.load(open(out / "shapes.pkl", "rb"))[1]
    b = road.bounds; box = [float(np.floor(b[0] - 150)), float(np.floor(b[1] - 150)), float(np.ceil(b[2] + 150)), float(np.ceil(b[3] + 150))]; H = canopy(data, box); cell = lambda x, z: (np.clip((z - box[1]).astype(int), 0, H.shape[0] - 1), np.clip((x - box[0]).astype(int), 0, H.shape[1] - 1))
    feet = [shapely.make_valid(shapely.Polygon(q)) for _, t, q in mesh.footprints(data, net, np.vstack([c["xz"] for c in net["chains"]])) if "building" in t]; bad = obstacles(data, net, scene, road, feet)
    things = furniture(out, G); bad["street furniture"] = list(shapely.buffer(shapely.points(things), .45)); M = mapped(data, box, net["region"]); r, c, h = tops(H, rng); T = np.c_[c + box[0] + .5, r + box[1] + .5]
    seen = maximum_filter(H, 5)[cell(M[:, 0], M[:, 1])]; mh = np.where(M[:, 2] > 0, M[:, 2], np.where(seen > LOW, seen, rng.uniform(4, 6, len(M))))
    free = cKDTree(M[:, :2]).query(T)[0] > 1.2 + .22 * h if len(M) else np.ones(len(T), bool)  # a mapped tree owns the crown above it
    for m, hm in zip(M[M[:, 4] > 0], mh[M[:, 4] > 0]): free &= np.hypot(*(T - m[:2]).T) > .45 * hm  # a tree in flower stands free, or nobody sees it
    P = np.vstack([M[:, :2], T[free]]); h = np.r_[mh, h[free]]; palm = np.r_[M[:, 3] > 0, np.zeros(free.sum(), bool)]; bloom = np.r_[M[:, 4], np.zeros(free.sum())]; first = np.arange(len(P)) < len(M)
    sq = detail.squares(str(data), box); inside = shapely.contains_xy(sq, *P.T) if sq is not None else np.zeros(len(P), bool); h = np.where(inside & ~first, np.minimum(h * 1.45, 21), h)  # the height map flattens the old trees of the squares: photos from beside them show tops of 18 to 20 m
    ring = (uniform_filter(H, 9) * 81 - uniform_filter(H, 5) * 25) / 56; spike = ~first & ((h > 12.5) & (ring[cell(*P.T)] < .22 * h) | inside & (h > 12.5) & (rng.random(len(h)) < .12))  # photos show palms among the trees of every square
    # nearest free spot for every trunk, on a half metre grid
    S = 2; n = (H.shape[0] * S, H.shape[1] * S); B = rasterio.features.rasterize([g for v in bad.values() for g in v if not g.is_empty], n, transform=from_origin(box[0], box[1], 1 / S, -1 / S), all_touched=True).astype(bool)
    far, near = distance_transform_edt(B, return_indices=True); i = ((P[:, 1] - box[1]) * S).astype(int).clip(0, n[0] - 1), ((P[:, 0] - box[0]) * S).astype(int).clip(0, n[1] - 1); d = far[i] / S; moved = d > 0
    Q = np.where(moved[:, None], np.c_[box[0] + (near[1][i] + .5) / S, box[1] + (near[0][i] + .5) / S], P); ok = d <= np.where(first, 6, 1 + .4 * h); o = np.lexsort((-h, ~first)); keep = np.zeros(len(P), bool)
    # old trees of the squares stand far apart under wide crowns
    pairs = cKDTree(Q).query_ball_point(Q, np.where(inside, np.maximum(2.2, .36 * h), 2.2)); [keep.__setitem__(k, ok[k] and not any(keep[j] for j in pairs[k])) for k in o]
    P, h, palm, spike, bloom, dropped = Q[keep], h[keep], palm[keep], spike[keep], bloom[keep], int((~keep).sum())
    square = inside[keep]; kind = np.where(bloom > 0, "ipe", choose(h, spike, palm, square, rng)); y = G(*P.T) - .08; tone = rng.uniform(.88, 1.08, (len(P), 1)) * rng.uniform(.96, 1.04, (len(P), 3)); tone[bloom == 2] *= .68, .8, 1.15; size = np.array([h[k] / KINDS[v][0] for k, v in enumerate(kind)])
    lane = road.buffer(-.3); gap = shapely.distance(shapely.points(P), lane); kind, slim, need = over_road(kind, size, gap, out.parents[1]); fits = need == 0; back = np.flatnonzero(need)
    # the rest steps back from the kerb, to the nearest free spot far enough away
    off = np.stack(np.meshgrid(np.arange(-5, 5.1, .5), np.arange(-5, 5.1, .5)), -1).reshape(-1, 2); off = off[np.argsort(np.hypot(*off.T))]; others = cKDTree(P)
    for i in back:
        q = P[i] + off; q = q[~B[((q[:, 1] - box[1]) * S).astype(int).clip(0, n[0] - 1), ((q[:, 0] - box[0]) * S).astype(int).clip(0, n[1] - 1)]]; q = q[shapely.distance(shapely.points(q), lane) > need[i]] if len(q) else q; q = q[[len(set(v) - {i}) == 0 for v in others.query_ball_point(q, 1.6)]] if len(q) else q
        if len(q): P[i] = q[0]; fits[i] = True
    print(f"at the road: {np.char.endswith(kind, '_alta').sum()} pruned high, {(slim < 1).sum()} narrowed, {fits[back].sum()} stepped back, {(~fits).sum()} left out"); y = G(*P.T) - .08; P, y, h, kind, size, slim, tone = (v[fits] for v in (P, y, h, kind, size, slim, tone))
    _, _, low = over_road(kind, size.copy(), shapely.distance(shapely.points(P), lane) / slim, out.parents[1])
    (out / "trees.txt").write_text("configure: angle variance = 0, 0\n" + "".join(f"tree: {k}.zip; {x:.2f}, {g:.2f}, {z:.2f}; angle={a:.0f}; size={s:.3f}; width={w:.2f}; color={t[0]:.2f},{t[1]:.2f},{t[2]:.2f}\n" for k, (x, z), g, a, s, w, t in zip(kind, P, y, rng.uniform(0, 360, len(P)), size, slim, tone)))
    # checks: no trunk in the way, and as much green as the height map shows, cell by cell
    pts = shapely.points(P); hit = {k: len(set(shapely.STRtree(v).query(pts, predicate="within")[0])) for k, v in bad.items() if v}
    wide = np.array([KINDS[k][1] for k in kind]) * size * slim * .42; cover = rasterio.features.rasterize([p.buffer(w) for p, w in zip(pts, wide)], H.shape, transform=from_origin(box[0], box[1], 1, -1)).astype(float); m = [x // 50 * 50 for x in H.shape]; share = lambda a: a[:m[0], :m[1]].reshape(m[0] // 50, 50, -1, 50).mean((1, 3)); real, mine = share((H > LOW).astype(float)), share(cover)
    print(f"trees: {len(P)} ({int(first[keep][fits].sum())} mapped), {int(moved[keep].sum())} trunks moved, {dropped} dropped; {dict(zip(*(v.tolist() for v in np.unique(kind, return_counts=True))))}"); print(f"cover: real {real.mean():.3f}, planted {mine.mean():.3f}, cells off by more than .2: {(abs(real - mine) > .2).mean():.3f}, match {np.corrcoef(real.ravel(), mine.ravel())[0, 1]:.2f}; trunks in the way: {hit}; {time.time() - t0:.0f} s")
    if (abs(real - mine) > .2).mean() > .03: raise SystemExit("the planted trees do not cover what the height map shows")
    if low.any(): raise SystemExit(f"{int((low > 0).sum())} trees hang into the road")
    if sum(hit.values()): raise SystemExit("trunks stand in the way")
