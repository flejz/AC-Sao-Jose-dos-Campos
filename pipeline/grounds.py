"""Things mapped on open ground, put where OpenStreetMap has them: walls and fences, what stands in the parks, playgrounds, phone masts and water towers."""
import numpy as np
import shapely

import detail, places, survey
from facades import FENCES

E = 1 / 4096


def barriers(D, road, keep=None):
    """Mapped walls and fences as (kind, line), with openings at gates and wherever a street or path goes through, and never on the road. kind: wall, fence or park."""
    line = lambda p: shapely.LineString(p); parks = shapely.union_all([detail.polygon(p) for _, k, t, p in D if k == "way" and t.get("leisure") == "park" and len(p) > 3]).buffer(6)
    gates = [shapely.Point(p[0]).buffer(1.9 if t["barrier"] == "gate" else 2.6) for _, k, t, p in D if k == "node" and t.get("barrier") in ("gate", "lift_gate", "entrance")] + [line(p).buffer(.6, cap_style="flat") for _, k, t, p in D if k == "way" and t.get("barrier") == "gate" and len(p) > 1]
    ways = [line(p).buffer(1.3 if t["highway"] in ("footway", "path", "steps", "cycleway") else 2.8) for _, k, t, p in D if k == "way" and len(p) > 1 and t.get("highway") and t.get("footway") != "sidewalk"]; free = shapely.union_all([road.buffer(.9), *gates, *ways]); out = []
    for i, k, t, p in D:
        if k != "way" or t.get("barrier") not in ("wall", "fence") or len(p) < 2: continue
        l = line(p); kind = "wall" if t["barrier"] == "wall" else "park" if parks.intersection(l).length > .6 * l.length else "fence"
        try: high = float(t.get("height", ""))
        except ValueError: high = {"wall": 2.6, "fence": 2.3, "park": 2.1}[kind]
        out += [(kind, i, min(high, 4), q) for q in shapely.get_parts(l.difference(free)) if q.length > .8]
    return out


def fence(B, G, lines):
    """Upright pieces of up to 6 m from the sheet of front walls, seen and solid from both sides."""
    A, C, cell, high = [], [], [], []
    for kind, i, h, l in lines:
        q = shapely.get_coordinates(shapely.segmentize(l.simplify(.15), 6.0)); n = len(q) - 1; c = (4, 3) if kind == "park" else (1, 3) if kind == "mesh" else (4 + i % 2, 3) if kind == "fence" else ((7, 3), (0, 0), (6, 0), (2, 0), (7, 0))[i % 5]
        A.append(q[:-1]); C.append(q[1:]); cell += [c] * n; high += [h] * n
    if not A: return 0
    A, C, cell, high = np.vstack(A), np.vstack(C), np.array(cell, float), np.array(high); w = np.hypot(*(C - A).T); ok = w > .1; A, C, cell, high, w = A[ok], C[ok], cell[ok], high[ok], w[ok]; d = (C - A) / w[:, None]; y0, y1 = G(*A.T), G(*C.T); n = np.c_[d[:, 1], np.zeros(len(d)), -d[:, 0]]
    u0 = cell[:, 0] / FENCES[0] + E; u1 = (cell[:, 0] + np.minimum(1, w / 6)) / FENCES[0] - E; v1 = (cell[:, 1] + 1) / FENCES[1] - 2 * E; v0 = cell[:, 1] / FENCES[1] + 2 * E; p = lambda q, y: np.c_[q[:, 0], y, q[:, 1]]
    for pre, s in (("1WALL", 1), ("VIS", -1)): B.add(("fences", pre, 1, 250), p(A, y0 - .3), p(C, y1 - .3), p(C, y1 + high), p(A, y0 + high), [np.c_[u0, v1], np.c_[u1, v1], np.c_[u1, v0], np.c_[u0, v0]], n * s)
    return w.sum()


