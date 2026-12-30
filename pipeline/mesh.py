"""Build the track's models from the solved road network.

Usage: python pipeline/mesh.py D:/ac-sjc/data D:/ac-sjc/build/slice [land|city]     (the two halves can run at the same time)
"""
import json, pickle, sys, time
from collections import Counter, defaultdict
from pathlib import Path

import mapbox_earcut
import numpy as np
import shapely
from scipy.spatial import Delaunay, cKDTree
from shapely import LineString, Polygon

import heights, kn5, network
import textures as tex
from lanes import length, right, tangent
from network import width
from surface import Ground, layers, settle

TILE = 250.0
KERB = 0.14
IDENTITY = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
# material: texture, ambient, diffuse, specular, alpha tested, drawn on top of the road
MATERIALS = {"asphalt": ("asphalt", .32, .32, .06, 0, 0), "walk": ("walk", .3, .3, .03, 0, 0), "grass": ("grass", .3, .3, 0, 0, 0), "yard": ("yard", .3, .3, .02, 0, 0), "concrete": ("concrete", .3, .3, .04, 0, 0),
             "clay": ("clay", .3, .3, .02, 0, 0), "slab": ("slab", .3, .3, .02, 0, 0), "white": ("white", .34, .34, .12, 0, 1), "yellow": ("yellow", .34, .34, .12, 0, 1), "metal": ("metal", .3, .3, .25, 0, 0),
             **{k: (k, .32, .32, .05, 0, 0) for k in ("tower_a", "tower_b", "office", "house_a", "house_b", "shed")}, **{k: (k, .36, .3, 0, 1, 0) for k in ("tree_a", "tree_b")}}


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
        for (mat, prefix, shown, lod), parts in sorted(self.parts.items(), key=lambda kv: str(kv[0])):
            base = np.cumsum([0] + [len(p[0]) for p in parts])
            V, N, U = (np.vstack([p[k] for p in parts]) for k in range(3))
            T = np.vstack([p[3] + b for p, b in zip(parts, base)])
            g = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
            flip = (g * N[T].mean(1)).sum(1) < 0
            T[flip] = T[flip][:, ::-1]
            T = T[np.linalg.norm(g, axis=1) > 1e-5]
            mid = V[T].mean(1)
            cell = np.floor(mid[:, [0, 2]] / TILE).astype(int)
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
                    root["children"].append({"type": 2, "name": f"{prefix}_{mat}_{serial}", "active": 1, "flags": (0 if MATERIALS[mat][5] else 1, int(shown), 0), "vertices": out.tobytes(), "indices": idx.ravel().astype("<u2").tobytes(),
                                             "material": order[mat], "layer": 0, "lod_in": 0.0, "lod_out": float(lod), "sphere": (*map(float, c), float(np.linalg.norm(v - c, axis=1).max())), "renderable": int(shown), "children": []})
                    serial += 1
        images = {MATERIALS[m][0] + ".png" for m in mats}
        everything = TEXTURES
        materials = []
        for m in mats:
            t, amb, dif, spec, cut, paint = MATERIALS[m]
            props = [("ksAmbient", amb), ("ksDiffuse", dif), ("ksSpecular", spec), ("ksSpecularEXP", 14.0), ("ksAlphaRef", 0.5 if cut else 0.0), ("ksEmissive", 0.0)]
            materials.append({"name": m, "shader": "ksPerPixelAT" if cut else "ksPerPixel", "blend": 0, "alpha_test": cut, "depth": 0, "props": [(k, (v,) + (0.0,) * 9) for k, v in props], "samples": [("txDiffuse", 0, t + ".png")]})
        return kn5.dumps({"version": 5, "extra": None, "textures": [(1, i, everything[i]) for i in sorted(images)], "materials": materials, "root": root})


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


