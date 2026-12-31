"""Build the track's models from the solved road network.

Usage: python pipeline/mesh.py D:/ac-sjc/data D:/ac-sjc/build/slice [land|city [X0,Z0,X1,Z1]]     (the two halves can run at the same time; the box builds only that area, for a quick look)
"""
import hashlib, inspect, json, pickle, sys, time
from collections import Counter, defaultdict
from pathlib import Path

import mapbox_earcut
import numpy as np
import shapely
from scipy.spatial import Delaunay, cKDTree
from shapely import LineString, Polygon

import buildings, detail, facades, fronts, survey, heights, kn5, landmarks, network, props, roadside, skin, street
import textures as tex
from lanes import length, right, tangent
from network import width
from surface import Ground, layers, settle

TILE = 250.0
KERB = 0.14
DRAW = {"1GUIA": 350, "1CALCADA": 900, "marks": 3000, "mark_signs": 700}  # metres at which a surface or material disappears when its part does not say
FAR = 1500
FLAT = {"asphalt", "walk", "grass", "yard", "lot", "water", "court", "plaza", "bike", "kerb", "zebra", "red"}  # lying on the ground: these throw no shadow
IDENTITY = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
# material: texture, ambient, diffuse, specular, alpha tested, drawn on top of the road
MATERIALS = {"asphalt": ("asphalt", .32, .32, .06, 0, 0), "walk": ("walk", .3, .3, .03, 0, 0), "grass": ("grass", .3, .3, 0, 0, 0), "yard": ("yard", .3, .3, .02, 0, 0), "concrete": ("concrete", .3, .3, .04, 0, 0),
             "lot": ("lot", .31, .31, .04, 0, 0), "water": ("water", .22, .2, .7, 0, 0), "court": ("court", .3, .3, .02, 0, 0), "plaza": ("walk", .3, .3, .02, 0, 0), "bike": ("red", .32, .32, .02, 0, 0), "kerb": ("concrete", .3, .3, .03, 0, 0), "zebra": ("white", .3, .28, .05, 0, 0), "ac": ("white", .3, .3, .05, 0, 0), "roadsigns": ("roadsigns", .34, .32, .1, 1, 0), "signbacks": ("metal", .3, .3, .1, 0, 0), "decals": ("decals", .3, .3, .02, 2, 1), "brickwork": ("red", .3, .3, .02, 0, 0), "steel": ("metal", .42, .42, .25, 0, 0), "clay": ("clay", .3, .3, .02, 0, 0), "slab": ("slab", .3, .3, .02, 0, 0), "white": ("white", .34, .34, .12, 0, 1), "yellow": ("yellow", .34, .34, .12, 0, 1), "metal": ("metal", .3, .3, .25, 0, 0),
             "shed": ("shed", .32, .32, .05, 0, 0), "pole": ("pole", .3, .3, .02, 0, 0), "sign_pole": ("metal", .24, .24, .1, 0, 0), "black": ("black", .3, .3, .1, 0, 0), "paint": ("paint", .32, .32, .08, 0, 0), "red": ("red", .32, .32, .03, 0, 1),
             **{k: (k, .34, .32, .06, 0, 0) for k in ("walls", "towers", "shops", "names", "green")}, "fences": ("fences", .34, .32, .02, 1, 0), "cars": ("cars", .34, .34, .25, 1, 0), "wear": ("wear", .3, .3, .02, 2, 1), "arrows": ("arrows", .34, .34, .1, 2, 1), "wires": ("wires", .3, .3, 0, 2, 0),
             **{f"sig_{c}_{p}": (f"sig_{c}", .12, .1, .1, 0, 0) for c in "ryg" for p in "ab"}, **{k: (k, .36, .3, 0, 1, 0) for k in ("tree_a", "tree_b", "palm", "ipe")}, "trees": ("tree_a", .36, .3, 0, 1, 0), "spray": ("tree_a", .36, .3, 0, 1, 0), "bloom": ("ipe", .36, .3, 0, 1, 0), "frond": ("palm", .36, .3, 0, 1, 0), "bark": ("pole", .3, .3, .02, 0, 0)}


