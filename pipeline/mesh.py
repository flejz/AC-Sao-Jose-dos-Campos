"""Build the track's models from the solved road network.

Usage: python pipeline/mesh.py D:/ac-sjc/data D:/ac-sjc/build/slice [land|city [X0,Z0,X1,Z1]]     (the two halves can run at the same time; the box builds only that area, for a quick look)
"""
import io
import hashlib, inspect, json, pickle, sys, time
from collections import Counter, defaultdict
from pathlib import Path

import mapbox_earcut
import numpy as np
import shapely
from PIL import Image
from scipy.spatial import Delaunay, cKDTree
from shapely import LineString, Polygon

import buildings, detail, facades, fronts, grounds, survey, heights, kn5, landmarks, network, props, pylons, roadside, skin, street
import textures as tex
from lanes import length, right, tangent
from network import width
from surface import Ground, layers, settle

TILE = 250.0
KERB = 0.14
DRAW = {"1GUIA": 350, "1CALCADA": 900, "mark_signs": 700}  # metres at which a surface or material disappears when its part does not say
NEAR = 320  # metres at which the many wall sheets of a place give way to one small picture of them all: from here on a 4K screen shows no more than its 6 pixels a metre
PAIRED = "surveyed", "farwalls", "shops"  # materials that change over there
FAR = 1500
FLAT = {"asphalt", "walk", "grass", "yard", "lot", "water", "court", "plaza", "bike", "sand", "pool", "kerb", "zebra", "red"}  # lying on the ground: these throw no shadow
IDENTITY = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
# material: texture, ambient, diffuse, specular, alpha tested, drawn on top of the road
MATERIALS = {"asphalt": ("asphalt", .32, .32, .06, 0, 0), "walk": ("walk", .3, .3, .03, 0, 0), "grass": ("grass", .3, .3, 0, 0, 0), "yard": ("yard", .3, .3, .02, 0, 0), "concrete": ("concrete", .3, .3, .04, 0, 0),
             "lot": ("lot", .31, .31, .04, 0, 0), "water": ("water", .22, .2, .7, 0, 0), "pool": ("pool", .36, .34, .7, 0, 0), "court": ("court", .3, .3, .02, 0, 0), "plaza": ("walk", .3, .3, .02, 0, 0), "bike": ("red", .32, .32, .02, 0, 0), "sand": ("sand", .31, .31, .02, 0, 0), "hedge": ("hedge", .3, .3, .01, 0, 0), "flowers": ("flowers", .32, .32, .01, 0, 0), "kerb": ("concrete", .3, .3, .03, 0, 0), "zebra": ("white", .3, .28, .05, 0, 0), "ac": ("white", .3, .3, .05, 0, 0), "roadsigns": ("roadsigns", .34, .32, .1, 1, 0), "signbacks": ("metal", .3, .3, .1, 0, 0), "railing": ("railing", .3, .3, .05, 0, 0), "boards": ("boards", .34, .32, .1, 0, 0), "decals": ("decals", .3, .3, .02, 2, 1), "brickwork": ("red", .3, .3, .02, 0, 0), "steel": ("metal", .42, .42, .25, 0, 0), "clay": ("clay", .3, .3, .02, 0, 0), "slab": ("slab", .3, .3, .02, 0, 0), "white": ("white", .34, .34, .12, 0, 1), "yellow": ("yellow", .34, .34, .12, 0, 1), "metal": ("metal", .3, .3, .25, 0, 0),
             "shed": ("shed", .32, .32, .05, 0, 0), "pole": ("pole", .3, .3, .02, 0, 0), "solid": ("white", .3, .3, 0, 0, 0), "sign_pole": ("metal", .24, .24, .1, 0, 0), "black": ("black", .3, .3, .1, 0, 0), "paint": ("paint", .32, .32, .08, 0, 0), "red": ("red", .32, .32, .03, 0, 1),
             **{k: (k, .34, .32, .06, 0, 0) for k in ("walls", "towers", "shops", "names", "green")}, "fences": ("fences", .34, .32, .02, 1, 0), "cars": ("cars", .34, .34, .25, 1, 0), "wear": ("wear", .3, .3, .02, 2, 1), "arrows": ("arrows", .34, .34, .1, 2, 1), "wires": ("wires", .3, .3, 0, 2, 0),
             **{f"sig_{c}_{p}": (f"sig_{c}", .12, .1, .1, 0, 0) for c in "ryg" for p in "ab"}, **{k: (k, .36, .3, 0, 1, 0) for k in ("tree_a", "tree_b", "palm", "ipe")}, "trees": ("tree_a", .36, .3, 0, 1, 0), "spray": ("tree_a", .36, .3, 0, 1, 0), "bloom": ("ipe", .36, .3, 0, 1, 0), "frond": ("palm", .36, .3, 0, 1, 0), "bark": ("pole", .3, .3, .02, 0, 0)}