def ground_mesh(net, G, road, walk, turns, m, box, built):
    decks, tunnels = list(spans(net, False)), list(spans(net, True))
    rims = [LineString(p).buffer(h + e, cap_style="flat") for runs, e in ((decks, 1.0), (tunnels, 0.3)) for p, _, h in runs]
    edge = thin(np.vstack([ring_points(road, 2.5), ring_points(walk, 5.0)] + [ring_points(r, 2.5) for r in rims]), 0.25)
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
    P = np.vstack([edge, rails, grid])
    T = Delaunay(P).simplices
    mid = P[T].mean(1)
    kind = np.where(shapely.contains_xy(road, *mid.T), 0, np.where(shapely.contains_xy(walk, *mid.T), 1, 2))
    kind[(kind == 2) & (cKDTree(built).query(mid)[0] < 8)] = 4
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
    m.add(("grass", "1GRASS", 1, 0), up, n, P / 6, T[kind == 2])
    m.add(("yard", "1CALCADA", 1, 0), up, n, P / 6, T[kind == 4])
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


def markings(L, m):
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
            line(-w + .12, .055, "yellow")
        elif l["road"]["rank"] < 5:
            line(-w + .05, .06, "white")
        if l["right"] is None and l["road"]["rank"] < 5:
            line(w - .05, .06, "white")
        if l["stop"] is not None:
            q, d = p[-1], tangent(p[:, :2])[-1]; r = np.array([-d[1], d[0]])
            def bar(a, b, off, half):
                c = [q[:2] + d * e + r * (off + f) for e, f in ((a, -half), (b, -half), (b, half), (a, half))]
                c = [np.array([[v[0], q[2] + .02, v[1]]]) for v in c]
                m.quads(("white", "VIS", 1, 300), *c, [np.array([[0, 0]]), np.array([[1, 0]]), np.array([[1, 1.]]), np.array([[0, 1.]])])
            bar(-.4, 0, 0, w)
            for off in np.arange(-w + .3, w, .8):
                bar(.8, 3.6, off, .2)


def buildings(els, G, road, main_pts, dsm, box_, m):
    reach = cKDTree(main_pts)
    shapely.prepare(road)
    stats = Counter()
    feet = []
    for number, t, q in els:
        if t.get("tower:type") == "monument":  # legs of the Arco, see arch()
            continue
        c = q.mean(0); P = Polygon(q)
        if not P.is_valid or P.area < 30:
            continue
        if road.intersects(P):
            b = P.bounds
            P = P.difference(shapely.clip_by_rect(road, b[0] - 5, b[1] - 5, b[2] + 5, b[3] + 5).buffer(1.0)); stats["trimmed at a road"] += 1
            P = max(shapely.get_parts(P), key=lambda q: q.area, default=None)
            if P is None or P.area < 25 or P.geom_type != "Polygon":
                continue
        P = shapely.geometry.polygon.orient(P.simplify(0.15), 1)
        rng = np.random.default_rng(number % 2 ** 32)
        try:
            h = float(str(t.get("height", "")).replace("m", "")); stats["height tag"] += 1
        except ValueError:
            try:
                h = float(t["building:levels"]) * 3.0 + 0.8; stats["levels tag"] += 1
            except (KeyError, ValueError):
                seen = float(dsm(np.array([c[0]]), np.array([c[1]]))[0]) if P.area > 250 else 0
                if seen > 9:
                    h = min(seen * 1.25, 75); stats["satellite"] += 1
                else:
                    h = rng.uniform(5.5, 8.5) if P.area > 400 else rng.uniform(3.2, 6.6); stats["guessed"] += 1
        ring = shapely.get_coordinates(P.exterior)
        gy = G(ring[:, 0], ring[:, 1])
        y0, y1 = gy.min() - .6, gy.max() + h
        d = np.diff(ring, axis=0); L = np.hypot(*d.T)
        n = np.c_[d[:, 1], np.zeros(len(d)), -d[:, 0]] / np.maximum(L, 1e-6)[:, None]
        big = P.area > 900
        mat = ("shed" if h < 13 and big else "office" if h > 12 and (big or t.get("building") in ("office", "commercial")) else rng.choice(["tower_a", "tower_b"]) if h > 9 else rng.choice(["house_a", "house_b"]))
        per = 12.0
        A, B = ring[:-1], ring[1:]
        v = lambda q, y: np.c_[q[:, 0], np.full(len(q), y), q[:, 1]]
        near = reach.query(c)[0] < 130
        u0 = np.r_[0, np.cumsum(L)[:-1]] / per; top, bot = np.zeros(len(L)), np.full(len(L), (y1 - y0) / per)
        far = 1500 if h > 15 else 800
        m.quads((mat, "1WALL" if near else "VIS", 1, 0 if near else far), v(A, y0), v(B, y0), v(B, y1), v(A, y1), [np.c_[u0, bot], np.c_[u0 + L / per, bot], np.c_[u0 + L / per, top], np.c_[u0, top]], n)
        r = ring[:-1]
        tri = mapbox_earcut.triangulate_float64(r, np.array([len(r)], "u4")).reshape(-1, 3)
        m.add(("clay" if mat.startswith("house") else "slab", "VIS", 1, far), v(r, y1), np.tile([0, 1.0, 0], (len(r), 1)), r / 4, tri)
        feet.append(P)
    print(f"buildings: {len(feet)}; heights from {dict(stats)}")
    return feet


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
        m.quads(("concrete", "1WALL", 1, 0), A[:-1], B[:-1], B[1:], A[1:], [np.c_[o, v][:-1], np.c_[o + 1, v][:-1], np.c_[o + 1, v][1:], np.c_[o, v][1:]], n)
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
            m.quads(("white", "VIS", 1, 0), *(q_[None] for q_ in (A + c[i], A + c[i - 1], B + c[i - 1], B + c[i])), [x[None] for x in uv], ((c[i] + c[i - 1]) / np.linalg.norm(c[i] + c[i - 1]))[None])
    print(f"arch: {len(decks)} decks, {len(stays)} stays, lowest stay over a lane {low:.1f} m")
    return low


