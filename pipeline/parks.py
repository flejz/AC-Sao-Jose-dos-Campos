"""The two parks people walk in, dressed as on photos from Wikimedia Commons (categories Parque Santos Dumont and Parque Vicentina Aranha) and from the street:
railing and hedge towards the street, clipped hedges and brick edges beside the paths, lamps, benches, bins, flower beds, the rims of the ponds, and the things each park is known for.
Where lamps, benches and beds stand is set by rule along the mapped paths; the ponds, paths, shelters and play areas are where OpenStreetMap has them."""
import numpy as np
import shapely

import detail

DUMONT, ARANHA = 184513576, 205572154
LAMP2 = """
post = cone(.07, .045, 5.2, segs=8) | move(0, 0, 2.6) | add(cyl(.11, .5, segs=8) | move(0, 0, .25)) | add([box(.62, .035, .035, at=(s * .3, 0, 5.25), rot=(0, s * -12, 0)) for s in [-1, 1]]) | mat("green")
hoods = [revolve([(0, .2), (.1, .16), (.26, 0), (0, 0)], segs=12) | move(s * .58, 0, 5.02) for s in [-1, 1]] | mat("green")
bulbs = [sphere(.13, segs=8, rings=6) | move(s * .58, 0, 4.96) for s in [-1, 1]] | mat("white")
"""
LAMP1 = """
post = cone(.06, .045, 3.3, segs=8) | move(0, 0, 1.65) | add(cyl(.1, .6, segs=8) | move(0, 0, .3)) | mat("green")
glass = revolve([(0, 0), (.1, 0), (.19, .36), (0, .36)], segs=8) | move(0, 0, 3.3) | mat("ivory")
cap = revolve([(0, 0), (.24, 0), (.05, .16), (0, .2)], segs=8) | move(0, 0, 3.66) | mat("green")
"""
BENCH = """
slats = [box(1.7, .1, .035, at=(0, -.2 + .13 * i, .45)) for i in range(4)] | add([box(1.7, .035, .1, at=(0, .25 + .02 * i, .6 + .14 * i)) for i in range(3)]) | mat("green")
legs = [box(.1, .5, .44, at=(x, 0, .22)) for x in [-.72, .72]] | add([box(.1, .08, .55, at=(x, .3, .65)) for x in [-.72, .72]]) | mat("stone")
"""
BIN = 'can = cyl(.24, .75, segs=10) | move(0, 0, .5) | add(revolve([(0, 0), (.29, 0), (.1, .2), (0, .22)], segs=10) | move(0, 0, .88)) | mat("green")\nfoot = box(.12, .12, .2, at=(0, 0, .1)) | mat("grey")'
CLIMB = """
a = [cyl(.09, 2.6, segs=8) | move(-1.2, y, 1.3) for y in [-.8, .8]] | add(box(.14, 1.9, .14, at=(-1.2, 0, 2.55))) | mat("red")
b = [cyl(.09, 2.6, segs=8) | move(1.2, y, 1.3) for y in [-.8, .8]] | add(box(.14, 1.9, .14, at=(1.2, 0, 2.55))) | mat("blue")
c = [cyl(.1, 2.3, segs=8) | move(x, y, 1.15) for (x, y) in [(-2.1, 1.3), (2.1, -1.3)]] | mat("gold")
net = [box(2.4, .03, .03, at=(0, 0, .5 + .4 * i)) for i in range(5)] | add([box(.03, .03, 2, at=(-1 + .5 * i, 0, 1.3)) for i in range(5)]) | mat("dark")
"""
BARS = 'bars = [cyl(.04, h, segs=6) | move(1.5 * i, 0, h / 2) for (i, h) in [(-2, 2.3), (-1, 2.3), (0, 1.9), (1, 1.5), (2, 1.5)]] | add([box(1.5, .06, .06, at=(1.5 * i + .75, 0, h)) for (i, h) in [(-2, 2.25), (-1, 1.85), (0, 1.45), (1, 1.45)]]) | add([box(1.4, .07, .06, at=(x, 2.2, .7)) for x in [-2, 0, 2]]) | add([box(.07, .07, .7, at=(x + s * .6, 2.2, .35)) for (x, s) in [(-2, -1), (-2, 1), (0, -1), (0, 1), (2, -1), (2, 1)]]) | mat("red")'
ROCKS = """
rocks = [box(1.5 - .22 * i, 1.3 - .15 * i, .6, at=(.55 * sin(2.4 * i), .35 * cos(2.4 * i), .3 + .36 * i), rot=(9 * sin(i), 11 * cos(2 * i), 37 * i)) for i in range(6)] | add([box(.9, .8, .7, at=(1.5 * cos(1.1 * i), .9 * sin(1.1 * i), .3), rot=(8, 12, 40 * i)) for i in range(6)]) | mat("rose")
fall = box(.5, .05, 1.5, at=(0, -1.15, 1.0), rot=(12, 0, 0)) | add(box(.5, .9, .05, at=(0, -.55, 1.9))) | mat("paleblue")
"""
TAP = 'post = box(.35, .35, .95, at=(0, 0, .47)) | add(box(.5, .5, .1, at=(0, 0, 1.0))) | mat("stone")'
BASIN = """
wall = cyl(2.3, .5, segs=10) | cut(cyl(2.0, .6, segs=10) | move(0, 0, .2)) | move(0, 0, .25) | mat("brick")
water = cyl(2.0, .1, segs=10) | move(0, 0, .3) | mat("glass")
cup = revolve([(0, 0), (.35, 0), (.12, .3), (.12, .8), (.9, 1.05), (.9, 1.12), (0, 1.0)], segs=16) | move(0, 0, .3) | mat("stone")
"""
COLUMN = 'post = cone(.2, .13, 3.6, segs=12) | move(0, 0, 1.8) | add([box(1.5, .05, .05, at=(0, 0, 3.3))]) | mat("dark")\nglobe = sphere(.24, segs=12, rings=8) | move(0, 0, 3.85) | mat("white")'
CHIMNEY = 'shaft = cone(1.25, .9, 21, segs=24) | move(0, 0, 10.5) | add(cyl(1.5, 1.6, segs=24) | move(0, 0, .8)) | add(cyl(1.08, .9, segs=24) | move(0, 0, 21.2)) | mat("brick")\nmouth = cyl(.7, .1, segs=16) | move(0, 0, 21.68) | mat("dark")'
TOILETS = 'walls = box(7, 4.4, 2.8, at=(0, 0, 1.4)) | mat("cream")\ndoors = [box(.9, .1, 2.1, at=(x, -2.2, 1.05)) for x in [-2, 2]] | mat("green")\nroof = loft([(2.8, [(-4, -2.7), (4, -2.7), (4, 2.7), (-4, 2.7)]), (4.0, [(-2, -.1), (2, -.1), (2, .1), (-2, .1)])]) | mat("clay")'