MATERIALS["busline"] = ("busline", *MATERIALS["white"][1:])
SAME = {"signbacks": "metal", "sign_pole": "metal"}  # one picture, one shade: together they are one piece instead of three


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
        mats = sorted({SAME.get(k[0], k[0]) for k in self.parts} | ({"solid"} if any(k[1] == "1WALL" and k[2] for k in self.parts) else set()))
        order = {m: i for i, m in enumerate(mats)}
        root = {"type": 1, "name": self.name, "active": 1, "matrix": IDENTITY, "children": list(self.nodes)}
        serial = 0
        packed = defaultdict(list)  # every piece costs the processor a drawing call, several with shadows and mirrors: few view distances mean few pieces
        for (mat, prefix, shown, lod), parts in self.parts.items():
            mat = SAME.get(mat, mat)
            lo_, hi_ = lod if isinstance(lod, tuple) else (0, lod or DRAW.get(mat, DRAW.get(prefix, FAR)))
            split = NEAR in (lo_, hi_) and mat.startswith(PAIRED)
            if not lo_ and not split: hi_ = 250 if hi_ <= 300 else 800 if hi_ <= 1000 else 1500 if hi_ <= 1600 else hi_
            if hi_ == 800 and not split and mat.startswith(("surveyed", "slab", "walls", "shops", "towers")): hi_ = 1500  # whole buildings share one distance
            if mat.startswith("sig_"): hi_ = 450  # six lamps, each a material of its own
            if mat in FLAT and prefix == "VIS" and hi_ >= 800: hi_ = 30000  # land is seen from any distance
            if prefix == "1WALL" and shown:  # what is seen and what is hit are separate: together with the other visible parts it costs one drawing call less, and nothing hidden is drawn
                packed["solid", "1WALL", 0, (0, FAR)] += parts; prefix = "VIS"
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
            size = 1e6 if hi_ >= 30000 else TILE * 4 if mat in FLAT and prefix == "VIS" else TILE * 2 if (hi_ >= 800 or mat.startswith("sig_")) and not lo_ or NEAR in (lo_, hi_) and mat.startswith(PAIRED) else TILE  # the game measures to the middle of a piece, so every distance grows by the reach of one
            pair = NEAR in (lo_, hi_) and mat.startswith(PAIRED)
            if 0 < lo_ < 1000: lo_ += size * .7 - (40 if pair else 0)  # a little of both rather than a hole
            if hi_: hi_ += size * .7
            cell = np.floor(mid[:, [0, 2]] / size).astype(int)
            _, inv = np.unique(cell, axis=0, return_inverse=True)
            for t in np.split(np.argsort(inv.ravel(), kind="stable"), np.cumsum(np.bincount(inv.ravel()))[:-1]):
                for s in range(0, len(t), 21000):
                    tri = T[t[s:s + 21000]]
                    use, idx = np.unique(tri, return_inverse=True)
                    v = V[use]
                    c = (v.min(0) + v.max(0)) / 2
                    if pair: c[[0, 2]] = (np.floor(mid[t[0], [0, 2]] / size) + .5) * size  # both halves are measured to the same point
                    nn = N[use]
                    tan = np.cross(nn, [0, 0, 1.0]); bad = np.linalg.norm(tan, axis=1) < 1e-3; tan[bad] = [1, 0, 0]
                    tan /= np.linalg.norm(tan, axis=1)[:, None]
                    out = np.hstack([v, nn, U[use], tan]).astype("<f4")
                    top = MATERIALS[mat][5] or mat.startswith("tree")
                    root["children"].append({"type": 2, "name": f"{prefix}_{mat}_{serial}", "active": 1, "flags": (0 if MATERIALS[mat][5] or MATERIALS[mat][4] == 2 or mat in FLAT or mat.startswith(("names", "places", "sig_", "mark_signs", "farwalls", "ac")) else 1, int(shown), int(MATERIALS[mat][4] == 2)), "vertices": out.tobytes(), "indices": idx.ravel().astype("<u2").tobytes(),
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


def coarse(t):
    """Triangles that still show from 450 m: not the sides of window openings and sign boxes, a hand deep."""
    return np.min([np.linalg.norm(t[:, k] - t[:, k - 1], axis=1) for k in range(3)], 0) > .25


def far_walls(parts, heights):
    """Walls far away: every sheet of walls a sixteenth of its size on one picture, so that a whole tile is drawn in one go. heights: pixels of every sheet, as (width, height). Returns where each sheet lies on the picture, and its size."""
    place, x, y, row = {}, 0, 0, 0
    for k, (w, h) in sorted(heights.items(), key=lambda e: (-e[1][1], e[0])):
        w, h = w // 16, h // 16
        if x + w > 4096: x, y, row = 0, y + row, 0
        place[k] = (x, y, w, h); x += w; row = max(row, h)
    tall = 2 ** int(np.ceil(np.log2(max(y + row, 256)))); assert tall <= 8192, "too many wall sheets for one picture"
    for key in [k for k in parts if k[0] in place and k[2]]:
        mat, prefix, shown, lod = key; lo, hi = lod if isinstance(lod, tuple) else (0, lod or FAR)
        if lo or hi <= 300: continue
        x, y, w, h = place[mat]; v = parts.pop(key); parts[mat, prefix, shown, (0, NEAR)] += v
        parts["farwalls", "VIS", 1, (NEAR, FAR)] += [(a, n, (np.clip(uv, 0, 1) * (w, h) + (x, y)) / (4096, tall), t[coarse(a[t])]) for a, n, uv, t in v]
    return place, (4096, tall)


def corners(road, near, paths):
    """What to pave so that kerbs get a radius at the junctions `near`. The strip between two carriageways is no corner: only its tips are closed, and the `paths` of turning vehicles stay paved."""
    fill = road.buffer(5).buffer(-5).intersection(near).difference(road); wide = shapely.union_all([p for p in shapely.get_parts(fill) if p.area > 25])
    return fill.difference(wide).union(road.buffer(1.5).buffer(-1.5).union(paths).intersection(wide))


def taper(q, wide, slim):
    """Outline along q, which begins where a street of half width `wide` turns into one of half width `slim`: the kerb moves in 1 m for every 8 m of way, or faster on a short street."""
    s = length(q); L = min(8 * (wide - slim), s[-1]); t = np.unique(np.r_[s[s < L], L]); p = np.c_[np.interp(t, s, q[:, 0]), np.interp(t, s, q[:, 1])]; R = right(tangent(p)) * (wide + (slim - wide) * t / L)[:, None]
    return Polygon(np.vstack([p + R, (p - R)[::-1]])).buffer(0)


def polygons(net, turns, lanes):
    """Road area on the ground, footways beside city roads, and bridge outlines."""
    city, fast, deck = [], [], []
    around, landing = [], []
    for c in net["chains"]:
        lay = layers(net, c)
        roads = [net["ways"][w]["road"] for w, _ in c["owner"]]
        key = [(lay[i], round(width(roads[s]), 2), roads[s]["rank"] < 2) for i, s in enumerate(c["seg"])]
        a = 0
        for i in range(1, len(key) + 1):
            if i == len(key) or key[i] != key[a]:
                g = LineString(c["xz"][a:i + 1]).buffer(key[a][1] / 2, cap_style="flat", join_style="round")
                (deck if key[a][0] else fast if key[a][2] else city).append(g)
                if key[a][0] > 0: landing += [shapely.Point(c["xz"][e]) for e, there in ((a, a and not key[a - 1][0]), (i, i < len(key) and not key[i][0])) if there]
                if not key[a][0]:  # round the joint where the width changes or roads meet
                    for e in (a, i):
                        (fast if key[a][2] else city).append(shapely.Point(c["xz"][e]).buffer(key[a][1] / 2 - 0.05))
                    for q, k in ((c["xz"][a:i + 1], a - 1), (c["xz"][a:i + 1][::-1], i)):
                        if 0 <= k < len(key) and not key[k][0] and key[k][1] > key[a][1] + .6: (fast if key[a][2] else city).append(taper(q, key[k][1] / 2, key[a][1] / 2))
                a = i
    count = Counter(k for c in net["chains"] for i, k in enumerate(c["nodes"]) for _ in range(1 if i in (0, len(c["nodes"]) - 1) else 2))
    for k, n in count.items():
        if n > 2:
            around.append(shapely.Point(net["pos"][k]).buffer(16))
    loops = [LineString(t[:, :2]).buffer(3.6) for t in turns]
    loops += [LineString(l["p"][:, :2]).buffer(l["road"]["lane"] / 2 + 0.4, cap_style="flat") for l in lanes if l.get("flared") and not l["road"]["layer"]]
    over = shapely.union_all(deck).buffer(.5)
    loops += [LineString(l["p"][:, :2]).buffer(1.35, cap_style="flat").difference(over) for l in lanes if not l["connector"] and not l["road"]["layer"]]  # in sharp bends a lane swings wider than its street: no kerb under the wheels
    near = [e.buffer(9).difference(shapely.union_all([g for g in city + fast if 1 < g.distance(e) < 12]).buffer(2.6)) for e in landing]  # but not the street that passes below
    landed = shapely.union_all(deck).intersection(shapely.union_all(near))  # where a bridge meets the ground: asphalt, no kerb or grass across it
    road = shapely.union_all(city + fast + loops + [landed])
    paths = [LineString(l["p"][:, :2]).buffer(1.35, cap_style="flat") for l in lanes if l["connector"] and not l["road"]["layer"]]
    road = shapely.union_all([road, corners(road, shapely.union_all(around), shapely.union_all(paths))]).buffer(0.02).simplify(0.05)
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
    out = []; exhibits = [p[0] for _, k, t, p in (detail.load(str(data), net["region"]) or {"osm": []})["osm"] if k == "node" and t.get("historic") == "aircraft"]
    for f, far in (("osm_buildings.json", 420), ("osm_rings.json", 420), ("more_buildings.json", 200)):
        els = [e for e in json.loads((data / f).read_text(encoding="utf8"))["elements"] if len(e.get("geometry") or ()) > 3]
        x, z = network.project([q["lon"] for e in els for q in e["geometry"]], [q["lat"] for e in els for q in e["geometry"]])
        at = np.r_[0, np.cumsum([len(e["geometry"]) for e in els])]; q = np.c_[x, z]
        c = np.add.reduceat(q, at[:-1]) / np.diff(at)[:, None]
        keep = (reach.query(c)[0] < far) | (streets.query(c)[0] < 60)
        if f[:4] == "more" and exhibits: keep &= cKDTree(exhibits).query(c)[0] > 12  # an aircraft on show was traced as a house
        out += [(els[i]["id"], els[i]["tags"], q[at[i]:at[i + 1]]) for i in np.flatnonzero(keep)]
    gone = {q["id"] for q in survey.things("gone")}; out = [e for e in out if e[0] not in gone]
    for o in survey.things("canopies"):  # a canopy and the shop behind it drawn as one house: the house keeps only the shop
        C = shapely.Polygon(o["outline"]).buffer(.3)
        for j, (i, t, p) in enumerate(out):
            if np.hypot(*(p.mean(0) - o["outline"][0])) < 80 and (P := detail.polygon(p)).intersects(C): out[j] = (i, t, shapely.get_coordinates(max(shapely.get_parts(P.difference(C)), key=lambda q: q.area).exterior))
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


def drape(mat, shape, tris, tree, V, T, n, m, up=.02):
    """Lay a strip of another material on the ground, cut exactly to its outline: for things narrower than the triangles of the ground."""
    i = tree.query(shape, "intersects"); cut = shapely.intersection(tris[i], shape); part, own = shapely.get_parts(cut, return_index=True); ok = (shapely.get_type_id(part) == 3) & (shapely.area(part) > 1e-3); part, own = part[ok], i[own[ok]]
    if not len(part): return
    three, k = shapely.get_parts(shapely.constrained_delaunay_triangles(part), return_index=True); own = np.repeat(own[k], 3); q = shapely.get_coordinates(three).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    a, b, c = (V[T[own, j]] for j in range(3)); e, f, r = (b - a)[:, [0, 2]], (c - a)[:, [0, 2]], q - a[:, [0, 2]]; w = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]; u, v = (r[:, 0] * f[:, 1] - r[:, 1] * f[:, 0]) / w, (e[:, 0] * r[:, 1] - e[:, 1] * r[:, 0]) / w
    y = a[:, 1] + u * (b - a)[:, 1] + v * (c - a)[:, 1]; t = np.arange(len(q)).reshape(-1, 3); p = q.reshape(-1, 3, 2); turned = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) > 0; t[turned] = t[turned][:, ::-1]
    m.add((mat, "VIS", 1, 500), np.c_[q[:, 0], y + up, q[:, 1]], n[T[own, 0]], q / 6, t)