def trees(data, G, road, walk, feet, main_pts, box_, m):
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
    a = rng.uniform(0, 2 * np.pi, len(main_pts)); r = rng.uniform(9, 45, len(main_pts))  # street trees OSM does not map
    spots.append((main_pts + np.c_[np.cos(a), np.sin(a)] * r[:, None])[rng.random(len(main_pts)) < 0.16])
    q = thin(np.vstack(spots), 4.5)
    q = q[reach.query(q)[0] < 300]
    clear = road.buffer(1.6); shapely.prepare(clear)
    keep = ~shapely.contains_xy(clear, *q.T)
    q = q[keep]
    hit = shapely.STRtree([f.buffer(1.5) for f in feet]).query(shapely.points(q), predicate="within")[0] if feet else []
    q = np.delete(q, hit, 0)
    y = G(q[:, 0], q[:, 1]) - .15
    h = rng.uniform(5, 10.5, len(q)); a = rng.uniform(0, np.pi, len(q)); kind = rng.random(len(q)) < .5
    for name, sel in (("tree_a", kind), ("tree_b", ~kind)):
        for turn in (0, np.pi / 2):
            d = np.c_[np.cos(a + turn), np.sin(a + turn)][sel] * h[sel][:, None] / 2; p, b, t = q[sel], y[sel], (y + h)[sel]
            A, B = p - d, p + d; v = lambda s, yy: np.c_[s[:, 0], yy, s[:, 1]]; o = np.zeros(len(p))
            uv = [np.c_[o, o + 1], np.c_[o + 1, o + 1], np.c_[o + 1, o], np.c_[o, o]]
            up = np.tile([0, 1.0, 0], (len(p), 1))
            side = np.c_[-d[:, 1], np.zeros(len(d)), d[:, 0]] / (h[sel] / 2)[:, None]
            for s in (1, -1):
                n = side * s * .5 + up * .85
                m.quads((name, "VIS", 1, 700), v(A, b), v(B, b), v(B, t), v(A, t), uv, n)
    print(f"trees: {len(q)}")