def paths(D, park):
    """Walkways inside a park as (tags, line, ground they cover)."""
    out = []
    for _, k, t, p in D:
        if k == "way" and len(p) > 1 and t.get("highway") in ("footway", "path", "pedestrian", "service") and t.get("bridge") != "yes" and park.contains(shapely.Point(p.mean(0))): l = shapely.LineString(p); out.append((t, l, l.buffer(detail.PATH if t["highway"] != "service" else 2.4)))
    return out


def ponds(data, D, park): return [q for k, q in detail.waters(data, D) if park.intersects(q)]


def beside(ways, every, first, off, taken, near, apart):
    """Points at one side of the paths and then the other, off metres from the middle, where nothing else stands; with the direction to the path."""
    P, N = [], []
    for j, l in enumerate(ways):
        for i, s in enumerate(np.arange(first + j % 3, l.length - 2, every)):
            a, b = (np.array(l.interpolate(s + e).coords[0]) for e in (-.3, .3)); d = (b - a) / max(np.hypot(*(b - a)), 1e-6); n = np.array([-d[1], d[0]]) * (1, -1)[(i + j) % 2]; q = (a + b) / 2 + n * off
            if not shapely.contains_xy(taken, *q) and all(np.hypot(*(q - o)) > apart for o in P) and (not len(near) or np.hypot(*(near - q).T).min() > 2.2): P.append(q); N.append(n)
    return np.array(P).reshape(-1, 2), np.array(N).reshape(-1, 2)