def ground_mesh(net, G, road, walk, turns, m, box, built, special):
    strips = [({9: "bike", 10: "pool", 12: "sand"}[k], p) for k, p in special if k > 8] + [("grass", shapely.Polygon(o["within"]).intersection(road.buffer(o["width"]))) for o in survey.things("verges")]; special = [q for q in special if q[0] < 9]
    decks, tunnels = list(spans(net, False)), list(spans(net, True))
    rims = [LineString(p).buffer(h + e, cap_style="flat") for runs, e in ((decks, 1.0), (tunnels, 0.3)) for p, _, h in runs]
    slim = road.buffer(1.6).buffer(-1.6).difference(road).buffer(.3); shapely.prepare(slim); fine = ring_points(road, .7); fine = fine[shapely.contains_xy(slim, *fine.T)]  # a thin median needs points close together, or its kerb jumps across
    edge = thin(np.vstack([ring_points(road, 2.5), fine, ring_points(walk, 5.0)] + [ring_points(r, 2.5) for r in rims]), 0.25)
    shore = thin(np.vstack([ring_points(p, 4.0 if p.area > 400 else 2.0) for _, p in special]), 1.2)
    rails = []
    for c in net["chains"]:
        R = right(tangent(c["xz"]))
        lay = np.r_[layers(net, c), 0] == 0
        w = np.array([width(net["ways"][w]["road"]) for w, _ in c["owner"]])[np.r_[c["seg"], c["seg"][-1]]]
        for f in (-0.32, 0, 0.32):
            rails.append((c["xz"] + R * (f * w)[:, None])[lay])
    rails = thin(np.vstack(rails + [t[:, :2] for t in turns]), 1.4)
    for c in net["chains"]:  # where a street meets the rim of a cut, asphalt joins asphalt and hides the edge of the road below: give it points of its own, and a wall foot beside them
        on = (np.r_[layers(net, c), 0] == 0) & (c["cut"] > 1)
        if on.any():
            p = c["xz"][on]; R = right(tangent(c["xz"]))[on]; w = np.array([width(net["ways"][k]["road"]) for k, _ in c["owner"]])[np.r_[c["seg"], c["seg"][-1]]][on] / 2
            q = np.vstack([p + R * (sg * (w + e))[:, None] for sg in (-1, 1) for e in (0, .6)]); q = q[shapely.contains_xy(road.buffer(-.3), *q.T)]; G(*q.T); steps = [G(*(q + d).T) for d in ([2, 0], [-2, 0], [0, 2], [0, -2])]
            edge = np.vstack([edge, q[np.ptp(steps, axis=0) > 2]]) if len(q) else edge
    near_edge = cKDTree(edge)
    shapely.prepare(road); shapely.prepare(walk)
    side = [np.vstack([c[:-1], c[1:]]).reshape(2, -1, 2).mean(0) for p in shapely.get_parts(road) for r in (p.exterior, *p.interiors) for c in (shapely.get_coordinates(r.segmentize(2.5)),)]; side = cKDTree(np.vstack(side))  # middle of every kerb edge: a point inside the circle over an edge would bend the kerb towards it
    rails = rails[(near_edge.query(rails)[0] > 1.3) & (side.query(rails)[0] > 1.3) & shapely.contains_xy(road, *rails.T)]
    x0, z0, x1, z1 = box
    grid = []
    for step, lo, hi in ((9, 2.5, 40), (24, 40, 260), (75, 260, 1e9)):
        g = np.stack(np.meshgrid(np.arange(x0, x1 + step, step), np.arange(z0, z1 + step, step)), -1).reshape(-1, 2) + np.random.default_rng(step).uniform(-step / 5, step / 5, (1, 2))
        d = near_edge.query(g)[0]
        grid.append(g[(d > lo) & (d <= hi)])
    grid = np.vstack(grid)
    grid = grid[~shapely.contains_xy(road, *grid.T)]
    shore = shore[(near_edge.query(shore)[0] > 1.5) & (side.query(shore)[0] > 1.3) & ~shapely.contains_xy(road, *shore.T)]; grid = grid[cKDTree(shore).query(grid)[0] > 2]
    P = np.vstack([edge, rails, grid, shore])
    D = Delaunay(P); T = D.simplices
    mid = P[T].mean(1)
    kind = np.where(shapely.contains_xy(road, *mid.T), 0, np.where(shapely.contains_xy(walk, *mid.T), 1, 2))
    kind[(kind == 2) & (cKDTree(built).query(mid)[0] < (14 if net["region"] in network.DETAILED else 8))] = 4
    if net["region"] in network.DETAILED: kind[(kind > 1) & (cKDTree(built).query(mid)[0] < 14) & (cKDTree(ring_points(road, 2.0)).query(mid)[0] < 10)] = 1  # in the centre the footway reaches the walls
    isle = [h for p in shapely.get_parts(road) for r in p.interiors for h in (shapely.Polygon(r),) if h.area > 25 and 2 * h.area / h.length > 1.5 and h.buffer(-7).area < .02 * h.area]  # between two carriageways grass grows, not paving: so on every one of 16 medians looked up in photos
    homes = shapely.STRtree(shapely.points(built)); isle = [h for h in isle if not len(homes.query(h, "contains"))]; i = shapely.STRtree(shapely.points(mid)).query(isle, predicate="contains")[1]; kind[i[np.isin(kind[i], (1, 4))]] = 2; print(f"grass on {len(isle)} medians, {sum(h.area for h in isle):.0f} m2")
    at_, p_ = shapely.STRtree(shapely.points(mid)).query([p for _, p in special], predicate="contains")[::-1]
    land = kind[at_] >= 2; kind[at_[land]] = np.array([k for k, _ in special])[p_[land]]
    y = G(P[:, 0], P[:, 1])
    gap, near_cut = G.edge.copy(), G.deep.copy()
    deck = under(P, decks, 1.05)
    low = (deck < np.inf) & (gap > 0.05) & (y > deck - 0.6)  # land may not rise through a bridge
    y[low] = deck[low] - 0.6
    a, b, c = (np.c_[P, y][T[:, k]] for k in range(3)); f = np.cross(b - a, c - a); dug = near_cut[T].any(1)
    steep = np.hypot(*f[:, :2].T) / np.maximum(np.abs(f[:, 2]), 1e-9); kind[(kind > 0) & (kind != 3) & dug & (steep > .3)] = 2  # no paving on a bank
    wall = dug & (steep > 2.2) & (np.ptp(y[T], axis=1) > 1)  # too steep for grass: a concrete wall holds the land beside a cut
    near_ = D.neighbors
    for _ in range(3): wall |= dug & (steep > 1.6) & ((wall[near_] & (near_ >= 0)).sum(1) > 1)  # no teeth of grass in it
    floor = under(mid, tunnels, 0.3)
    kind[(kind > 0) & (floor < np.inf) & (y[T].mean(1) - np.where(floor < np.inf, floor, 0) < COVER)] = 3
    kind[wall & (kind != 3)] = 11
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
    ok = (kind > 0) & (kind != 3) & (kind != 11); tris = shapely.polygons(P[T[ok]]); tree_ = shapely.STRtree(tris)
    q = up[T[kind == 11]]; f = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]); f *= np.where(f[:, 1:2] < 0, -1, 1); f /= np.maximum(np.linalg.norm(f, axis=1), 1e-9)[:, None]; s = np.c_[-f[:, 2], f[:, 0]]; s /= np.maximum(np.hypot(*s.T), 1e-9)[:, None]
    if len(q): m.add(("concrete", "1WALL", 1, 0), q.reshape(-1, 3), np.repeat(f, 3, 0), np.c_[(q[:, :, [0, 2]] * s[:, None]).sum(2).ravel() / 3, -q[:, :, 1].ravel() / 3], np.arange(len(q) * 3).reshape(-1, 3)); print(f"walls beside cuts: {np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1).sum() / 2:.0f} m2")
    for mat, p in strips: drape(mat, p.difference(road), tris, tree_, up, T[ok], n, m)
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
    looks = {o["name"]: o for o in survey.things("bridges")}; n_t = shut = 0; ends = Counter(n for c in net["chains"] for n in set(c["nodes"]))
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
        look = next((looks[n] for n in {net["ways"][c["owner"][j][0]]["road"]["name"] for j in c["seg"][a:b]} if n in looks), {}); red, stone = look.get("girder"), look.get("stone", "concrete"); in_, deep = (1.3, 2.1) if red else (-.35, 1.1)  # a painted girder stands back under the slab
        strip(m, (stone, "VIS", 1, 0), at(w - in_, -deep), at(in_ - w, -deep), s)
        others = shapely.union_all([o for r, o in enumerate(outlines) if r != q and runs[r][0] is not c] or [Polygon()])
        for sg in (-1, 1):
            edge_ = -.45 if red else -1.1; strip(m, (stone, "VIS", 1, 0), *((at(sg * (w + .35), edge_), at(sg * (w + .35), 0))[::sg]), s)
            if red: strip(m, ("brickwork", "VIS", 1, 0), *((at(sg * (w - in_), -deep), at(sg * (w - in_), edge_))[::sg]), s); strip(m, (stone, "VIS", 1, 0), *((at(sg * (w - in_), edge_), at(sg * (w + .35), edge_))[::sg]), s)
            line = p + R * (sg * (w - .1))[:, None]
            free = ~(shapely.contains_xy(others, *line.T) | (shapely.contains_xy(road, *line.T) & (np.abs(G(line[:, 0], line[:, 1]) - y) < 1.5)))
            ok = free[:-1] & free[1:]
            for lo, hi in _runs(ok):
                sl = slice(lo, hi + 1)
                A, B, C, D = (at(sg * (w + o), h)[sl] for o, h in ((0, 0), (0, .9), (.35, .9), (.35, 0)))
                if look.get("rail") == "bars":  # a low kerb that cars hit, and a railing one sees through
                    A, B, C, D = (at(sg * (w + o), h)[sl] for o, h in ((0, 0), (0, .45), (.35, .45), (.35, 0))); E = at(sg * (w + .2), 0)[sl]; K = buildings.Batch(m); g = np.arange(s[sl][0], s[sl][-1], 2.0); line3 = lambda h: np.c_[E[:, 0], E[:, 1] + h, E[:, 2]]
                    for h, r in ((1.15, .035), (.95, .015), (.75, .015), (.55, .015)): street.pipe(K, ("railing", "VIS", 1, 350), line3(h), r, 4)
                    for t in g: o = np.array([np.interp(t, s[sl], E[:, k]) for k in range(3)]); buildings.from_box(K, o[[0, 2]], R[min(np.searchsorted(s, t), len(R) - 1)], .035, .035, o[1] + .2, o[1] + 1.17, 350, "railing")
                    K.flush()
                strip(m, (stone, "1WALL", 1, 0), *((A, B)[::-sg]), s[sl]); strip(m, (stone, "VIS", 1, 0), *((B, C)[::-sg]), s[sl]); strip(m, ("railing" if look.get("rail") == "painted" else stone, "VIS", 1, 0), *((C, D)[::-sg]), s[sl])
            for o in look.get("boards", []):  # the name of the viaduct on its girder, over the road below
                i = int(np.argmin(np.hypot(*(p - [o["x"], o["z"]]).T))); n = R[i] * sg; t = np.radians(o["heading"])
                if n @ (np.sin(t), -np.cos(t)) > -.3 or np.hypot(*(p[i] - [o["x"], o["z"]])) > 6: continue
                u = roadside.board_place(o["lines"]); K = buildings.Batch(m); street.face(K, ("boards", "VIS", 1, 400), p[i] + n * (w[i] - in_ + .06), y[i] - 1.95, y[i] - .55, np.array([n[1], -n[0]]), 1.4, -n, u, 0, False); K.flush()
        for e, last in ((0, a == 0), (-1, b == len(c["xz"]) - 1)):
            if last and ends[c["nodes"][e]] == 1: box(m, (stone, "1WALL", 1, 0), p[e], tangent(p)[e], .2, w[e] + .35, y[e] - 1.1, y[e] + .9); shut += 1  # the map stops on this bridge: a wall, or a car drives off into the air
        for t in np.arange(12, s[-1] - 8, 24):  # columns, where they do not stand on a road
            i = int(np.searchsorted(s, t))
            g = float(G(p[i, 0], p[i, 1])[0])
            foot = shapely.Point(p[i]).buffer(1.2)
            crossed = any(o.intersects(foot) for r, o in enumerate(outlines) if runs[r][0] is not c)  # a tunnel or lower bridge
            if y[i] - g > 3 and not crossed and not road.intersects(foot):
                flare = look.get("piers") == "flared" and y[i] - g > 4.5; neck = y[i] - (3.4 if flare else 1.1); half = min(w[i] * .6, 3) * (.6 if flare else 1); box(m, (stone, "1WALL", 1, 0), p[i], tangent(p)[i], 0.9 if flare else .7, half, g - 1, neck)
                if flare:  # a head that spreads to both edges of the deck
                    d = tangent(p)[i]; C = lambda e, o, h: np.array([[p[i, 0] + d[0] * e - d[1] * o, h, p[i, 1] + d[1] * e + d[0] * o]]); t_ = [np.array([v]) for v in ((0, 0), (1, 0), (1, .6), (0, .6))]; top_ = y[i] - 1.1; W = w[i] - .3
                    for g_ in (1, -1): m.quads((stone, "VIS", 1, 0), C(.9 * g_, -half * g_, neck), C(.9 * g_, half * g_, neck), C(.9 * g_, W * g_, top_), C(.9 * g_, -W * g_, top_), t_, np.array([[d[0] * g_, 0, d[1] * g_]])); m.quads((stone, "VIS", 1, 0), C(.9 * g_, half * g_, neck), C(-.9 * g_, half * g_, neck), C(-.9 * g_, W * g_, top_), C(.9 * g_, W * g_, top_), t_, np.array([[-d[1] * g_ * .6, -.8, d[0] * g_ * .6]]))
    print(f"bridges: {len(runs) - n_t}, tunnels: {n_t}, closed where the map ends: {shut}")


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
    """Lines of the lanes. real: the mapped zebra crossings; without them one is drawn at every traffic light."""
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
            line(-w, .06 if not fast else .075, "white", (4, 8) if fast else (2, 4)); k, r = 0, l
            while r["right"] is not None: k, r = k + 1, L[r["right"]]
            if (paint := (*l["road"].get("bus", ()), *[""] * 9)[k]): line(-w + .2, .07, "busline", None if paint == "solid" else (2, 4))  # bus lanes: blue beside the white, in one piece where only buses may drive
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
            back = min([0] + [v - 3.4 for c, e, _ in real if abs(e @ d) > .7 and abs((c - q[:2]) @ r) < 12 and -12 < (v := (c - q[:2]) @ d) < 3.4])  # the line stays 1.6 m before a zebra
            bar(back - .4, back, 0, w)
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
        m.quads(("pole", "1WALL", 1, 9000), A[:-1], B[:-1], B[1:], A[1:], [np.c_[o, v][:-1], np.c_[o + 1, v][:-1], np.c_[o + 1, v][1:], np.c_[o, v][1:]], n)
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
            m.quads(("clay", "VIS", 1, 4000), *(q_[None] for q_ in (A + c[i], A + c[i - 1], B + c[i - 1], B + c[i])), [x[None] for x in uv], ((c[i] + c[i - 1]) / np.linalg.norm(c[i] + c[i - 1]))[None])
    print(f"arch: {len(decks)} decks, {len(stays)} stays, lowest stay over a lane {low:.1f} m")
    return low