class Model:
    """Collects triangles per material and surface, and splits them into tiles small enough for the format."""

    def __init__(self, name):
        self.name, self.parts, self.nodes = name, defaultdict(list), []

    def add(self, key, v, n, uv, tri):
        if len(tri):
            self.parts[key].append((np.asarray(v, float), np.asarray(n, float), np.asarray(uv, float), np.asarray(tri, int)))

    def quads(self, key, a, b, c, d, uv, n=None):
        """a-b-c-d counter-clockwise seen from the front; each is (k, 3)."""
        k = len(a)
        if not k:
            return
        if n is None:
            n = np.cross(b - a, d - a); n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
        i = np.arange(k)
        t = np.vstack([np.c_[i, i + k, i + 2 * k], np.c_[i, i + 2 * k, i + 3 * k]])
        self.add(key, np.vstack([a, b, c, d]), np.tile(n, (4, 1)), np.vstack(uv), t)

    def dummy(self, name, x, y, z, dx, dz):
        self.nodes.append({"type": 1, "name": name, "active": 1, "matrix": (-(-dz), 0, -dx, 0, 0, 1, 0, 0, dx, 0, dz, 0, x, y, z, 1), "children": []} if False else
                          {"type": 1, "name": name, "active": 1, "matrix": (dz, 0, -dx, 0, 0, 1, 0, 0, dx, 0, dz, 0, x, y, z, 1), "children": []})

    def build(self):
        mats = sorted({k[0] for k in self.parts})
        order = {m: i for i, m in enumerate(mats)}
        root = {"type": 1, "name": self.name, "active": 1, "matrix": IDENTITY, "children": list(self.nodes)}
        serial = 0
        packed = defaultdict(list)  # every piece costs the processor a drawing call, several with shadows and mirrors: few view distances mean few pieces
        for (mat, prefix, shown, lod), parts in self.parts.items():
            lo_, hi_ = lod if isinstance(lod, tuple) else (0, lod or DRAW.get(mat, DRAW.get(prefix, FAR)))
            if not lo_: hi_ = 250 if hi_ <= 300 else 800 if hi_ <= 1000 else 1500 if hi_ <= 1600 else hi_
            if hi_ == 800 and mat.startswith(("surveyed", "slab", "walls", "shops", "towers")): hi_ = 1500  # whole buildings share one distance
            if mat in FLAT and prefix == "VIS" and hi_ >= 800: hi_ = 30000  # land is seen from any distance
            packed[mat, prefix, shown, (lo_, hi_)] += parts
        for (mat, prefix, shown, (lo_, hi_)), parts in sorted(packed.items(), key=lambda kv: str(kv[0])):
            base = np.cumsum([0] + [len(p[0]) for p in parts])
            V, N, U = (np.vstack([p[k] for p in parts]) for k in range(3))
            T = np.vstack([p[3] + b for p, b in zip(parts, base)])
            g = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
            flip = (g * N[T].mean(1)).sum(1) < 0
            T[flip] = T[flip][:, ::-1]
            T = T[np.linalg.norm(g, axis=1) > 1e-5]
            mid = V[T].mean(1)
            size = 1e6 if hi_ >= 30000 else TILE * 4 if mat in FLAT and prefix == "VIS" else TILE * 2 if hi_ >= 1500 and not lo_ else TILE  # the game measures to the middle of a piece, so every distance grows by the reach of one
            if 0 < lo_ < 1000: lo_ += size * .7
            if hi_: hi_ += size * .7
            cell = np.floor(mid[:, [0, 2]] / size).astype(int)
            _, inv = np.unique(cell, axis=0, return_inverse=True)
            for t in np.split(np.argsort(inv.ravel(), kind="stable"), np.cumsum(np.bincount(inv.ravel()))[:-1]):
                for s in range(0, len(t), 21000):
                    tri = T[t[s:s + 21000]]
                    use, idx = np.unique(tri, return_inverse=True)
                    v = V[use]
                    c = (v.min(0) + v.max(0)) / 2
                    nn = N[use]
                    tan = np.cross(nn, [0, 0, 1.0]); bad = np.linalg.norm(tan, axis=1) < 1e-3; tan[bad] = [1, 0, 0]
                    tan /= np.linalg.norm(tan, axis=1)[:, None]
                    out = np.hstack([v, nn, U[use], tan]).astype("<f4")
                    top = MATERIALS[mat][5] or mat.startswith("tree")
                    root["children"].append({"type": 2, "name": f"{prefix}_{mat}_{serial}", "active": 1, "flags": (0 if MATERIALS[mat][5] or MATERIALS[mat][4] == 2 or mat in FLAT or mat.startswith(("names", "places", "sig_", "mark_signs")) else 1, int(shown), int(MATERIALS[mat][4] == 2)), "vertices": out.tobytes(), "indices": idx.ravel().astype("<u2").tobytes(),
                                             "material": order[mat], "layer": 0, "lod_in": float(lo_), "lod_out": float(hi_), "sphere": (*map(float, c), float(np.linalg.norm(v - c, axis=1).max())), "renderable": int(shown), "children": []})
                    serial += 1
        images = {MATERIALS[m][0] + ".png" for m in mats}
        everything = TEXTURES
        materials = []
        for m in mats:
            t, amb, dif, spec, cut, paint = MATERIALS[m]
            props = [("ksAmbient", amb * .62), ("ksDiffuse", dif * .6), ("ksSpecular", spec), ("ksSpecularEXP", 14.0), ("ksAlphaRef", 0.5 if cut == 1 else 0.0), ("ksEmissive", 0.0)]
            materials.append({"name": m, "shader": "ksPerPixelAT" if cut == 1 else "ksPerPixel", "blend": int(cut == 2), "alpha_test": int(cut == 1), "depth": 0, "props": [(k, (v,) + (0.0,) * 9) for k, v in props], "samples": [("txDiffuse", 0, t + ".png")]})
        return kn5.dumps(skin.skin({"version": 5, "extra": None, "textures": [(1, i, everything[i]) for i in sorted(images)], "materials": materials, "root": root}))


def polygons(net, turns, lanes):
    """Road area on the ground, footways beside city roads, and bridge outlines."""
    city, fast, deck = [], [], []
    around = []
    for c in net["chains"]:
        lay = layers(net, c)
        roads = [net["ways"][w]["road"] for w, _ in c["owner"]]
        key = [(lay[i], round(width(roads[s]), 2), roads[s]["rank"] < 2) for i, s in enumerate(c["seg"])]
        a = 0
        for i in range(1, len(key) + 1):
            if i == len(key) or key[i] != key[a]:
                g = LineString(c["xz"][a:i + 1]).buffer(key[a][1] / 2, cap_style="flat", join_style="round")
                (deck if key[a][0] else fast if key[a][2] else city).append(g)
                if not key[a][0]:  # round the joint where the width changes or roads meet
                    for e in (a, i):
                        (fast if key[a][2] else city).append(shapely.Point(c["xz"][e]).buffer(key[a][1] / 2 - 0.05))
                a = i
    count = Counter(k for c in net["chains"] for i, k in enumerate(c["nodes"]) for _ in range(1 if i in (0, len(c["nodes"]) - 1) else 2))
    for k, n in count.items():
        if n > 2:
            around.append(shapely.Point(net["pos"][k]).buffer(16))
    loops = [LineString(t[:, :2]).buffer(3.6) for t in turns]
    loops += [LineString(l["p"][:, :2]).buffer(l["road"]["lane"] / 2 + 0.4, cap_style="flat") for l in lanes if l.get("flared") and not l["road"]["layer"]]
    road = shapely.union_all(city + fast + loops)
    rounded = road.buffer(5).buffer(-5).intersection(shapely.union_all(around))  # corners get a kerb radius
    road = shapely.union_all([road, rounded]).buffer(0.02).simplify(0.05)
    road = shapely.union_all([p if p.area > 4 else Polygon() for p in shapely.get_parts(road)])
    road = shapely.union_all([Polygon(p.exterior, [h for h in p.interiors if Polygon(h).area > 6]) for p in shapely.get_parts(road) if not p.is_empty])
    walk = shapely.union_all(city).buffer(2.6).difference(shapely.union_all(fast).buffer(1.5)).difference(road)
    return road, walk, shapely.union_all(deck) if deck else Polygon()


def ring_points(poly, step):
    out = []
    for p in shapely.get_parts(poly):
        for r in [p.exterior, *p.interiors]:
            out.append(shapely.get_coordinates(r.segmentize(step))[:-1])
    return np.vstack(out) if out else np.zeros((0, 2))


def thin(P, cell):
    _, i = np.unique(np.floor(P / cell).astype(int), axis=0, return_index=True)
    return P[np.sort(i)]


def spans(net, below):
    """Bridges (or tunnels): each run as centre line, height and half width."""
    for c in net["chains"]:
        lay = layers(net, c)
        hit = (lay < 0) if below else (lay > 0)
        for a, b in ((e[0], e[1]) for e in np.flatnonzero(np.diff(np.r_[0, hit.astype(int), 0])).reshape(-1, 2)):
            yield c["xz"][a:b + 1], c["y"][a:b + 1], max(width(net["ways"][c["owner"][j][0]]["road"]) for j in set(c["seg"][a:b])) / 2


def under(P, runs, margin):
    """Lowest deck (or tunnel floor) height over each point, infinity where there is none."""
    out = np.full(len(P), np.inf)
    for p, y, half in runs:
        i = np.flatnonzero(shapely.contains_xy(LineString(p).buffer(half + margin, cap_style="flat"), *P.T))
        if len(i):
            q = LineString(p).project(shapely.points(P[i]))
            out[i] = np.minimum(out[i], np.interp(q, length(p), y))
    return out


