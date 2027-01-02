"""Petrol stations: canopy in the colours of the brand, pumps on their islands and a price board at the street.

Canopies are the mapped roofs at a place tagged as petrol station. Where only the yard is mapped, a canopy of usual size stands in its middle.
Colours are read from street photos of the Ipiranga, Sete Estrelas and Colinas do Vale stations; Shell and Petrobras have the same look everywhere.
"""
import re

import numpy as np
import shapely

import detail, survey

# brand: (words in its tags, fascia, stripe below it, pumps, sign)
BRANDS = {"petrobras": (r"\bbr\b|petrobras|prata|serimbura", "green", "gold", "green", ("PETROBRAS", (34, 92, 66), (255, 255, 255))),
          "shell": (r"shell", "gold", "red", "red", ("Shell", (250, 206, 40), (200, 34, 40))),
          "ipiranga": (r"ipiranga", "gold", "blue", "blue", ("Ipiranga", (24, 112, 200), (255, 255, 255))),
          "sete": (r"sete estrelas", "blue_deep", "white", "blue_deep", ("SETE ESTRELAS", (36, 66, 138), (255, 255, 255))),
          "ale": (r"alesat", "blue_deep", "red", "white", ("ALE", (206, 34, 44), (255, 255, 255))),
          "blue": (r"^$", "blue_deep", "red", "blue", ("AUTO POSTO", (36, 66, 138), (255, 255, 255))),  # repainted, the new name cannot be read
          "vale": (r"\bale\b", "red", "blue_deep", "red", ("COLINAS DO VALE", (48, 48, 50), (255, 255, 255))),
          "any": (r"", "white", "blue", "steel", ("AUTO POSTO", (238, 238, 234), (36, 66, 138)))}
SIGNS = {f"fuel_{k}": v[4] for k, v in BRANDS.items()}


def brand(t):
    words = f"{t.get('brand', '')} {t.get('name', '')}".lower(); return next(k for k, v in BRANDS.items() if re.search(v[0], words))


def find(D):
    """What is a station: {building id: brand} for mapped roofs, and [(yard, brand)] where no roof is mapped."""
    facts = survey.facts("buildings"); seen = {i for i, t in facts.items() if t.get("building") == "roof"}  # canopies that the map shows as houses
    roofs = {i: detail.polygon(p) for i, kind, t, p in D if kind == "way" and len(p) > 3 and "building" in t and (t["building"] == "roof" or t.get("amenity") == "fuel" or str(i) in seen)}; known, yards = {}, []
    for _, kind, t, p in sorted((e for e in D if e[2].get("amenity") == "fuel"), key=lambda e: brand(e[2]) == "any"):  # a named brand wins over a nameless yard
        place = detail.polygon(p) if kind == "way" and len(p) > 3 else shapely.Point(p[0]).buffer(14); hit = [i for i, P in roofs.items() if P.intersection(place).area > .3 * min(P.area, place.area) and 40 < P.area < 1500]
        for i in hit: known.setdefault(i, brand(t))
        if not hit and kind == "way" and place.area > 150: yards.append([place, brand(t)])
    for y in yards: y[1] = next((b for _, _, t, p in D if t.get("amenity") == "fuel" and (b := brand(t)) != "any" and y[0].distance(shapely.Point(p.mean(0))) < 3), y[1])  # the brand often sits on a point inside the yard
    for i, t in facts.items():  # a brand read from a photo wins over the map
        if "brand" in t and (int(i) in known or int(i) in roofs and i in seen): known[int(i)] = brand(t)
    return known, [y for y in yards if not any(roofs[i].intersects(y[0]) for i in known)]


def prices(d, x, y, C):
    """Painted cell: four fuels with their red figures on a dark board."""
    d.rectangle((x, y, x + C - 1, y + C - 1), fill=(38, 40, 44)); u = C // 4
    for r in range(4):
        d.rectangle((x + 14, y + r * u + 6, x + C - 15, y + r * u + 20), fill=(250, 206, 40)); d.rectangle((x + 14, y + r * u + 24, x + C - 15, y + r * u + u - 4), fill=(120, 20, 22))
        for q in range(3): d.rectangle((x + 52 + q * 54, y + r * u + 30, x + 84 + q * 54, y + r * u + u - 10), outline=(255, 120, 90), width=6)


def box_of(P):
    c = shapely.get_coordinates(P.minimum_rotated_rectangle.exterior)[:4]; c = np.roll(c, -1, 0) if np.hypot(*(c[1] - c[0])) < np.hypot(*(c[2] - c[1])) else c; L, W = np.hypot(*(c[1] - c[0])), np.hypot(*(c[2] - c[1])); return c.mean(0), (c[1] - c[0]) / L, L, W