# x ahead, y to the left, z up; the colours are those of landmarks.COLOURS
# The colours and shapes of the exhibits are read from photos on Wikimedia Commons (categories Parque Santos Dumont, Embraer EMB 110, 14-bis replica, Jardim Japonês).
BANDEIRANTE = """
hull = revolve([(0, .4), (.3, .42), (.6, 1.0), (.78, 1.9), (.86, 2.8), (.88, 9.2), (.7, 11.2), (.4, 13.2), (.14, 14.4), (0, 14.5)], segs=24) | rot(0, -90, 0) | move(7.2, 0, 2.0) | mat("white")
tip = revolve([(0, 0), (.2, .06), (.36, .3), (.44, .62), (0, .63)], segs=16) | rot(0, -90, 0) | move(7.2, 0, 2.0) | mat("dark")
band = [box(9.4, .03, .34, at=(.9, s * .87, 1.98)) for s in [-1, 1]] | mat("blue_deep")
line = [box(9.9, .035, .07, at=(.7, s * .865, 1.74)) for s in [-1, 1]] | mat("gold")
panes = [cyl(.2, .03, segs=12, axis="y") | move(x, s * .86, 2.28) for (x, s) in [(3.50, -1), (3.50, 1), (2.55, -1), (2.55, 1), (1.60, -1), (1.60, 1), (0.65, -1), (0.65, 1), (-0.30, -1), (-0.30, 1), (-1.25, -1), (-1.25, 1)]] | add(box(1.0, 1.24, .34, at=(4.75, 0, 2.62), rot=(0, 24, 0))) | mat("glass")
cab = loft([(2.5, [(4.0, -.72), (5.5, -.55), (5.5, .55), (4.0, .72)]), (2.98, [(3.7, -.5), (4.75, -.42), (4.75, .42), (3.7, .5)])]) | mat("white")
wing = extrude2d([(1.5, 0), (.75, 7.65), (-.6, 7.65), (-.85, 0)], -.11, .11) | rot(4, 0, 0) | move(.6, 0, 1.5) | add(extrude2d([(1.5, 0), (-.85, 0), (-.6, -7.65), (.75, -7.65)], -.11, .11) | rot(-4, 0, 0) | move(.6, 0, 1.5)) | mat("white")
pods = [revolve([(0, 0), (.3, .15), (.42, .8), (.4, 2.4), (.12, 3.6), (0, 3.65)], segs=12) | rot(0, -90, 0) | move(3.1, s * 2.4, 1.78) for s in [-1, 1]] | mat("white")
caps = [box(2.4, .56, .2, at=(1.7, s * 2.4, 2.12)) for s in [-1, 1]] | mat("blue_deep")
props = [box(.06, .16, 2.3, at=(3.2, s * 2.4, 1.78), rot=(a, 0, 0)) for (s, a) in [(-1, 0), (-1, 60), (-1, 120), (1, 0), (1, 60), (1, 120)]] | add([cyl(.14, .4, segs=8, axis="x") | move(3.25, s * 2.4, 1.78) for s in [-1, 1]]) | mat("dark")
fin = extrude2d([(-4.6, 2.5), (-5.8, 4.9), (-7.1, 4.9), (-7.1, 2.1)], -.09, .09) | rot(90, 0, 0) | mat("white")
mark = extrude2d([(-4.95, 3.1), (-5.35, 3.9), (-7.11, 3.9), (-7.11, 3.1)], -.1, .1) | rot(90, 0, 0) | mat("blue_deep")
tail = extrude2d([(-5.5, 0), (-6.1, 3.0), (-7.1, 3.0), (-7.2, 0), (-7.1, -3.0), (-6.1, -3.0)], -.07, .07) | move(0, 0, 2.3) | mat("white")
legs = [box(.16, .16, 1.3, at=(x, y, .65)) for (x, y) in [(5.2, 0), (.5, 2.4), (.5, -2.4)]] | mat("grey")
tyres = [cyl(.34, .24, segs=12, axis="y") | move(x, y, .34) for (x, y) in [(5.2, 0), (.5, 2.55), (.5, -2.55)]] | mat("dark")
"""
SONDA = """
foot = cyl(.3, .7, segs=10) | move(0, 0, .35) | mat("dark")
body = cyl(.5, 5.4, segs=20) | move(0, 0, 3.3) | add(revolve([(0, 0), (.5, 0), (.3, .8), (0, .8)], segs=20) | move(0, 0, 6.0)) | add(cyl(.28, 2.9, segs=16) | move(0, 0, 8.2)) | mat("ivory")
skirt = [extrude2d([(.4, .7), (.95, .7), (.95, 1.5), (.45, 2.1)], -.25, .25) | rot(90, 0, 0) | rot(0, 0, a) for a in [0, 90, 180, 270]] | add([extrude2d([(.25, 6.3), (.8, 6.3), (.3, 7.2)], -.03, .03) | rot(90, 0, 0) | rot(0, 0, a) for a in [45, 135, 225, 315]]) | mat("ivory")
check = cyl(.51, .16, segs=20) | move(0, 0, 5.85) | add(box(.06, 1.03, 3.4, at=(.2, 0, 3.8))) | mat("red")
flag = box(1.01, .34, .36, at=(0, 0, 3.1)) | mat("green")
letters = [box(1.01, .12, .16, at=(0, 0, 3.75 + .3 * i)) for i in range(5)] | mat("dark")
nose = revolve([(0, 0), (.28, 0), (.2, .7), (.08, 1.15), (0, 1.25)], segs=16) | move(0, 0, 9.65) | mat("gold")
small = [cyl(.2, 4.6, segs=12) | move(x, y, 2.9) for (x, y) in [(3.4, 1.0), (1.6, -3.6)]] | mat("white")
bands = [cyl(.205, .5, segs=12) | move(x, y, 5.0) for (x, y) in [(3.4, 1.0), (1.6, -3.6)]] | add([box(.9, .04, .7, at=(x, y, 1.0)) for (x, y) in [(3.4, 1.0), (1.6, -3.6)]]) | add([box(.04, .9, .7, at=(x, y, 1.0)) for (x, y) in [(3.4, 1.0), (1.6, -3.6)]]) | mat("red")
tips = [revolve([(0, 0), (.2, 0), (.1, .7), (0, 1.1)], segs=12) | move(x, y, 5.2) for (x, y) in [(3.4, 1.0), (1.6, -3.6)]] | mat("white")
posts = [cyl(.08, .7, segs=8) | move(x, y, .3) for (x, y) in [(3.4, 1.0), (1.6, -3.6)]] | mat("dark")
"""
# the 14-Bis of brushed steel rides on two crossed concrete arches
BIS = """
planes = [box(1.9, 5.7, .05, at=(0, s * 2.9, z), rot=(s * 9, 0, 0)) for (s, z) in [(-1, 3.5), (-1, 5.0), (1, 3.5), (1, 5.0)]] | mat("steel")
cells = [box(1.9, .03, 1.5, at=(0, y, 3.8 + .155 * abs(y))) for y in [-5.6, -3.8, -2.1, 2.1, 3.8, 5.6]] | mat("steel")
spine = box(5.6, .6, .6, at=(3.8, 0, 3.9)) | mat("steel")
front = [box(1.5, 2.6, .04, at=(7.2, 0, z)) for z in [3.4, 4.6]] | add([box(1.5, .04, 1.2, at=(7.2, y, 4.0)) for y in [-1.3, 0, 1.3]]) | mat("steel")
basket = [box(.05, .05, 2.2, at=(x, y, 4.1)) for (x, y) in [(-.5, -.4), (-.5, .4), (.5, -.4), (.5, .4)]] | add(box(.1, 2.2, .2, at=(-1.2, 0, 4.1), rot=(30, 0, 0))) | mat("grey")
arch1 = [box(1.02, .9 - .45 * abs(i) / 5, .3, at=(.85 * i, 0, 2.75 - .1 * i * i), rot=(0, 13 * i, 0)) for i in range(-4, 5)] | mat("stone")
arch2 = [box(.8 - .06 * abs(i), 1.06, .3, at=(0, .92 * i, .35 + .1 * i * i), rot=(13 * i, 0, 0)) for i in range(-4, 5)] | mat("stone")
prop = cyl(.14, 1.6, segs=8) | move(0, 0, 2.2) | mat("dark")
"""
TORII = """
posts = [cyl(.13, 3.3, segs=12) | rot(0, s * 2, 0) | move(s * 1.3, 0, 1.65) for s in [-1, 1]] | add(box(3.5, .16, .26, at=(0, 0, 2.65))) | add(box(3.9, .2, .2, at=(0, 0, 3.35))) | mat("red")
cap = box(2.5, .42, .14, at=(0, 0, 3.55)) | add([box(1.1, .42, .14, at=(s * 1.65, 0, 3.63), rot=(0, s * -9, 0)) for s in [-1, 1]]) | add([cyl(.17, .25, segs=12) | move(s * 1.27, 0, 3.12) for s in [-1, 1]]) | add([box(.4, .4, .14, at=(s * 1.34, 0, .07)) for s in [-1, 1]]) | mat("dark")
plate = box(.3, .24, .62, at=(0, 0, 3.0)) | mat("timber")
"""
LANTERN = 'stone = cyl(.14, .8, segs=8) | move(0, 0, .4) | add(box(.5, .5, .14, at=(0, 0, .85))) | add(box(.34, .34, .34, at=(0, 0, 1.08))) | add(loft([(1.24, [(-.42, -.42), (.42, -.42), (.42, .42), (-.42, .42)]), (1.46, [(-.12, -.12), (.12, -.12), (.12, .12), (-.12, .12)])])) | add(sphere(.1, segs=8, rings=6) | move(0, 0, 1.54)) | mat("grey")'
SEESAW = """
beams = [box(3.2, .16, .1, at=(0, y, .55), rot=(0, a, 0)) for (y, a) in [(-.7, 14), (.7, -14)]] | mat("yellow")
feet = [box(.1, .1, .6, at=(x, y, .3)) for (x, y) in [(-.12, -.7), (.12, -.7), (-.12, .7), (.12, .7)]] | add(box(.1, 1.8, .08, at=(0, 0, .5))) | mat("blue")
"""
TABLE = """
posts = [box(.14, .14, 2.3, at=(x, y, 1.15)) for (x, y) in [(-1.5, -1.5), (-1.5, 1.5), (1.5, -1.5), (1.5, 1.5)]] | mat("timber")
roof = loft([(2.25, [(-2.2, -2.2), (2.2, -2.2), (2.2, 2.2), (-2.2, 2.2)]), (3.35, [(-.1, -.1), (.1, -.1), (.1, .1), (-.1, .1)])]) | mat("clay")
table = box(1.5, .75, .08, at=(0, 0, .74)) | add(box(.3, .5, .7, at=(0, 0, .35))) | add([box(1.5, .3, .08, at=(0, y, .44)) for y in [-.72, .72]]) | add([box(.2, .25, .4, at=(0, y, .2)) for y in [-.72, .72]]) | mat("grey")
"""
SWINGS = """
frame = [box(.09, .09, 2.5, at=(x, s * .55, 1.17), rot=(s * 26, 0, 0)) for (x, s) in [(-1.9, -1), (-1.9, 1), (1.9, -1), (1.9, 1)]] | add(box(4, .1, .1, at=(0, 0, 2.3))) | mat("blue")
ropes = [box(.02, .02, 1.75, at=(x, 0, 1.4)) for x in [-1.25, -.75, .75, 1.25]] | mat("dark")
seats = [box(.5, .22, .04, at=(x, 0, .52)) for x in [-1, 1]] | mat("yellow")
"""
SLIDE = """
tower = [box(.1, .1, 2.4, at=(x, y, 1.2)) for (x, y) in [(-.55, -.55), (-.55, .55), (.55, -.55), (.55, .55)]] | mat("red")
deck = box(1.2, 1.2, .08, at=(0, 0, 1.3)) | add([box(.5, .05, .05, at=(0, -.62 - .28 * (1.2 - z), z)) for z in [.25, .5, .75, 1.0]]) | mat("yellow")
roof = loft([(2.4, [(-.85, -.85), (.85, -.85), (.85, .85), (-.85, .85)]), (3.1, [(-.05, -.05), (.05, -.05), (.05, .05), (-.05, .05)])]) | mat("green")
chute = box(.55, 2.7, .05, at=(0, 1.75, .74), rot=(-27, 0, 0)) | add([box(.04, 2.7, .22, at=(x, 1.75, .82), rot=(-27, 0, 0)) for x in [-.28, .28]]) | mat("yellow")
"""
BUST = 'base = box(.7, .7, 1.5, at=(0, 0, .75)) | add(box(.85, .85, .12, at=(0, 0, .06))) | mat("stone")\nbust = sphere(.17, segs=12, rings=8) | move(0, 0, 2.05) | add(loft([(1.5, [(-.28, -.16), (.28, -.16), (.28, .16), (-.28, .16)]), (1.9, [(-.09, -.09), (.09, -.09), (.09, .09), (-.09, .09)])])) | mat("dark")'