def layout(data, D, number, road, feet):
    """Everything set by rule, the same every time: planting.py asks here too, so that no trunk stands in a bench or hedge."""
    park = next(detail.polygon(p) for i, *_, p in D if i == number); W = paths(D, park); water = shapely.union_all([q.buffer(.3) for q in ponds(data, D, park)]).buffer(-.3).difference(shapely.union_all([w[2].buffer(.3) for w in W])); ground = shapely.union_all([w[2] for w in W] + [q for k, q in detail.areas(data, "centro") if k in (detail.WALK, detail.LOT, detail.BIKE, detail.SAND) and q.intersects(park)])
    houses = shapely.union_all([f for f in feet if f.intersects(park)]); inner = park.difference(road.buffer(4)).buffer(-1); firm = shapely.union_all([ground.buffer(.35), water.buffer(.7), houses.buffer(.8)]); outside = shapely.box(*park.buffer(50).bounds).difference(inner); taken = firm.union(outside); shapely.prepare(taken)
    L = [w[1] for w in W]; out = {"park": park, "inner": inner, "water": water}; none = np.zeros((0, 2))
    out["lamps"] = beside(L, 21, 4, detail.PATH + .75, taken, none, 13); out["benches"] = beside(L, 17 if number == DUMONT else 23, 10, detail.PATH + .85, taken, out["lamps"][0], 9); out["bins"] = beside(L, 47, 15, detail.PATH + .7, taken, np.vstack([out["lamps"][0], out["benches"][0]]), 25)
    seats = shapely.union_all([shapely.Point(q).buffer(1.6) for q in np.vstack([out[k][0] for k in ("lamps", "benches", "bins")])])
    middle = lambda f: [np.mean(p, 0) for i, k, t, p in D if park.contains(shapely.Point(np.mean(p, 0))) and f(i, t)]
    if number == ARANHA: lines = [w[2].buffer(.45).exterior for w in W if w[0].get("surface") in (None, "paving_stones", "asphalt")] + [shapely.Point(c).buffer(1.6).exterior for c in middle(lambda i, t: i == 370811335)]  # the garden in front of the main pavilion and the one of the chapel
    else: lines = [shapely.Point(c).buffer(r).exterior for r, f in ((7.5, lambda i, t: "Foguete" in t.get("name", "")), (4.3, lambda i, t: t.get("shelter_type") == "picnic_shelter")) for c in middle(f)]
    out["hedges"] = shapely.union_all(lines).buffer(.3).difference(shapely.union_all([firm, seats, outside])) if lines else shapely.Polygon()
    rng = np.random.default_rng(number); b = inner.bounds; beds = []; busy = shapely.union_all([taken, seats, out["hedges"].buffer(1), *(shapely.Point(np.mean(p, 0)).buffer(10 if "aircraft" in t.values() or "Foguete" in t.get("name", "") else 5) for _, _, t, p in D if inner.contains(shapely.Point(np.mean(p, 0))) and {"leisure", "amenity", "tourism", "historic", "shelter_type"} & set(t))])
    for c in rng.uniform(b[:2], b[2:], (1500, 2)):
        d = ground.distance(shapely.Point(c))
        if not 1.5 < d < 9 or len(beds) > (34 if number == DUMONT else 26): continue
        a = np.linspace(0, 2 * np.pi, 15)[:-1]; r = rng.uniform(1.2, 3.2) * (1 + .22 * np.sin(2 * a + rng.uniform(0, 6)) + .14 * np.sin(3 * a)); w = rng.uniform(0, np.pi); q = np.c_[np.cos(a) * r * 1.7, np.sin(a) * r * .8] @ np.array([[np.cos(w), np.sin(w)], [-np.sin(w), np.cos(w)]]) + c; P = shapely.Polygon(q)
        if P.is_valid and not P.intersects(busy): beds.append(P); busy = busy.union(P.buffer(5))
    out["beds"] = beds; return out


def blocks(data, D, road, feet):
    """What no trunk may stand in."""
    out = []
    for n in (DUMONT, ARANHA):
        if any(i == n for i, *_ in D): o = layout(data, D, n, road, feet); out += [shapely.Point(q).buffer(.9) for k in ("lamps", "benches", "bins") for q in o[k][0]] + [q.buffer(.3) for q in shapely.get_parts(o["hedges"])] + list(shapely.get_parts(o["water"].buffer(.6)))
    return out