def divider(net, G, road, m):
    """Concrete divider of the motorway with its tall steel mesh, as in the photos of the Dutra."""
    shapely.prepare(road)
    wall, lines = 0.0, []
    for c in net["chains"]:
        lay = layers(net, c); r0 = [net["ways"][w]["road"] for w, _ in c["owner"]]
        ok = np.array([r0[j]["kind"] == "motorway" and not r0[j]["link"] for j in c["seg"]]) & (lay == 0)
        w = np.array([width(r0[j]) / 2 for j in c["seg"]]); R = right(tangent(c["xz"])); s = length(c["xz"])
        for lo, hi in _runs(ok):
            q = c["xz"][lo:hi + 1] - R[lo:hi + 1] * (np.r_[w[lo:hi], w[hi - 1]] + .45)[:, None]
            free = ~shapely.contains_xy(road, *q.T) & ~shapely.contains_xy(road, *(q - R[lo:hi + 1] * .5).T); free[:-1] &= ~shapely.intersects(road, shapely.linestrings(np.stack([q[:-1], q[1:]], 1)))
            y = G(q[:, 0], q[:, 1])
            for a, b in _runs(free[:-1] & free[1:]):
                A, B = q[a:b + 1], q[a:b + 1] - R[lo + a:lo + b + 1] * .4
                v = lambda P, h: np.c_[P[:, 0], y[a:b + 1] + h, P[:, 1]]; ss = s[lo + a:lo + b + 1]
                strip(m, ("concrete", "1WALL", 1, 0), v(A, 0), v(A, .85), ss); strip(m, ("concrete", "VIS", 1, 0), v(A, .85), v(B, .85), ss); strip(m, ("concrete", "1WALL", 1, 0), v(B, .85), v(B, 0), ss); wall += ss[-1] - ss[0]; lines.append(("mesh", 0, 2.9, LineString((A + B) / 2)))
    F = buildings.Batch(m); grounds.fence(F, G, lines); F.flush()
    print(f"motorway divider: {wall / 1000:.1f} km, guard rail: {guard_rail(net, G, road, m) / 1000:.1f} km")