def picket(k, c, half, turn):
    """Green picket fence, a metre high, around an exhibit that points the way put() turns it."""
    x = np.array([-np.cos(turn), np.sin(turn)]); z = np.array([np.sin(turn), np.cos(turn)]); q = [c + x * half[0] * i + z * half[1] * j for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for a, b in zip(q, q[1:] + q[:1]):
        l = np.hypot(*(b - a)); d = (b - a) / l; P = a + np.outer(np.arange(0, l, .22), d); y = k.G(*P.T); places.boxes(k, P, d, (.035, .012), y, y + 1.05, "green", lod=120); M = a + np.outer(np.arange(1, l, 2), d); y = k.G(*M.T); places.boxes(k, M, d, (1.0, .02), y + .78, y + .84, "green", lod=200); places.boxes(k, M, d, (1.0, .02), y + .2, y + .26, "green", lod=200)


def rail(k, line):
    """Red rail with round-topped posts."""
    P = shapely.get_coordinates(line.segmentize(2.4))[:-1]; b = np.roll(P, -1, 0); L = np.hypot(*(b - P).T); d = (b - P) / L[:, None]; y = k.G(*P.T); places.boxes(k, P, d, (.07, .07), y - .2, y + .95, "red", lod=250); m = (P + b) / 2; g = k.G(*m.T)
    for h in (.35, .78): places.boxes(k, m, d, np.c_[L / 2, np.full(len(L), .03)], g + h, g + h + .08, "red", lod=250)


def mast(k, c, high=42.0):
    """Lattice mast of a phone network: four legs coming together, crossed bars, red and white bands, antennas near the top."""
    from street import pipe
    y = float(k.G(*np.array([c]).T)[0]); levels = np.linspace(0, high, 15); r = 2.0 - 1.5 * levels / high; corner = lambda j, i: np.array([c[0] + r[j] * (1, 1, -1, -1)[i % 4], y + levels[j], c[1] + r[j] * (1, -1, -1, 1)[i % 4]])
    for band in (0, 1):
        uv = np.array(k.colour(("red", "white")[band]))
        for j in range(14):
            if j // 2 % 2 != band: continue
            for i in range(4):
                for a, b, s in ((corner(j, i), corner(j + 1, i), .07), (corner(j, i), corner(j + 1, i + 1), .035), (corner(j, i + 1), corner(j + 1, i), .035), (corner(j + 1, i), corner(j + 1, i + 1), .035)):
                    d = (b - a) / np.linalg.norm(b - a); u = np.cross(d, [.31, .17, .93]); u /= np.linalg.norm(u); v = np.cross(d, u); q = [(u, v), (v, -u), (-u, -v), (-v, u)]
                    for m, o in q: w = (m + o) * s; z = (m - o) * s; k.B.add(("marks", "VIS", 1, 1500), (b + w)[None], (a + w)[None], (a + z)[None], (b + z)[None], [uv[None]] * 4, m[None])
    for a in range(6):
        t = a * np.pi / 3; d = np.array([np.cos(t), np.sin(t)]); k.bar(np.array(c) + d * 1.1, np.array([-d[1], d[0]]), .17, .08, y + high - 3.2, y + high - 1.0, "white")
    k.bar(c, (1, 0), .05, .05, y + high, y + high + 3, "grey")


def bandstand(k, P):
    """Open kiosk: a low floor, white posts with a rail between them, and a clay roof."""
    from buildings import hip_roof
    P = P.simplify(.3); y = k.base(P)[1]; k.plain(P, y - .6, y + .35, "stone"); q = shapely.get_coordinates(P.buffer(-.25, join_style="mitre").exterior.segmentize(3.4))[:-1]; b = np.roll(q, -1, 0); L = np.hypot(*(b - q).T); d = (b - q) / L[:, None]; places.boxes(k, q, d, (.08, .08), y + .35, y + 3.1, "white")
    for h in (.5, 1.2): places.boxes(k, ((q + b) / 2)[1:], d[1:], np.c_[L / 2, np.full(len(L), .03)][1:], y + .35 + h, y + .42 + h, "white")
    hip_roof(k.m, P, y + 3.1, .5)


def water_tower(k, P, high):
    """Round concrete tank on a narrower shaft."""
    c = np.array(P.centroid.coords[0]); r = np.sqrt(P.area / np.pi); y = float(k.G(*c[None].T)[0]); k.tube(c, r * .62, y - .5, y + high * .68, "stone", sides=20); k.cone(c, r * .62, r, y + high * .68, y + high * .76, "stone", 20); k.tube(c, r, y + high * .76, y + high, "ivory", sides=20); k.cone(c, r, .1, y + high, y + high + r * .22, "grey", 20)


def seen(k, inside):
    """Walls, round roofs and water tanks placed by hand from photos (survey/AREA/things.json). Returns the lines that are closed."""
    lines = []
    for o in survey.things("walls"):
        l = shapely.LineString(o["line"])
        if not inside(l.centroid.coords[0]): continue
        lines.append(l); high, low, c = o["high"], o.get("low", 0), o.get("colour", "grey"); q = shapely.get_coordinates(l.segmentize(3)); a, b = q[:-1], q[1:]; L = np.hypot(*(b - a).T); d = (b - a) / L[:, None]; m = (a + b) / 2; g = np.minimum(k.G(*a.T), k.G(*b.T)); half = np.c_[L / 2, np.full(len(L), .09)]
        if low: places.boxes(k, m, d, half, g - .4, g + low, o.get("foot", "stone"), solid=True, lod=500)
        if o["kind"] == "solid": places.boxes(k, m, d, np.c_[L / 2, np.full(len(L), .05)], g - .4, g + high, c, solid=True, lod=700); places.boxes(k, a, d, (.06, .09), g - .4, g + high + .05, "grey", lod=200)
        elif o["kind"] == "bars":
            P = np.array([shapely.get_coordinates(l.interpolate(s))[0] for s in np.arange(0, l.length, .16)]); e = np.array([d[np.argmin(np.hypot(*(m - p).T))] for p in P]); y = k.G(*P.T); places.boxes(k, P, e, (.025, .02), y + low, y + high, c, lod=140); [places.boxes(k, m, d, np.c_[L / 2, np.full(len(L), .025)], g + h, g + h + .06, c, solid=h < 1, lod=300) for h in (low + .15, high - .2)]
        else: fence(k.B, k.G, [("mesh", 0, high, l)])
    for o in survey.things("vaults"):
        x0, z0, x1, z1 = o["box"]
        if not inside(((x0 + x1) / 2, (z0 + z1) / 2)): continue
        x = (x0 + x1) / 2; r = (x1 - x0) / 2; y = float(np.min(k.G(np.array([x0, x1]), np.array([z0, z1])))); a = np.linspace(0, np.pi, 13); px, py = x + np.cos(a) * r, y + o["eaves"] + np.sin(a) * (o["crown"] - o["eaves"]); uv = np.array([k.colour(o["colour"])])
        for i in range(12):  # the axis runs north and south
            n = np.array([[np.cos(a[i] + .13), np.sin(a[i] + .13), 0]]); p = lambda j, z: np.array([[px[j], py[j], z]])
            k.B.add(("marks", "VIS", 1, 900), p(i, z1), p(i, z0), p(i + 1, z0), p(i + 1, z1), [uv] * 4, n); k.B.add(("marks", "VIS", 1, 900), p(i, z0), p(i, z1), p(i + 1, z1), p(i + 1, z0), [uv] * 4, -n)
        if o.get("posts"): [k.tube((u, w), .16, y - .3, y + o["eaves"], "grey", sides=10) for u in (x0 + .2, x1 - .2) for w in np.linspace(z0 + .3, z1 - .3, 4)]
    for o in survey.things("tanks"):
        c = np.array([o["x"], o["z"]], float)
        if not inside(c): continue
        y = float(k.G(*c[None].T)[0]); k.tube(c, o["r"], y - .5, y + o["high"], "white", sides=24); k.tube(c, o["r"] + .05, y + o["high"] + .9, y + o["high"] + .98, "grey", sides=24)
        if o.get("sign"): n = np.array(o["face"], float); n /= np.hypot(*n); k.sign(o["sign"], c + n * (o["r"] + .06), None, n, y + o["high"] * .5, .9, 7, upright=True)
    return lines


def build(k, D, road, info, box=None):
    """k: landmarks.Kit, D: detail.load(...)["osm"], info: buildings as landmarks.build gets them."""
    from props import scatter
    inside = lambda q: not box or box[0] < q[0] < box[2] and box[1] < q[1] < box[3]; D_ = [e for e in D if inside(np.mean(e[3], 0))]; feet = shapely.STRtree([i[0] for i in info]); lines = barriers(D_, road); metres = fence(k.B, k.G, lines); count = {}
    def put(name, script, test, lod=300, turn=None):
        P = np.array([np.mean(p[:-1] if len(p) > 1 else p, 0) for _, _, t, p in D_ if test(t)], float).reshape(-1, 2)
        P = P[[not road.buffer(1.5).contains(shapely.Point(p)) and not len(feet.query(shapely.Point(p), "intersects")) for p in P]] if len(P) else P
        a = np.full(len(P), turn) if turn is not None else np.arange(len(P)) * 1.9; count[name] = scatter(k, script, P, np.c_[np.sin(a), np.cos(a)], k.G(*P.T) if len(P) else None, lod)
    name = lambda s: lambda t: s in t.get("name", "")
    put("Bandeirante", BANDEIRANTE, name("EMB-110"), 500, 2.9); put("Sonda", SONDA, name("Foguete Sonda"), 500, 0); put("14-Bis", BIS, name("14-Bis"), 500, 2.2); put("torii", TORII, name("Jardim Japonês"), 400, 0); put("stone lanterns", LANTERN, name("Jardim Japonês"), 150, 1); put("picnic tables", TABLE, lambda t: t.get("shelter_type") == "picnic_shelter")
    for what, half, turn in (("EMB-110", (9.5, 9), 2.9), ("14-Bis", (7.5, 9), 2.2)):
        for e in D_:
            if what in e[2].get("name", ""): picket(k, np.mean(e[3], 0), half, turn)
    for garden in [e for e in D_ if e[2].get("name") == "Jardim Japonês"]:
        lake = min((detail.polygon(p) for _, w, t, p in D_ if w == "way" and t.get("water") == "lake" and len(p) > 3), key=lambda P: P.distance(shapely.Point(garden[3][0])), default=None)
        if lake is not None: rail(k, lake.buffer(2.2).exterior)
    play = lambda t: t.get("leisure") == "playground"; put("swings", SWINGS, play)
    for e in D_:
        if play(e[2]):
            for off, part in (((3.6, 1.2), SLIDE), ((-1, 5.5), SEESAW)):
                c = np.mean(e[3], 0) + off
                if not road.buffer(3).contains(shapely.Point(c)) and not len(feet.query(shapely.Point(c), "intersects")): scatter(k, part, c[None], np.array([[0, 1.0]]), k.G(*c[None].T), 300)
    put("busts", BUST, lambda t: t.get("artwork_type") == "statue" or t.get("historic") == "monument" and t.get("name", "").startswith("Estátua"))
    for _, kind, t, p in D_:
        if t.get("tower:type") == "communication" and "building" not in t: mast(k, np.mean(p, 0)); count["masts"] = count.get("masts", 0) + 1
        elif t.get("leisure") == "bandstand" and "building" not in t and len(p) > 3: bandstand(k, detail.polygon(p)); count["bandstands"] = count.get("bandstands", 0) + 1
        elif t.get("man_made") == "water_tower" and "building" not in t and len(p) > 3: water_tower(k, detail.polygon(p), float(t.get("height", 18))); count["water towers"] = count.get("water towers", 0) + 1
    print(f"mapped grounds: {metres / 1000:.1f} km of walls and fences; " + ", ".join(f"{n} {a}" for a, n in count.items())); return [l for *_, l in lines] + seen(k, inside)


if __name__ == "__main__":
    sq = [(0, 0), (20, 0), (20, 20), (0, 20), (0, 0)]; D = [(1, "way", {"barrier": "fence"}, np.array(sq, float)), (2, "node", {"barrier": "gate"}, np.array([(10.0, 0)])), (3, "way", {"highway": "footway"}, np.array([(10.0, 30), (10, 10)])), (4, "way", {"leisure": "park"}, np.array(sq, float))]
    l = barriers(D, shapely.box(18, -5, 30, 5)); assert {q[0] for q in l} == {"park"}; u = shapely.union_all([q[3] for q in l]); assert u.distance(shapely.Point(10, 0)) > 1.5 and u.distance(shapely.Point(10, 20)) > 1.2 and u.distance(shapely.box(18, -5, 30, 5)) > .8 and 55 < u.length < 76; print("ok")