def furniture(net, L, lights, G, road, m):
    """Street lamps, traffic light poles, and the concrete divider of the motorway."""
    shapely.prepare(road)
    lamps = []
    for l in L:
        if l["connector"] or l["right"] is not None or l["road"]["layer"]:
            continue
        s = length(l["p"])
        for t in np.arange(12, s[-1] - 6, 36):
            p = np.array([np.interp(t, s, l["p"][:, k]) for k in range(3)]); i = min(np.searchsorted(s, t), len(s) - 2)
            d = tangent(l["p"][:, :2])[i]; r = np.array([-d[1], d[0]])
            q = p[:2] + r * (l["road"]["lane"] / 2 + l["road"]["right"] + .7)
            if not road.contains(shapely.Point(q)):
                lamps.append((q, d, r, p[2]))
    for q, d, r, y in lamps:
        box(m, ("metal", "VIS", 1, 450), q, d, .07, .07, y - .3, y + 9)
        box(m, ("metal", "VIS", 1, 450), q - r * 1.3, d, .07, 1.3, y + 8.9, y + 9.02)
    n = 0
    for l in L:
        if l["stop"] is not None and l["right"] is None:
            p, d = l["p"][-1], tangent(l["p"][:, :2])[-1]; r = np.array([-d[1], d[0]])
            q = p[:2] + r * (l["road"]["lane"] / 2 + .8) + d
            box(m, ("metal", "VIS", 1, 350), q, d, .09, .09, p[2] - .2, p[2] + 5.6); box(m, ("metal", "VIS", 1, 350), q - r * 2.2, d, .07, 2.2, p[2] + 5.4, p[2] + 5.55); box(m, ("metal", "VIS", 1, 350), q - r * 4, d, .15, .2, p[2] + 4.7, p[2] + 5.7); n += 1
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
    print(f"lamps: {len(lamps)}, light poles: {n}, motorway divider: {wall / 1000:.1f} km")
    return lamps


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
    TEXTURES = tex.make()
    settle(net)
    G = Ground(net)
    xz = np.vstack([c["xz"] for c in net["chains"]])
    box_ = (*(xz.min(0) - 500), *(xz.max(0) + 500))
    main_pts = thin(np.vstack([l["p"][:, :2] for l in L if not l["connector"]]), 6)
    road, walk, deck = polygons(net, lg["turns"], L)
    houses = footprints(data, net, main_pts)
    part = sys.argv[3] if len(sys.argv) > 3 else "all"
    models = {k: Model(k) for k in {"land": ("ground", "structures"), "city": ("city", "green", "furniture")}.get(part, ("ground", "structures", "city", "green", "furniture"))}
    if part != "city":
        ground_mesh(net, G, road, walk, lg["turns"], models["ground"], box_, thin(np.vstack([(q[:-1] + (q[1:] - q[:-1]) * f) for _, _, q in houses for f in (0, .5)]), 3))
        markings(L, models["ground"])
        bridges(net, G, road, deck, models["structures"])
    n = spawns(L, models.get("ground", Model("unused")), np.array([-1080.0, -2850.0]))
    if part != "land":
        raw = heights.Terrain.load(data, *np.meshgrid(np.arange(box_[0], box_[2], 15), np.arange(box_[1], box_[3], 15))) - heights.DATUM
        dsm = lambda x, z: raw[np.clip((z - box_[1]) / 15, 0, raw.shape[0] - 1).astype(int), np.clip((x - box_[0]) / 15, 0, raw.shape[1] - 1).astype(int)] - net["terrain"](x, z)
        feet = buildings(houses, G, road, main_pts, dsm, box_, models["city"])
        arch(net, G, models["city"])
        trees(data, G, road, walk, feet, main_pts, box_, models["green"])
        lamps = furniture(net, L, lg["lights"], G, road, models["furniture"])
        pickle.dump({"lamps": lamps, "pits": n, "box": box_, "road": road}, open(out / "scene.pkl", "wb"))
    (out / "models").mkdir(exist_ok=True)
    for k, m in models.items():
        raw_ = m.build(); (out / "models" / f"{k}.kn5").write_bytes(raw_); print(f"  {k}.kn5 {len(raw_) / 1e6:.1f} MB")
    print(f"{time.time() - t0:.0f} s")