COVER = 5.6  # a tunnel with less ground than this above its road is an open cut


def footprints(data, net, main_pts):
    """Mapped buildings, and the satellite-traced ones that can be seen from a road, as (id, tags, corners)."""
    streets, reach = cKDTree(np.vstack([c["xz"][::3] for c in net["chains"]])), cKDTree(main_pts)
    out = []
    for f, far in (("osm_buildings.json", 420), ("more_buildings.json", 200)):
        els = [e for e in json.loads((data / f).read_text(encoding="utf8"))["elements"] if len(e.get("geometry") or ()) > 3]
        x, z = network.project([q["lon"] for e in els for q in e["geometry"]], [q["lat"] for e in els for q in e["geometry"]])
        at = np.r_[0, np.cumsum([len(e["geometry"]) for e in els])]; q = np.c_[x, z]
        c = np.add.reduceat(q, at[:-1]) / np.diff(at)[:, None]
        keep = (reach.query(c)[0] < far) | (streets.query(c)[0] < 60)
        out += [(els[i]["id"], els[i]["tags"], q[at[i]:at[i + 1]]) for i in np.flatnonzero(keep)]
    return out


def areas(data):
    """Mapped car parks, water and sports courts, as (kind of ground, polygon)."""
    out = []
    for f in ("osm_parking.json", "osm_context.json"):
        for e in json.loads((data / f).read_text(encoding="utf8"))["elements"]:
            t = e.get("tags", {}); kind = 5 if t.get("amenity") == "parking" else 6 if t.get("natural") == "water" else 7 if t.get("leisure") == "pitch" and t.get("sport") != "soccer" else 0
            if kind and len(e.get("geometry") or ()) > 3:
                P = Polygon(np.c_[network.project([q["lon"] for q in e["geometry"]], [q["lat"] for q in e["geometry"]])])
                if P.is_valid and P.area > 60: out.append((kind, P))
    return out


def ground_mesh(net, G, road, walk, turns, m, box, built, special):
    decks, tunnels = list(spans(net, False)), list(spans(net, True))
    rims = [LineString(p).buffer(h + e, cap_style="flat") for runs, e in ((decks, 1.0), (tunnels, 0.3)) for p, _, h in runs]
    edge = thin(np.vstack([ring_points(road, 2.5), ring_points(walk, 5.0)] + [ring_points(r, 2.5) for r in rims]), 0.25)
    shore = thin(np.vstack([ring_points(p, 4.0 if p.area > 400 else 2.0) for _, p in special]), 1.2)
    rails = []
    for c in net["chains"]:
        R = right(tangent(c["xz"]))
        lay = np.r_[layers(net, c), 0] == 0
        w = np.array([width(net["ways"][w]["road"]) for w, _ in c["owner"]])[np.r_[c["seg"], c["seg"][-1]]]
        for f in (-0.32, 0, 0.32):
            rails.append((c["xz"] + R * (f * w)[:, None])[lay])
    rails = thin(np.vstack(rails + [t[:, :2] for t in turns]), 1.4)
    near_edge = cKDTree(edge)
    shapely.prepare(road); shapely.prepare(walk)
    rails = rails[(near_edge.query(rails)[0] > 1.3) & shapely.contains_xy(road, *rails.T)]
    x0, z0, x1, z1 = box
    grid = []
    for step, lo, hi in ((9, 2.5, 40), (24, 40, 260), (75, 260, 1e9)):
        g = np.stack(np.meshgrid(np.arange(x0, x1 + step, step), np.arange(z0, z1 + step, step)), -1).reshape(-1, 2) + np.random.default_rng(step).uniform(-step / 5, step / 5, (1, 2))
        d = near_edge.query(g)[0]
        grid.append(g[(d > lo) & (d <= hi)])
    grid = np.vstack(grid)
    grid = grid[~shapely.contains_xy(road, *grid.T)]
    shore = shore[(near_edge.query(shore)[0] > 1.5) & ~shapely.contains_xy(road, *shore.T)]; grid = grid[cKDTree(shore).query(grid)[0] > 2]
    P = np.vstack([edge, rails, grid, shore])
    T = Delaunay(P).simplices
    mid = P[T].mean(1)
    kind = np.where(shapely.contains_xy(road, *mid.T), 0, np.where(shapely.contains_xy(walk, *mid.T), 1, 2))
    kind[(kind == 2) & (cKDTree(built).query(mid)[0] < 8)] = 4
    if net["region"] == "centro": kind[(kind == 4) & (cKDTree(ring_points(road, 2.0)).query(mid)[0] < 6.5)] = 1  # in the centre the footway reaches the walls
    at_, p_ = shapely.STRtree(shapely.points(mid)).query([p for _, p in special], predicate="contains")[::-1]
    land = kind[at_] >= 2; kind[at_[land]] = np.array([k for k, _ in special])[p_[land]]
    y = G(P[:, 0], P[:, 1])
    gap = G.edge.copy()
    deck = under(P, decks, 1.05)
    low = (deck < np.inf) & (gap > 0.05) & (y > deck - 0.6)  # land may not rise through a bridge
    y[low] = deck[low] - 0.6
    floor = under(mid, tunnels, 0.3)
    kind[(kind > 0) & (floor < np.inf) & (y[T].mean(1) - np.where(floor < np.inf, floor, 0) < COVER)] = 3
    owner = np.array([c["rank"] >= 2 for c in net["chains"]])[G.chain[G.tree.query(P)[1]]]
    lift = ~low * KERB * owner * np.clip((14 - gap) / 9, 0, 1)
    V = np.c_[P[:, 0], y, P[:, 1]]
    n = np.zeros((len(P), 3))
    f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    f[f[:, 1] < 0] *= -1
    for k in range(3):
        np.add.at(n, T[:, k], f)
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
    up = V + np.c_[np.zeros(len(P)), lift, np.zeros(len(P))]
    m.add(("asphalt", "1ROAD", 1, 0), V, n, P / 5, T[kind == 0])
    m.add(("walk", "1CALCADA", 1, 0), up, n, P / 3, T[kind == 1])
    reach = near_edge.query(mid)[0] < 45  # land farther than this from a road is only looked at, which spares the physics engine
    for k, mat, surface in ((2, "grass", "1GRASS"), (4, "yard", "1CALCADA"), (5, "lot", "1CALCADA"), (6, "water", "1GRASS"), (7, "court", "1CALCADA"), (8, "plaza", "1CALCADA"), (9, "bike", "1CALCADA")):
        for pre, part in ((surface, reach), ("VIS", ~reach)): m.add((mat, pre, 1, 900 if k == 4 else FAR), up, n, P / 6, T[(kind == k) & part])
    rim = lambda a, b: np.unique(np.r_[np.arange(a - 4000, a, 200), np.linspace(a, b, 9), np.arange(b + 200, b + 4100, 200)]); gx, gz = np.meshgrid(rim(x0, x1), rim(z0, z1)); h = net["terrain"](np.clip(gx, x0, x1).ravel(), np.clip(gz, z0, z1).ravel()).reshape(gx.shape) - .4  # coarse land for the horizon, only outside the area with real ground, so that it can never cover a street
    q = np.dstack([gx, h, gz]); c = [v.reshape(-1, 3) for v in (q[1:, :-1], q[1:, 1:], q[:-1, 1:], q[:-1, :-1])]; f = np.cross(c[1] - c[0], c[3] - c[0]); f *= np.sign(f[:, 1:2]); mid_ = sum(c) / 4; out_ = (mid_[:, 0] < x0) | (mid_[:, 0] > x1) | (mid_[:, 2] < z0) | (mid_[:, 2] > z1); c, f = [v[out_] for v in c], f[out_]; m.quads(("grass", "VIS", 1, 30000), *c, [v[:, [0, 2]] / 24 for v in c], f / np.linalg.norm(f, axis=1)[:, None])
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    side = np.tile(kind == 0, 3)
    third = np.r_[T[:, 2], T[:, 0], T[:, 1]]
    es = np.sort(e, 1)
    code = es[:, 0].astype(np.int64) * len(P) + es[:, 1]
    is_road = np.isin(code, code[side]) & np.isin(code, code[~side]) & side
    a, b, t = e[is_road, 0], e[is_road, 1], third[is_road]
    keep = (lift[a] + lift[b]) > 0.01
    a, b, t = a[keep], b[keep], t[keep]
    d = P[b] - P[a]
    nn = np.c_[-d[:, 1], np.zeros(len(d)), d[:, 0]]
    s = np.sign((nn[:, [0, 2]] * (P[t] - P[a])).sum(1))
    nn = nn * s[:, None] / np.maximum(np.hypot(*d.T), 1e-6)[:, None]
    L = np.hypot(*d.T)[:, None]; o = np.zeros_like(L)
    m.quads(("concrete", "1GUIA", 1, 0), V[a], V[b], up[b], up[a], [np.c_[o, o], np.c_[L / 3, o], np.c_[L / 3, o + .05], np.c_[o, o + .05]], nn)
    inner = -nn * .16 + [0, .012, 0]; m.quads(("kerb", "VIS", 1, 200), up[a] + [0, .012, 0], up[b] + [0, .012, 0], up[b] + inner, up[a] + inner, [np.c_[o, o], np.c_[L, o], np.c_[L, o + .16], np.c_[o, o + .16]], np.tile([0, 1.0, 0], (len(a), 1)))  # granite kerb stones
    slope = np.degrees(np.arccos(np.clip(n[np.unique(T[kind == 0]), 1], 0, 1)))
    print(f"ground: {len(P)} points; triangles road {np.sum(kind == 0)}, footway {np.sum(kind == 1)}, land {np.sum(kind == 2)}; road area {road.area / 1e6:.2f} km2, meshed {tri_area(P, T[kind == 0]) / 1e6:.2f}; steepest road spot {np.tan(np.radians(slope.max())) * 100:.0f}%, 99.9%: {np.tan(np.radians(np.percentile(slope, 99.9))) * 100:.0f}%")
    return V, T, kind