RAILED = "Avenida Florestan Fernandes",  # these have a rail between their two carriageways


def guard_rail(net, G, road, m):
    """Steel rail between the motorway and the street that runs beside it, seen in the photos of the Dutra, and between the carriageways of RAILED; open where a ramp leaves or joins."""
    total = 0.0
    for c, mid in [(c, mid) for c in net["chains"] for mid in (False, True)]:
        r0 = [net["ways"][w]["road"] for w, _ in c["owner"]]; ok = np.array([(r0[j]["name"] in RAILED and r0[j]["oneway"] if mid else r0[j]["kind"] == "motorway") and not r0[j]["link"] for j in c["seg"]]) & (layers(net, c) == 0)
        w = np.array([width(r0[j]) / 2 for j in c["seg"]]); R = right(tangent(c["xz"])) * (-1 if mid else 1); s = length(c["xz"])
        for lo, hi in _runs(ok):
            if mid: kerbs(c["xz"][lo:hi + 1], R[lo:hi + 1], np.r_[w[lo:hi], w[hi - 1]], s[lo:hi + 1], G, road, m)
            if mid and c["xz"][hi, 1] < c["xz"][lo, 1]: continue  # one rail for both carriageways: it stands by the one that runs south
            r = R[lo:hi + 1]; q = c["xz"][lo:hi + 1] + r * (np.r_[w[lo:hi], w[hi - 1]] + .8)[:, None]; free = shapely.distance(shapely.points(q), road) > .5; free[:-1] &= ~shapely.intersects(road, shapely.linestrings(np.stack([q[:-1], q[1:]], 1)))
            beside = np.any([shapely.contains_xy(road, *(q + r * k).T) for k in np.arange(3, 31, 3)], 0)
            for a, b in _runs((free & beside)[:-1] & (free & beside)[1:]):
                p, n, t = q[a:b + 1], r[a:b + 1], s[lo + a:lo + b + 1]
                if t[-1] - t[0] < 16: continue
                y = G(*p.T); v = lambda off, h: np.c_[p[:, 0] + n[:, 0] * off, y + h, p[:, 1] + n[:, 1] * off]
                for o, h, o2, h2 in ((0, .78, -.07, .70), (-.07, .70, 0, .62), (0, .62, -.07, .54), (-.07, .54, 0, .46)): strip(m, ("sign_pole", "1WALL", 1, 0), v(o2, h2), v(o, h), t); strip(m, ("sign_pole", "VIS", 1, 0), v(o + .01, h), v(o2 + .01, h2), t)
                B = buildings.Batch(m); at = np.arange(t[0] + .5, t[-1], 4.0); x, z, g = (np.interp(at, t, k) for k in (p[:, 0], p[:, 1], y))
                for i in range(len(at)): buildings.from_box(B, np.array([x[i], z[i]]) + n[0] * .1, n[0], .07, .05, g[i] - .3, g[i] + .76, 200, "sign_pole")
                B.flush(); total += t[-1] - t[0]
    return total