def station(k, P, name, road, solid):
    """solid: what stands nearby, so that the price board gets a free spot."""
    _, face, stripe, pump, _ = BRANDS[name]; _, y = k.base(P); m, d, L, W = box_of(P); r = np.array([-d[1], d[0]]); low = y + 4.7
    k.plain(P, low + .2, low + 1.05, face, "grey"); k.plain(P.buffer(.03, join_style="mitre"), low, low + .2, stripe, False); q = shapely.get_coordinates(shapely.constrained_delaunay_triangles(P)).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    k.m.add(("marks", "VIS", 1, 0), np.c_[q[:, 0], np.full(len(q), low), q[:, 1]], np.tile([0, -1.0, 0], (len(q), 1)), np.tile(k.colour("white"), (len(q), 1)), np.arange(len(q)).reshape(-1, 3)[:, ::-1])
    n = max(1, int(round(L / 8))); rows = (0,) if W < 11 else (-W / 4, W / 4)
    for a in (np.arange(n) - (n - 1) / 2) * L / n:
        for b in rows:
            c = m + d * a + r * b
            if not P.contains(shapely.Point(c).buffer(1)) or road.distance(shapely.Point(c)) < 2.5: continue
            k.bar(c, d, 2.1, .55, y - .4, y + .16, "grey"); k.bar(c, d, .17, .17, y, low, "white")
            for s in (-1.2, 1.2): k.bar(c + d * s, d, .42, .26, y + .1, y + 1.25, "white"); k.bar(c + d * s, d, .44, .28, y + 1.25, y + 1.75, pump); k.bar(c + d * s, d, .3, .29, y + 1.05, y + 1.22, "dark")
    for c, e, o, w in k.fronts(P, 5)[:3]: h = min(.66, w * .7 / 8); k.sign(f"fuel_{name}", c + o * .06, e, o, low + .62 - h / 2, h * 8, h)
    c, e, o, w = k.fronts(P, 1)[0]; near = shapely.get_coordinates(shapely.shortest_line(shapely.Point(c), road))[-1]; u = near - c; reach = np.hypot(*u)
    if not 3 < reach < 30: return
    u /= reach; t = np.array([-u[1], u[0]])
    for side in (0, 5, -5, 9, -9):  # beside the street, clear of it and of everything that stands
        p = near - u * 1.9 + t * side; spot = shapely.Point(p).buffer(1.3)
        if road.distance(shapely.Point(p)) < 1.4 or any(s.intersects(spot) for s in solid) or P.intersects(spot): continue
        g = float(k.G(*p[:, None])[0]); k.bar(p, u, .75, .14, g - .4, g + 5.4, face)
        for s in (1, -1): k.bays(shapely.Polygon([p + t * s * .15 + u * i + t * s * j for i, j in ((-.68, 0), (.68, 0), (.68, .03), (-.68, .03))]), g + 1.3, g + 4.0, "prices", 1.36, 2.7, edges=None, lift=0); k.sign(f"fuel_{name}", p + t * s * .17, u, t * s, g + 4.5, 1.4, .3)
        return


def build(k, D, road, info, box=None):
    known, yards = find(D); tree = [q[0] for q in info]; index = shapely.STRtree(tree); near = lambda P: [tree[i] for i in index.query(P.buffer(40)) if tree[i] is not P]; n = 0
    for o in survey.things("canopies"):  # placed by hand: mesh.footprints takes them out of the building behind
        P = shapely.geometry.polygon.orient(shapely.Polygon(o["outline"]), 1)
        if box is None or shapely.box(*box).contains(P): station(k, P, o["brand"], road, near(P)); n += 1
    for P, _, _, number, _ in info:
        if number in known: station(k, P, known[number], road, near(P)); n += 1
    for Y, name in yards:
        if box is not None and not shapely.box(*box).contains(Y) or any(Y.intersects(shapely.Polygon(o["outline"])) for o in survey.things("canopies")): continue
        m, d, L, W = box_of(Y); r = np.array([-d[1], d[0]]); free = Y.difference(shapely.union_all([road.buffer(2.5), *(q.buffer(1) for q in near(Y))]))
        for a, b in ((8, 5), (6, 4), (4.5, 3)):  # half sizes, the largest that fits
            spots = [(np.hypot(i, j), m + d * i + r * j) for i in np.arange(-L / 2, L / 2, 1.5) for j in np.arange(-W / 2, W / 2, 1.5)]; fits = [(s, c) for s, c in spots if free.contains(Q := shapely.Polygon([c + d * i * a + r * j * b for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]))]
            if fits: c = min(fits, key=lambda f: f[0])[1]; station(k, shapely.geometry.polygon.orient(shapely.Polygon([c + d * i * a + r * j * b for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]), 1), name, road, near(Y)); n += 1; break
    return n


if __name__ == "__main__":
    sq = lambda x, z, a: np.array([[x, z], [x + a, z], [x + a, z + a], [x, z + a], [x, z]], float)
    D = [(1, "way", {"building": "roof"}, sq(0, 0, 12)), (2, "node", {"amenity": "fuel", "brand": "Shell"}, np.array([[5.0, 5]])), (3, "way", {"amenity": "fuel"}, sq(-4, -4, 24)), (4, "way", {"amenity": "fuel", "name": "Posto BR"}, sq(100, 0, 30)), (5, "way", {"building": "roof"}, sq(200, 0, 12))]
    known, yards = find(D); assert known == {1: "shell"} and [b for _, b in yards] == ["petrobras"], (known, yards); assert brand({"name": "Brasil"}) == "any"; print("ok")