def tri_area(P, T):
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    return (np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / 2).sum()


def strip(m, key, A, B, s, per=5.0):
    """Ribbon between two 3D lines of equal length."""
    u = (s / per)[:, None]; w = np.linalg.norm(B - A, axis=1)[:, None] / per; o = np.zeros_like(u)
    m.quads(key, A[:-1], B[:-1], B[1:], A[1:], [np.c_[o, u][:-1], np.c_[w, u][:-1], np.c_[w, u][1:], np.c_[o, u][1:]])


def bridges(net, G, road, deck, m):
    shapely.prepare(road)
    runs, inner = [], []
    for k, c in enumerate(net["chains"]):
        lay = layers(net, c)
        a = 0
        for i in range(1, len(lay) + 1):
            if i == len(lay) or (lay[i] != 0) != (lay[a] != 0):
                if lay[a] < 0:
                    runs.append((c, a, i, lay[a]))
                elif lay[a] > 0:  # reach one segment into the ground, or a curve leaves a wedge-shaped hole at the joint
                    runs.append((c, max(a - 1, 0), min(i + 1, len(lay)), lay[a]))
                a = i
    outlines = [LineString(c["xz"][a:b + 1]).buffer(max(width(net["ways"][c["owner"][j][0]]["road"]) for j in set(c["seg"][a:b])) / 2 - 0.4, cap_style="flat") for c, a, b, _ in runs]
    n_t = 0
    for q, (c, a, b, lay) in enumerate(runs):
        p, y = c["xz"][a:b + 1], c["y"][a:b + 1]
        w = np.array([width(net["ways"][c["owner"][j][0]]["road"]) for j in c["seg"][a:b]]); w = np.r_[w, w[-1]] / 2
        s, R = length(p), right(tangent(p))
        at = lambda off, dy: np.c_[p[:, 0] + R[:, 0] * off, y + dy, p[:, 1] + R[:, 1] * off]
        strip(m, ("asphalt", "1ROAD", 1, 0), at(-w, 0.01), at(w, 0.01), s)
        if lay < 0:
            n_t += 1
            for sg in (-1, 1):
                e = at(sg * (w + .3), 0)
                top = G(e[:, 0], e[:, 2]) - y
                top = np.where(top < COVER, np.maximum(top, 0) + .9, 5.3)
                strip(m, ("concrete", "1WALL", 1, 0), *((at(sg * (w + .3), -.3), at(sg * (w + .3), top))[::-sg]), s)
            g = G(p[:, 0], p[:, 1]) - y >= COVER
            for lo, hi in _runs(g[:-1] & g[1:]):
                sl = slice(lo, hi + 1)
                strip(m, ("concrete", "VIS", 1, 0), at(w + .3, 5.3)[sl], at(-w - .3, 5.3)[sl], s[sl])
            continue
        strip(m, ("concrete", "VIS", 1, 0), at(w + .35, -1.1), at(-w - .35, -1.1), s)
        others = shapely.union_all([o for r, o in enumerate(outlines) if r != q and runs[r][0] is not c] or [Polygon()])
        for sg in (-1, 1):
            strip(m, ("concrete", "VIS", 1, 0), *((at(sg * (w + .35), -1.1), at(sg * (w + .35), .9))[::sg]), s)
            line = p + R * (sg * (w - .1))[:, None]
            free = ~(shapely.contains_xy(others, *line.T) | (shapely.contains_xy(road, *line.T) & (np.abs(G(line[:, 0], line[:, 1]) - y) < 1.5)))
            ok = free[:-1] & free[1:]
            for lo, hi in _runs(ok):
                sl = slice(lo, hi + 1)
                A, B, C, D = (at(sg * (w + o), h)[sl] for o, h in ((0, 0), (0, .9), (.35, .9), (.35, 0)))
                strip(m, ("concrete", "1WALL", 1, 0), *((A, B)[::-sg]), s[sl]); strip(m, ("concrete", "VIS", 1, 0), *((B, C)[::-sg]), s[sl])
        for t in np.arange(12, s[-1] - 8, 24):  # columns, where they do not stand on a road
            i = int(np.searchsorted(s, t))
            g = float(G(p[i, 0], p[i, 1])[0])
            foot = shapely.Point(p[i]).buffer(1.2)
            crossed = any(o.intersects(foot) for r, o in enumerate(outlines) if runs[r][0] is not c)  # a tunnel or lower bridge
            if y[i] - g > 3 and not crossed and not road.intersects(foot):
                box(m, ("concrete", "1WALL", 1, 0), p[i], tangent(p)[i], 0.7, min(w[i] * .6, 3), g - 1, y[i] - 1.1)
    print(f"bridges: {len(runs) - n_t}, tunnels: {n_t}")