def kerbs(p, r, w, t, G, road, m):
    """White kerbs along both edges of a fast road that has no footway; open where another road joins."""
    for g in (1, -1):
        e = p + r * (g * w)[:, None]; n = r * g; free = shapely.distance(shapely.points(e + n * .6), road) > .3
        for a, b in _runs(free[:-1] & free[1:]):
            k = slice(a, b + 1); y = G(*(e[k] - n[k] * .2).T); v = lambda off, h: np.c_[e[k, 0] + n[k, 0] * off, y + h, e[k, 1] + n[k, 1] * off]; L = (v(0, -.1), v(.02, .15), v(.2, .15), v(.22, -.2))
            for i, j in zip(L, L[1:]): strip(m, ("kerb", "1GUIA", 1, 350), *((i, j) if g < 0 else (j, i)), t[k])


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
    TEXTURES = {**tex.make(), **facades.make()}
    settle(net)
    G = Ground(net)
    xz = np.vstack([c["xz"] for c in net["chains"]])
    box_ = (*(xz.min(0) - 500), *(xz.max(0) + 500))
    stamp = hashlib.md5(b"".join(["".join(map(inspect.getsource, (polygons, corners, settle))).encode(), (out / "heights.pkl").read_bytes(), (out / "lanes.pkl").read_bytes()])).hexdigest(); kept = out / "shapes.pkl"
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
    avenue = thin(np.vstack([l["p"][:, :2] for l in L if not l["connector"] and 1.9 < l["road"]["rank"] < 4.6] or [np.full((1, 2), 1e9)]), 5)
    if net["region"] in network.DETAILED: avenue = np.vstack([avenue, detail.shopping(str(data), net)])
    lots = [p for k, p in areas(data) if k == 5]; special = areas(data) + detail.areas(str(data), net["region"])
    known = survey.facts("buildings"); houses = [(n, survey.apply(t, known.get(str(n))), q) for n, t, q in footprints(data, net, main_pts)]; houses = [h for h in houses if "building" in h[1]]  # a survey can say that a mapped building is not one
    if net["region"] in network.DETAILED:
        look = [(q.mean(0), t) for _, t, q in houses if t.get("facade") not in (None, "blank")]; buildings.LOOKS[:] = [np.array([p for p, _ in look]), [t for _, t in look], np.array([int(t.get("building:levels", 2)) for _, t in look])]
    if len(sys.argv) > 4: houses = [h for h in houses if box_[0] < h[2][0, 0] < box_[2] and box_[1] < h[2][0, 1] < box_[3]]
    models = {k: Model(k) for k in {"land": ("ground", "structures"), "city": ("city", "furniture")}.get(part, ("ground", "structures", "city", "furniture"))}
    if part != "city":
        ground_mesh(net, G, road, walk, lg["turns"], models["ground"], box_, thin(np.vstack([(q[:-1] + (q[1:] - q[:-1]) * f) for _, _, q in houses for f in (0, .5)]), 3), special)
        zebras = detail.crossings(str(data), net["region"], net); markings(L, models["ground"], zebras); street.zebras(zebras, G, models["ground"])
        TEXTURES["boards.png"] = tex.png(np.asarray(roadside.board_sheet())); bridges(net, G, road, deck, models["structures"])
    n = 0 if len(sys.argv) > 4 else spawns(L, models.get("ground", Model("unused")), np.array(network.DETAILED.get(net["region"], (-1080.0, -2850.0))))
    if part != "land":
        raw = heights.Terrain.load(data, *np.meshgrid(np.arange(box_[0], box_[2], 15), np.arange(box_[1], box_[3], 15))) - heights.DATUM
        dsm = lambda x, z: raw[np.clip((z - box_[1]) / 15, 0, raw.shape[0] - 1).astype(int), np.clip((x - box_[0]) / 15, 0, raw.shape[1] - 1).astype(int)] - net["terrain"](x, z)
        city, items = models["city"], models["furniture"]
        own = {**landmarks.WHAT, **landmarks.stations.find((detail.load(str(data), net["region"]) or {"osm": []})["osm"])[0]}  # drawn by landmarks.build
        houses = buildings.real(houses, road, {e[0] for e in detail.traced(data)}, {**survey.facts("buildings"), **fronts.shopfront.survey()})
        if len(sys.argv) < 5: fronts.shopfront.warm()
        feet, info = buildings.buildings(houses, G, road, main_pts, avenue, data, dsm, own, lots, city)
        sheets, drawn = landmarks.build(info, G, main_pts, buildings.Batch(city), city, str(data), net["region"], road, box_)
        arch(net, G, city)
        street.fences(road, walk, info, lots, G, city, drawn)
        street.car_parks(lots, G, road, feet, box_, items, landmarks.Kit(None, items, G, None, {}) if net["region"] in network.DETAILED else None)
        street.road_paint(L, walk, items, net["region"] not in network.DETAILED); zebra = detail.crossings(str(data), net["region"], net); kit = landmarks.Kit(None, items, G, None, {}) if zebra else None; street.parked(L, zebra, items, kit); props.furniture(kit, str(data), net, G, road, zebra); found = roadside.build(kit, L, str(data), net, G, road, items) if kit else {}
        divider(net, G, road, items)
        pylons.build(detail.load(str(data), net["region"])["osm"] if net["region"] in network.DETAILED else [], G, road, box_, items)
        lamps = street.poles(L, road, items, detail.points(str(data), net["region"], "object--support--utility-pole"))
        sheets |= found; sheets["cars"] = street.car_sheet(); sheets |= fronts.sheets() | fronts.shopfront.sheets()
        sheets |= street.signs(L, net, buildings.named_places(data, info, main_pts, box_, own), road, items)
        for m in models.values(): fronts.shopfront.settle(m.parts)
        print(f"walls from photos on {len(fronts.shopfront._sheets)} sheets, {sum(s.height for s in fronts.shopfront._sheets) / 4096:.1f} full ones")
        fronts.shopfront.tidy(); fronts.shopfront._sheets.clear()  # 64 MB each: let go of every sheet as soon as it is packed
        shops_ = Image.open(io.BytesIO(TEXTURES["shops.png"]))
        spots, size_ = far_walls(city.parts, {**{k: i.size for k, i in sheets.items() if k.startswith("surveyed")}, "shops": shops_.size}); far_ = Image.new("RGB", size_, (150, 150, 148)); far_.paste(shops_.convert("RGB").resize(spots["shops"][2:], Image.BOX), spots["shops"][:2])
        for k in list(sheets):
            img = sheets.pop(k)
            if k in spots: img = Image.fromarray(np.asarray(img)); far_.paste(img.convert("RGB").resize(spots[k][2:], Image.BOX), spots[k][:2])
            TEXTURES[f"{k}.png"] = tex.png(np.asarray(img)); MATERIALS.setdefault(k, (k, .34, .32, .06, 0, 0))
        TEXTURES["farwalls.png"] = tex.png(np.asarray(far_)); MATERIALS["farwalls"] = ("farwalls", .322, .317, .06, 0, 0); print(f"far walls: {len(spots)} sheets on one of {size_}")
        pickle.dump({"lamps": lamps, "pits": n, "box": box_, "road": road}, open(out / "scene.pkl", "wb"))
    if "city" in models:  # 25 to 40 wall sheets to a file: one file with all of them passes 2 GB, and packing it needs several times that
        for key in [k for k in city.parts if k[0].startswith("surveyed_f") and int(k[0][10:]) >= 40]: n_ = f"city{int(key[0][10:]) // 40}"; models.setdefault(n_, Model(n_)).parts[key] = city.parts.pop(key)
        for key in [k for k in city.parts if k[0].startswith("surveyed_") and k[0][9:].isdigit()]: n_ = f"city{'abcdefghijklmnopqrst'[int(key[0][9:]) // 25]}"; models.setdefault(n_, Model(n_)).parts[key] = city.parts.pop(key)
    (out / "models").mkdir(exist_ok=True); [f.unlink() for f in (out / "models").glob("city?.kn5") if "city" in models]
    for k in list(models):
        m = models.pop(k); city = raw_ = None; raw_ = m.build(); assert len(raw_) < 1.9e9, f"{k}.kn5 would be {len(raw_) / 1e9:.1f} GB: spread its sheets over more files"; (out / "models" / f"{k}.kn5").write_bytes(raw_); print(f"  {k}.kn5 {len(raw_) / 1e6:.1f} MB")
    print(f"{time.time() - t0:.0f} s")