def raised(k, P, high, mat, colour=None, sink=.25, lod=260, taper=1.0, size=1.5):
    """Any outline lifted off the ground it follows: a hedge, a bed, the rim of a pond. mat: a material whose picture repeats every size metres, or "marks" with a colour. taper: how much smaller the top is than the foot."""
    for P in shapely.get_parts(shapely.segmentize(shapely.simplify(P, .06), 2.5)):
        if P.geom_type != "Polygon" or P.area < .08: continue
        P = shapely.geometry.polygon.orient(P, 1); key = (mat, "VIS", 1, lod); flat = np.array(k.colour(colour)) if colour else None
        for r in (P.exterior, *P.interiors):
            q = shapely.get_coordinates(r); a, b = q[:-1], q[1:]; m = np.array(P.centroid.coords[0]); up = lambda q: m + (q - m) * taper; L = np.hypot(*(b - a).T); ok = L > 1e-3; a, b, L = a[ok], b[ok], L[ok]; s = np.cumsum(L); d = (b - a) / L[:, None]; n = np.c_[d[:, 1], np.zeros(len(d)), -d[:, 0]]; ya, yb = k.G(*a.T), k.G(*b.T); p = lambda q, y: np.c_[q[:, 0], y, q[:, 1]]; uv = lambda u, v: np.tile(flat, (len(a), 1)) if colour else np.c_[u / size, np.full(len(a), v / size)]
            k.B.add(key, p(a, ya - sink), p(b, yb - sink), p(up(b), yb + high), p(up(a), ya + high), [uv(s - L, high + sink), uv(s, high + sink), uv(s, 0), uv(s - L, 0)], n)
        q = shapely.get_coordinates(shapely.constrained_delaunay_triangles(P)).reshape(-1, 4, 2)[:, :3]; turned = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) > 0; q[turned] = q[turned][:, ::-1]; q = m + (q.reshape(-1, 2) - m) * taper; k.m.add(key, np.c_[q[:, 0], k.G(*q.T) + high, q[:, 1]], np.tile([0, 1.0, 0], (len(q), 1)), np.tile(flat, (len(q), 1)) if colour else q / size, np.arange(len(q)).reshape(-1, 3))


def deck(k, a, b, wide, rise):
    """Planks from a to b, arched by rise, on two beams."""
    import places
    l = np.hypot(*(b - a)); d = (b - a) / l; s = np.arange(.1, l, .2); y = max(k.G(*np.array([a, b]).T)) + .3 + rise * (1 - (2 * s / l - 1) ** 2); places.boxes(k, a + np.outer(s, d), d, (.088, wide / 2), y - .05, y, "timber", lod=250)
    for side in (-1, 1): places.boxes(k, a + np.outer(s, d) + np.array([-d[1], d[0]]) * side * (wide / 2 - .15), d, (.11, .07), y - .28, y - .05, "timber", lod=250)