def _runs(ok):
    e = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))
    return [(a, b) for a, b in e.reshape(-1, 2) if b - a > 1]


def box(m, key, at, d, along, across, y0, y1):
    d = np.asarray(d); r = np.array([-d[1], d[0]])
    c = [np.asarray(at) + d * i * along + r * j * across for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    lo, hi = (np.array([[q[0], h, q[1]] for q in c]) for h in (y0, y1))
    k = np.roll(np.arange(4), -1)
    mid = np.r_[np.mean(c, 0)]
    n = np.array([[(c[i] + c[j])[0] / 2 - mid[0], 0, (c[i] + c[j])[1] / 2 - mid[1]] for i, j in zip(range(4), k)]); n /= np.linalg.norm(n, axis=1)[:, None]
    H = (y1 - y0) / 4; o = np.zeros(4)
    m.quads(key, lo, lo[k], hi[k], hi, [np.c_[o, o], np.c_[o + .4, o], np.c_[o + .4, o + H], np.c_[o, o + H]], n)


def markings(L, m, real):
    for l in L:
        if l["connector"]:
            continue
        p, w = l["p"], l["road"]["lane"] / 2
        s = length(p)
        R = right(tangent(p[:, :2]))
        def line(off, half, mat, dash=None):
            t = np.arange(0, s[-1], 1.0) if dash is None else np.sort(np.r_[np.arange(0, s[-1] - dash[0], sum(dash)), np.arange(0, s[-1] - dash[0], sum(dash)) + dash[0]])
            if len(t) < 2:
                return
            q = np.c_[[np.interp(t, s, p[:, k]) for k in range(3)]].T; r = np.c_[np.interp(t, s, R[:, 0]), np.interp(t, s, R[:, 1])]
            A, B = (np.c_[q[:, 0] + r[:, 0] * (off + h), q[:, 2] + 0.018, q[:, 1] + r[:, 1] * (off + h)] for h in (-half, half))
            i = np.arange(0, len(t) - 1, 1 if dash is None else 2)
            o = np.zeros(len(i)); u = t[i + 1] - t[i]
            m.quads((mat, "VIS", 1, 500), A[i], B[i], B[i + 1], A[i + 1], [np.c_[o, o], np.c_[o + .2, o], np.c_[o + .2, u], np.c_[o, u]])
        fast = l["road"]["rank"] < 2
        if l["left"] is not None:
            line(-w, .06 if not fast else .075, "white", (4, 8) if fast else (2, 4))
        elif l["two_way"]:
            if l["road"]["rank"] < 5.5: line(-w + .12, .055, "yellow")  # quiet streets have no centre line
        elif l["road"]["rank"] < 2:  # city streets have no edge lines
            line(-w + .05, .06, "white")
        if l["right"] is None and l["road"]["rank"] < 2:
            line(w - .05, .06, "white")
        if l["stop"] is not None:
            q, d = p[-1], tangent(p[:, :2])[-1]; r = np.array([-d[1], d[0]])
            def bar(a, b, off, half):
                c = [q[:2] + d * e + r * (off + f) for e, f in ((a, -half), (b, -half), (b, half), (a, half))]
                c = [np.array([[v[0], q[2] + .02, v[1]]]) for v in c]
                m.quads(("white", "VIS", 1, 300), *c, [np.array([[0, 0]]), np.array([[1, 0]]), np.array([[1, 1.]]), np.array([[0, 1.]])])
            bar(-.4, 0, 0, w)
            for off in np.arange(-w + .3, w, .8) if not real else ():  # real: crossings are drawn where they are mapped
                bar(.8, 3.6, off, .2)


def arch(net, G, m):
    """Arco da Inovação: concrete arch over two crossing decks, hung from it by stays. Feet and height are mapped; leg sizes and stay count are judged from photos."""
    feet, top = np.array([[-3186.6, 622.9], [-3160.3, 593.2]]), 100.0
    decks = []
    for c in net["chains"]:
        on = np.array([net["ways"][w]["road"]["name"] == "Arco da Inovação" and net["ways"][w]["road"]["layer"] > 0 for w, _ in c["owner"]])[c["seg"]]
        for a, b in _runs(on):
            decks.append((c["xz"][a:b + 1], c["y"][a:b + 1], width(net["ways"][c["owner"][c["seg"][a]][0]]["road"]) / 2))
    if not decks:
        return 0
    mid, half = feet.mean(0), np.hypot(*(feet[1] - feet[0])) / 2
    d = (feet[1] - feet[0]) / half / 2; r = np.array([-d[1], d[0]]); g = float(G(*mid[:, None])[0])
    a = np.linspace(0, np.pi, 61); u, h = -np.sign(np.cos(a)) * np.abs(np.cos(a)) ** .8, np.sin(a) ** .8  # fuller than an ellipse
    t = np.gradient(np.c_[u * half, h * top], axis=0); t /= np.linalg.norm(t, axis=1)[:, None]
    thick, wide = 2.2 - .8 * h, 3.8 - 1.8 * h  # half sizes, in the plane of the arch and across it
    ring = []
    for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        x = u * half - t[:, 1] * thick * i; q = mid + np.outer(x, d) + np.outer(wide * j, r)
        ring.append(np.c_[q[:, 0], g - 1 + h * top + t[:, 0] * thick * i, q[:, 1]])
    axis, s = np.mean(ring, 0), np.r_[0, np.cumsum(np.hypot(*np.diff(np.c_[u * half, h * top], axis=0).T))]
    for A, B in zip(ring, ring[1:] + ring[:1]):
        n = (A + B)[:-1] / 2 - axis[:-1]; n /= np.linalg.norm(n, axis=1)[:, None]
        v = s[:, None] / 4; o = np.zeros_like(v)
        m.quads(("concrete", "1WALL", 1, 9000), A[:-1], B[:-1], B[1:], A[1:], [np.c_[o, v][:-1], np.c_[o + 1, v][:-1], np.c_[o + 1, v][1:], np.c_[o, v][1:]], n)
    stays = []
    for p, y, w in decks:
        l, R = length(p), right(tangent(p)); k0 = int(np.argmin(np.hypot(*(p - mid).T)))
        for way in (-1, 1):
            for sg in (-1, 1):
                leg = np.sign(R[k0] @ d * sg)
                for n in range(8):
                    at = l[k0] + way * (25 + 9 * n)
                    if not 2 < at < l[-1] - 2:
                        continue
                    k = int(np.searchsorted(l, at)); e = p[k] + R[k] * sg * (w + .2)
                    i = int(np.argmin(np.abs(h - (.62 + .045 * n)) + (np.sign(u) != leg)))
                    stays.append((np.r_[e[0], y[k] + .5, e[1]], axis[i]))
    low = 99.0  # room under every stay from 1 m inside the edge of the road, where buses drive
    for A, B in stays:
        q = A + np.linspace(0, 1, 200)[:, None] * (B - A)
        for p, y, w in decks:
            dist, k = cKDTree(p).query(q[:, [0, 2]]); over = (dist < w - 1) & (q[:, 1] > y[k] - 1)
            low = min(low, *(q[over, 1] - y[k][over]), 99.0)
        z = (B - A) / np.linalg.norm(B - A); f = np.cross(z, [0, 1.0, 0]); f /= np.linalg.norm(f); c = [.09 * (f * np.cos(b) + np.cross(z, f) * np.sin(b)) for b in np.arange(4) * np.pi / 2]
        for i in range(4):
            uv = np.array([[0, 0], [.1, 0], [.1, 1], [0, 1]], float)
            m.quads(("white", "VIS", 1, 4000), *(q_[None] for q_ in (A + c[i], A + c[i - 1], B + c[i - 1], B + c[i])), [x[None] for x in uv], ((c[i] + c[i - 1]) / np.linalg.norm(c[i] + c[i - 1]))[None])
    print(f"arch: {len(decks)} decks, {len(stays)} stays, lowest stay over a lane {low:.1f} m")
    return low


def trees(data, G, road, walk, feet, main_pts, avenue, rows, box_, m):
    ctx = json.loads((data / "osm_context.json").read_text(encoding="utf8"))["elements"]
    rng = np.random.default_rng(5)
    reach = cKDTree(main_pts)
    spots = []
    for e in ctx:
        t = e.get("tags", {})
        if t.get("natural") == "tree" and "lat" in e:
            spots.append(np.c_[network.project([e["lon"]], [e["lat"]])])
        elif "geometry" in e and (t.get("natural") in ("wood", "scrub") or t.get("landuse") in ("forest", "grass", "meadow") or t.get("leisure") in ("park", "garden")):
            P = Polygon(np.c_[network.project([q["lon"] for q in e["geometry"]], [q["lat"] for q in e["geometry"]])]) if len(e["geometry"]) > 3 else None
            if P is None or not P.is_valid:
                continue
            P = P.intersection(shapely.box(*box_))
            dense = 1 / 70 if t.get("natural") == "wood" or t.get("landuse") == "forest" else 1 / 420
            if P.is_empty:
                continue
            k = min(int(P.area * dense), 30000); b = P.bounds
            q = rng.uniform(b[:2], b[2:], (int(k * (b[2] - b[0]) * (b[3] - b[1]) / P.area) if P.area > 1 else 0, 2))[:200000]
            shapely.prepare(P)
            spots.append(q[shapely.contains_xy(P, *q.T)] if len(q) else q)
    a = rng.uniform(0, 2 * np.pi, len(main_pts)); r = rng.uniform(5, 34, len(main_pts))  # street trees OSM does not map
    spots.append((main_pts + np.c_[np.cos(a), np.sin(a)] * r[:, None])[rng.random(len(main_pts)) < 0.3])
    q = thin(np.vstack([rows, *spots]), 4.5)
    q = q[reach.query(q)[0] < 300]
    clear = road.buffer(.6); shapely.prepare(clear)
    keep = ~shapely.contains_xy(clear, *q.T)
    q = q[keep]
    hit = shapely.STRtree([f.buffer(1.5) for f in feet]).query(shapely.points(q), predicate="within")[0] if feet else []
    q = np.delete(q, hit, 0)
    y = G(q[:, 0], q[:, 1]) - .15
    h = rng.uniform(5, 10.5, len(q)); a = rng.uniform(0, np.pi, len(q)); kind = rng.random(len(q)); kind[cKDTree(avenue).query(q)[0] > 40] *= .93  # palms and flowering ipês mostly line the avenues
    big = detail.squares(str(data), box_)  # old trees of the squares
    if big is not None: shapely.prepare(big); h = np.where(shapely.contains_xy(big, *q.T), h * 1.75, h)
    near = cKDTree(avenue).query(q)[0] < 45
    if near.sum() and box_[2] - box_[0] < 6000: plant(q[near], y[near], h[near], a[near], kind[near], m); far = 160.0  # in full detail areas the trees along the streets are solid ones, flat ones only take over in the distance
    else: near[:] = False; far = 0
    for name, sel in (("tree_a", kind < .42), ("tree_b", (kind >= .42) & (kind < .84)), ("palm", (kind >= .84) & (kind < .95)), ("ipe", kind >= .95)):
        for turn in (0, np.pi / 3, 2 * np.pi / 3):
            d = np.c_[np.cos(a + turn), np.sin(a + turn)][sel] * h[sel][:, None] / 2; p, b, t = q[sel], y[sel], (y + h)[sel]
            A, B = p - d, p + d; v = lambda s, yy: np.c_[s[:, 0], yy, s[:, 1]]; o = np.zeros(len(p))
            k4 = ("tree_a", "tree_b", "palm", "ipe").index(name); uv = [np.c_[(k4 % 2 + q0) / 2, (k4 // 2 + q1) / 2] for q0, q1 in ((o + .004, o + .996), (o + .996, o + .996), (o + .996, o + .004), (o + .004, o + .004))]  # four kinds on one sheet
            up = np.tile([0, 1.0, 0], (len(p), 1))
            for s in (1, -1):
                n = up
                for part, lod in ((near[sel], (far, 700)), (~near[sel], 700)):
                    if part.any(): m.quads(("trees", "VIS", 1, lod), *(w[part] for w in (v(A, b), v(B, b), v(B, t), v(A, t))), [w[part] for w in uv], n[part])
    print(f"trees: {len(q)}")


def plant(q, y, h, turn, kind, m, close=(0, 160)):
    """Solid street trees: a trunk that forks into limbs, and sprays of leaves around them. Shapes follow the trees common in the city:
    broad umbrella crowns (sibipiruna, tipuana), dense round ones (oiti) and flowering ipê; palms get a tall trunk and arching fronds."""
    rng = np.random.default_rng(31); sprays, limbs = defaultdict(list), []
    for p, y0, size, a, k in zip(q, y, h, turn, kind):
        if .84 <= k < .95:
            H = size * 1.35; limbs.append((np.r_[p[0], y0, p[1]], np.r_[p[0] + .2, y0 + H, p[1]], .2, .13))
            for f in np.arange(11) * 2 * np.pi / 11 + a:
                d = np.r_[np.cos(f), 0, np.sin(f)]; c = np.r_[p[0] + .2, y0 + H, p[1]]; s = np.cross(d, [0, 1.0, 0]) * .5; w = rng.uniform(.85, 1.1)
                A, B, C = c, c + d * 1.5 * w + [0, .75, 0], c + d * 3.0 * w + [0, -.5 * w, 0]
                for u0, u1, P0, P1 in ((0, .5, A, B), (.5, 1, B, C)): sprays["frond"].append((P0 - s, P1 - s, P1 + s, P0 + s, (u0, u1), [0, 1.0, 0]))
            continue
        wide = k < .42; ipe = k >= .95; H = size * (1.12 if wide else .95); fork = H * (.36 if wide else .3); R = H * (.62 if wide else .36); C = np.r_[p[0], y0 + H * (.76 if wide else .64), p[1]]; V = H * (.24 if wide else .35)
        base, top = np.r_[p[0], y0, p[1]], np.r_[p[0] + rng.uniform(-.2, .2), y0 + fork, p[1] + rng.uniform(-.2, .2)]; limbs.append((base, top, .03 * H, .021 * H))
        for b in range(5): f = a + b * 2 * np.pi / 5 + rng.uniform(-.3, .3); limbs.append((top, C + [np.cos(f) * R * .62, rng.uniform(-.25, .35) * V, np.sin(f) * R * .62], .013 * H, .004 * H))
        lobes = [(np.r_[np.cos(f) * R * v, rng.uniform(-.45, .55) * V, np.sin(f) * R * v], rng.uniform(.42, .62)) for f, v in zip(a + np.arange(8) * .785 + rng.uniform(-.3, .3, 8), rng.uniform(.4, .8, 8))] + [(np.r_[0, V * .55, 0], .6)]  # a crown is a heap of uneven bunches, not a ball
        for o, big in lobes:
            for e in rng.normal(size=(7, 3)):
                e /= np.linalg.norm(e); e[1] = abs(e[1]) * .9 - .25; c = C + o + e * [R * big * .5, V * big * .7, R * big * .5]; w = R * big * rng.uniform(.52, .78) * (1 if wide else 1.25); c[1] = max(c[1], y0 + 3.0 + w * .8); nn = e + rng.normal(0, .5, 3); nn /= np.linalg.norm(nn); s = np.cross(nn, [.3, .1, 1.0]); s /= np.linalg.norm(s); t = np.cross(s, nn); light = (o + e * R * .3) / R * .5 + [0, .7, 0]
                sprays["bloom" if ipe else "spray"].append((c - s * w - t * w, c + s * w - t * w, c + s * w + t * w, c - s * w + t * w, int(rng.integers(4)), light / np.linalg.norm(light)))
    for name, parts in sprays.items():
        A, B, C, D = (np.array([x[k] for x in parts]) for k in range(4)); n = np.array([x[5] for x in parts], float)
        if name == "frond": u = np.array([x[4] for x in parts]); o = np.zeros(len(u)); uv = [np.c_[u[:, 0], o], np.c_[u[:, 1], o], np.c_[u[:, 1], o + 1], np.c_[u[:, 0], o + 1]]
        else: i = np.array([x[4] for x in parts]); uv = [np.c_[(i % 2 + x) / 2, (i // 2 + z) / 2] for x, z in ((0, 1), (1, 1), (1, 0), (0, 0))]
        m.quads((name, "VIS", 1, close), A, B, C, D, uv, n); m.quads((name, "VIS", 1, close), B, A, D, C, [uv[1], uv[0], uv[3], uv[2]], n)
    P, Q, r0, r1 = (np.array([x[k] for x in limbs]) for k in range(4)); d = Q - P; d /= np.linalg.norm(d, axis=1)[:, None]; s = np.cross(d, [.13, .07, 1.0]); s /= np.linalg.norm(s, axis=1)[:, None]; t = np.cross(d, s); L = np.linalg.norm(Q - P, axis=1)[:, None]
    for f in range(6):
        e, g = ((s * np.cos(b) + t * np.sin(b)) for b in (f * np.pi / 3, (f + 1) * np.pi / 3)); o = np.zeros_like(L)
        m.quads(("bark", "VIS", 1, close), P + g * r0[:, None], P + e * r0[:, None], Q + e * r1[:, None], Q + g * r1[:, None], [np.c_[o + (f + 1) / 6, L / 2], np.c_[o + f / 6, L / 2], np.c_[o + f / 6, o], np.c_[o + (f + 1) / 6, o]], (e + g) / np.linalg.norm(e + g, axis=1)[:, None])
    print(f"solid trees: {len(q)}")


def divider(net, G, road, m):
    """Concrete divider of the motorway."""
    shapely.prepare(road)
    wall = 0.0
    for c in net["chains"]:
        lay = layers(net, c); r0 = [net["ways"][w]["road"] for w, _ in c["owner"]]
        ok = np.array([r0[j]["kind"] == "motorway" and not r0[j]["link"] for j in c["seg"]]) & (lay == 0)
        w = np.array([width(r0[j]) / 2 for j in c["seg"]]); R = right(tangent(c["xz"])); s = length(c["xz"])
        for lo, hi in _runs(ok):
            q = c["xz"][lo:hi + 1] - R[lo:hi + 1] * (np.r_[w[lo:hi], w[hi - 1]] + .45)[:, None]
            free = ~shapely.contains_xy(road, *q.T)
            y = G(q[:, 0], q[:, 1])
            for a, b in _runs(free[:-1] & free[1:]):
                A, B = q[a:b + 1], q[a:b + 1] - R[lo + a:lo + b + 1] * .4
                v = lambda P, h: np.c_[P[:, 0], y[a:b + 1] + h, P[:, 1]]; ss = s[lo + a:lo + b + 1]
                strip(m, ("concrete", "1WALL", 1, 0), v(A, 0), v(A, .85), ss); strip(m, ("concrete", "VIS", 1, 0), v(A, .85), v(B, .85), ss); strip(m, ("concrete", "1WALL", 1, 0), v(B, .85), v(B, 0), ss); wall += ss[-1] - ss[0]
    print(f"motorway divider: {wall / 1000:.1f} km")


def spawns(L, m, near):
    """Pit and grid places on the right-hand lane closest to a point, one behind the other."""
    best = min((l for l in L if not l["connector"] and l["right"] is None and l["road"]["rank"] <= 4 and length(l["p"])[-1] > 150), key=lambda l: np.hypot(*(l["p"][len(l["p"]) // 2, :2] - near)))
    p, s = best["p"], length(best["p"])
    d = tangent(p[:, :2])
    n = int(min(24, (s[-1] - 20) // 8))
    for i in range(n):
        t = s[-1] - 15 - 8 * i
        x, z, y = (np.interp(t, s, p[:, k]) for k in range(3)); k = min(np.searchsorted(s, t), len(d) - 1)
        for name in ("AC_PIT", "AC_START"):
            m.dummy(f"{name}_{i}", x, y + .1, z, *d[k])
    m.dummy("AC_HOTLAP_START_0", *(p[0, [0, 2, 1]] + [0, .1, 0]), *d[0])
    r = right(d)
    for g, t in enumerate((s[-1] * .35, s[-1] * .65)):
        k = min(np.searchsorted(s, t), len(d) - 1)
        for side, o in (("L", -7), ("R", 7)):
            m.dummy(f"AC_TIME_{g}_{side}", p[k, 0] + r[k, 0] * o, p[k, 2], p[k, 1] + r[k, 1] * o, *d[k])
    print(f"{n} starting places on {best['road']['name']} at ({p[0, 0]:.0f}, {p[0, 1]:.0f})")
    return n


if __name__ == "__main__":
    data, out = Path(sys.argv[1]), Path(sys.argv[2])
    t0 = time.time()
    net = pickle.load(open(out / "heights.pkl", "rb")); lg = pickle.load(open(out / "lanes.pkl", "rb"))
    L = lg["lanes"]
    part = sys.argv[3] if len(sys.argv) > 3 else "all"
    TEXTURES = {**tex.make(), **facades.make()}; skin.PALM = TEXTURES["palm.png"]
    settle(net)
    G = Ground(net)
    xz = np.vstack([c["xz"] for c in net["chains"]])
    box_ = (*(xz.min(0) - 500), *(xz.max(0) + 500))
    stamp = hashlib.md5(b"".join([inspect.getsource(polygons).encode(), (out / "heights.pkl").read_bytes(), (out / "lanes.pkl").read_bytes()])).hexdigest(); kept = out / "shapes.pkl"
    was, shapes = pickle.load(open(kept, "rb")) if kept.exists() else (None, None)
    if was != stamp:
        shapes = polygons(net, lg["turns"], L)
        if part != "city" or not kept.exists(): pickle.dump((stamp, shapes), open(kept, "wb"))
    road, walk, deck = shapes
    if len(sys.argv) > 4:
        box_ = tuple(map(float, sys.argv[4].split(",")))
        for l in L:
            c = l["p"][len(l["p"]) // 2]
            if not (box_[0] < c[0] < box_[2] and box_[1] < c[1] < box_[3]): l.update(connector=True, stop=None)
        road, walk = (shapely.clip_by_rect(g, *box_) for g in (road, walk))
    main_pts = thin(np.vstack([l["p"][:, :2] for l in L if not l["connector"]]), 6)
    avenue = thin(np.vstack([l["p"][:, :2] for l in L if not l["connector"] and 1.9 < l["road"]["rank"] < 4.6]), 5)
    if net["region"] == "centro": avenue = np.vstack([avenue, detail.shopping(str(data), net)])
    lots = [p for k, p in areas(data) if k == 5]; special = areas(data) + detail.areas(str(data), net["region"])
    known = survey.facts("buildings"); houses = [(n, survey.apply(t, known.get(str(n))), q) for n, t, q in footprints(data, net, main_pts)]; houses = [h for h in houses if "building" in h[1]]  # a survey can say that a mapped building is not one
    if net["region"] == "centro":
        look = [(q.mean(0), t) for _, t, q in houses if t.get("facade")]; buildings.LOOKS[:] = [np.array([p for p, _ in look]), [t for _, t in look], np.array([int(t.get("building:levels", 2)) for _, t in look])]
    if len(sys.argv) > 4: houses = [h for h in houses if box_[0] < h[2][0, 0] < box_[2] and box_[1] < h[2][0, 1] < box_[3]]
    models = {k: Model(k) for k in {"land": ("ground", "structures"), "city": ("city", "green", "furniture")}.get(part, ("ground", "structures", "city", "green", "furniture"))}
    if part != "city":
        ground_mesh(net, G, road, walk, lg["turns"], models["ground"], box_, thin(np.vstack([(q[:-1] + (q[1:] - q[:-1]) * f) for _, _, q in houses for f in (0, .5)]), 3), special)
        zebras = detail.crossings(str(data), net["region"], net); markings(L, models["ground"], bool(zebras)); street.zebras(zebras, G, models["ground"])
        bridges(net, G, road, deck, models["structures"])
    n = spawns(L, models.get("ground", Model("unused")), np.array([-1184.0, -1650.0] if net["region"] == "centro" else [-1080.0, -2850.0]))
    if part != "land":
        raw = heights.Terrain.load(data, *np.meshgrid(np.arange(box_[0], box_[2], 15), np.arange(box_[1], box_[3], 15))) - heights.DATUM
        dsm = lambda x, z: raw[np.clip((z - box_[1]) / 15, 0, raw.shape[0] - 1).astype(int), np.clip((x - box_[0]) / 15, 0, raw.shape[1] - 1).astype(int)] - net["terrain"](x, z)
        city, items = models["city"], models["furniture"]
        feet, info = buildings.buildings(houses, G, road, main_pts, avenue, data, dsm, landmarks.WHAT, lots, city)
        sheets = landmarks.build(info, G, main_pts, buildings.Batch(city), city)
        arch(net, G, city)
        street.fences(road, walk, info, lots, G, city)
        trees(data, G, road, walk, feet, main_pts, avenue, street.tree_rows(L), box_, models["green"])
        street.car_parks(lots, G, road, feet, box_, items, landmarks.Kit(None, items, G, None, {}) if net["region"] == "centro" else None)
        street.road_paint(L, walk, items, net["region"] != "centro"); zebra = detail.crossings(str(data), net["region"], net); kit = landmarks.Kit(None, items, G, None, {}) if zebra else None; street.parked(L, zebra, items, kit); props.furniture(kit, str(data), net, G, road, zebra); found = roadside.build(kit, L, str(data), net, G, road, items) if kit else {}
        divider(net, G, road, items)
        lamps = street.poles(L, road, items, detail.points(str(data), net["region"], "object--support--utility-pole"))
        sheets |= found; sheets["cars"] = street.car_sheet(); sheets |= fronts.sheets() | fronts.shopfront.sheets()
        sheets |= street.signs(L, net, buildings.named_places(data, info, main_pts, box_, landmarks.WHAT), road, items)
        for k, img in sheets.items():
            TEXTURES[f"{k}.png"] = tex.png(np.asarray(img)); MATERIALS.setdefault(k, (k, .34, .32, .06, 0, 0))
        pickle.dump({"lamps": lamps, "pits": n, "box": box_, "road": road}, open(out / "scene.pkl", "wb"))
    (out / "models").mkdir(exist_ok=True)
    for k, m in models.items():
        raw_ = m.build(); (out / "models" / f"{k}.kn5").write_bytes(raw_); print(f"  {k}.kn5 {len(raw_) / 1e6:.1f} MB")
    print(f"{time.time() - t0:.0f} s")