def build(k, data, D, road, info):
    from grounds import fence, rail
    from props import scatter
    feet = [i[0] for i in info]; tree = shapely.STRtree(feet); told = []
    for n in (DUMONT, ARANHA):
        if not any(i == n for i, *_ in D): continue
        o = layout(data, D, n, road, feet); put = lambda script, P, face, lod: scatter(k, script, np.array(P, float).reshape(-1, 2), np.array(face, float).reshape(-1, 2), k.G(*np.array(P, float).reshape(-1, 2).T), lod) if len(P) else 0
        at = lambda f: [np.mean(p, 0) for i, kind, t, p in D if o["park"].contains(shapely.Point(np.mean(p, 0))) and f(i, t)]
        made = [put(LAMP2 if n == DUMONT else LAMP1, *o["lamps"], 350), put(BENCH, *o["benches"], 200), put(BIN, *o["bins"], 160)]; raised(k, o["hedges"], .6, "hedge"); [raised(k, b.buffer(.1), .05, "marks", "timber" if n == DUMONT else "brick") or raised(k, b, .3, "hedge" if i % 3 == 2 else "flowers", taper=.72, size=.9) for i, b in enumerate(o["beds"])]
        if n == ARANHA: raised(k, shapely.union_all([w[2] for w in paths(D, o["park"])]).buffer(.13, join_style="mitre").difference(shapely.union_all([w[2] for w in paths(D, o["park"])] + [road.buffer(3)] + [f.buffer(.3) for f in feet if f.intersects(o["park"])])), .09, "marks", "brick", lod=160)
        raised(k, o["water"].buffer(.35).difference(shapely.union_all([o["water"].buffer(-.02)] + [w[2] for w in paths(D, o["park"])])), .36, "marks", "stone")
        # towards the street: a railing, and at Santos Dumont a hedge in front of it; open at the paths and gates
        line = max(shapely.get_parts(o["park"].difference(road.buffer(3.2))), key=lambda q: q.area).buffer(-.6).exterior; gates = shapely.union_all([shapely.Point(q).buffer(3.5) for q in at(lambda i, t: "entrance" in t or t.get("barrier") == "gate")] + [w[2].buffer(.8) for w in paths(D, o["park"])] + [f.buffer(.4) for f in feet if f.intersects(o["park"])]); lines = [q for q in shapely.get_parts(line.intersection(road.buffer(16)).difference(gates)) if q.length > 2]
        fence(k.B, k.G, [("park", 0, 2.0, q) for q in lines]); made.append(round(sum(q.length for q in lines)))
        if n == DUMONT:
            raised(k, shapely.union_all([q.parallel_offset(.9, "left") for q in lines]).buffer(.3).difference(shapely.union_all([gates, road.buffer(2)])), .7, "hedge")
            bridge = next(p for i, *_, p in D if i == 611669093); deck(k, bridge[0], bridge[-1], 1.8, .55)
            for i, *_, p in D:
                if i in (318459460, 318459461): deck(k, p[0], p[-1], 2.2, 0)
            pond = next(detail.polygon(p) for i, *_, p in D if i == 660020986); c = np.array(pond.centroid.coords[0]); ring = shapely.get_coordinates(pond.exterior); v = np.array([-.57, -.82]); q = ring[np.argmax((ring - c) @ v)]; put(ROCKS, [q + v * .9], [v], 300); raised(k, shapely.Point(q + v * 2.6).buffer(1.5), 1.7, "hedge", taper=.6); raised(k, shapely.Point(q + v * .9 + np.array([-v[1], v[0]]) * 2.2).buffer(.9), 1.1, "flowers", taper=.6, size=.9)
            u = np.array([-v[1], v[0]]); chord = shapely.LineString([c - u * 30, c + u * 30]).intersection(pond); e = shapely.get_coordinates(max(shapely.get_parts(chord), key=lambda s: s.length)); g = (e[1] - e[0]) / np.hypot(*(e[1] - e[0])); deck(k, e[0] - g * .7, e[1] + g * .7, 1.5, .5)
            put(BARS, at(lambda i, t: t.get("leisure") == "fitness_station"), [(0, 1)], 250); play = np.array(at(lambda i, t: t.get("leisure") == "playground")) + (-4.5, -3.5); play = play[~shapely.contains_xy(o["water"].buffer(3), *play.T)]; put(CLIMB, play, [(0, 1)] * len(play), 300)
            wc = [q for q in at(lambda i, t: t.get("amenity") == "toilets") if not len(tree.query(shapely.Point(q).buffer(4), "intersects"))]; put(TOILETS, wc, [(0, 1)] * len(wc), 500)
        else:
            put(BASIN, at(lambda i, t: t.get("amenity") == "fountain"), [(0, 1)], 300); put(COLUMN, at(lambda i, t: i == 370811335), [(0, 1)], 350); boiler = next(detail.polygon(p) for i, *_, p in D if i == 370811364); b = boiler.bounds; put(CHIMNEY, [(b[0] - 2.2, (b[1] + b[3]) / 2)], [(0, 1)], 1500)
        taps = [q for q in at(lambda i, t: t.get("amenity") == "drinking_water")]; put(TAP, taps, [(0, 1)] * len(taps), 120); told.append(f"{'Santos Dumont' if n == DUMONT else 'Vicentina Aranha'}: {made[0]} lamps, {made[1]} benches, {made[2]} bins, {made[3]} m of railing, {o['hedges'].area / .6:.0f} m of hedge, {len(o['beds'])} beds, {len(shapely.get_parts(o['water']))} ponds")
        assert made[0] > 15 and made[1] > 15 and o["beds"], "a park came out empty"
    print("parks:", *told, sep="\n  ")
