"""Things standing in the street, modelled in Sculta and put where they are mapped or were seen in photos: parked cars, bus shelters, newsstands, benches, bins, phones."""
import numpy as np
from scipy.spatial import cKDTree

import detail, solids, survey

GLASSY = 'mat("glass")'
CAR = """
body = loft([(-2.0, [(-.32,-.70),(-.62,-.76),(-.80,-.66),(-.80,.66),(-.62,.76),(-.32,.70)]), (-1.86, [(-.24,-.80),(-.62,-.85),(-.98,-.72),(-.98,.72),(-.62,.85),(-.24,.80)]), (-1.2, [(-.22,-.82),(-.62,-.86),(-.98,-.76),(-.98,.76),(-.62,.86),(-.22,.82)]), (.75, [(-.22,-.82),(-.62,-.86),(-.94,-.76),(-.94,.76),(-.62,.86),(-.22,.82)]), (1.75, [(-.24,-.78),(-.58,-.82),(-.76,-.68),(-.76,.68),(-.58,.82),(-.24,.78)]), (2.0, [(-.32,-.62),(-.5,-.68),(-.64,-.58),(-.64,.58),(-.5,.68),(-.32,.62)])]) | rot(0, 90, 0) | mat("BODY")
cabin = loft([(TAIL, [(-.93,-.74),(-.95,-.74),(-.95,.74),(-.93,.74)]), (REAR, [(-.93,-.76),(-1.42,-.58),(-1.42,.58),(-.93,.76)]), (.05, [(-.93,-.76),(-1.44,-.58),(-1.44,.58),(-.93,.76)]), (1.02, [(-.91,-.74),(-.93,-.74),(-.93,.74),(-.91,.74)])]) | rot(0, 90, 0) | mat("glass")
roof = box(ROOF, 1.14, .05, at=(MID, 0, 1.455)) | mat("BODY")
wheels = [cyl(.3, .2, segs=10, axis=y) | move(p, q, .3) for (p, q) in [(-1.24,-.76), (-1.24,.76), (1.24,-.76), (1.24,.76)]] | mat("dark")
hubs = [cyl(.17, .22, segs=6, axis=y) | move(p, q, .3) for (p, q) in [(-1.24,-.765), (-1.24,.765), (1.24,-.765), (1.24,.765)]] | mat("steel")
tail = box(.06, .26, .16, at=(-1.95, -.58, .74)) | add(box(.06, .26, .16, at=(-1.95, .58, .74))) | mat("red")
head = box(.06, .3, .13, at=(1.9, -.5, .62)) | add(box(.06, .3, .13, at=(1.9, .5, .62))) | mat("white")
plate = box(.04, .42, .13, at=(-2.0, 0, .55)) | mat("white")
"""
LIGHT = "\n".join(l for l in CAR.split("\n") if not l.startswith(("hubs", "head", "plate"))).replace("segs=10", "segs=7")  # for car parks, which hold thousands
SHAPES = ({"TAIL": "-1.78", "REAR": "-1.35", "ROOF": "1.42", "MID": "-.65"}, {"TAIL": "-1.45", "REAR": "-.85", "ROOF": ".95", "MID": "-.4"})  # hatchback, saloon
PAINT = ("white", "white", "steel", "steel", "grey", "dark", "dark", "red", "navy")
SHELTER = """
posts = [box(.1, .1, 2.5, at=(x, 1.35, 1.25)) for x in [-1.9, 0, 1.9]] | mat("steel")
roof = sheet([[(-2.3, -.35 + .2 * i, 2.45 + .32 * sin(pi * i / 10)) for i in range(11)], [(2.3, -.35 + .2 * i, 2.45 + .32 * sin(pi * i / 10)) for i in range(11)]], t=.05) | mat("green")
seat = box(3.2, .4, .07, at=(0, 1.05, .48)) | add([box(.08, .3, .45, at=(x, 1.05, .22)) for x in [-1.3, 1.3]]) | mat("steel")
back = box(3.7, .04, 1.3, at=(0, 1.4, 1.3)) | mat("glass")
"""
STAND = """
body = box(3.0, 2.0, 2.35, at=(0, 0, 1.17)) | mat("cream")
shut = box(2.6, .06, 1.75, at=(0, -1.0, 1.15)) | mat("stone")
slats = [box(2.6, .09, .03, at=(0, -1.0, .35 + .16 * i)) for i in range(11)] | mat("grey")
roof = box(3.7, 2.9, .12, at=(0, -.2, 2.42)) | add(box(3.7, .12, .4, at=(0, -1.62, 2.3))) | mat("teal")
trim = [box(.12, .12, 2.35, at=(x, y, 1.17)) for (x, y) in [(-1.48, -.98), (1.48, -.98), (-1.48, .98), (1.48, .98)]] | mat("teal")
"""
BENCH = 'seat = box(1.6, .45, .08, at=(0, 0, .45)) | add(box(1.6, .06, .4, at=(0, .22, .75))) | mat("brick")\nlegs = [box(.12, .42, .42, at=(x, 0, .21)) for x in [-.6, .6]] | mat("grey")'
BIN = 'bin = cyl(.2, .55, segs=8) | move(0, 0, .85) | mat("green")\npost = box(.06, .06, 1.2, at=(0, .2, .6)) | mat("grey")'
PHONE = 'post = cyl(.05, 1.3, segs=6) | move(0, .3, .65) | mat("grey")\nhood = sphere(.55, segs=12, rings=6) | cut(box(1.4, 1.2, 1.4, at=(0, -.62, -.25))) | move(0, .05, 1.65) | mat("blue")'


def fits(road, P, D, half, deep, off=.25):
    """Push things away from the street (along D) until their whole outline is off it; returns positions and which ones fit."""
    import shapely
    P = P.copy(); x = np.c_[-D[:, 1], D[:, 0]]; ok = np.zeros(len(P), bool)
    for i in range(len(P)):
        for _ in range(12):
            c = [P[i] + x[i] * a * half + D[i] * b * deep for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            if not road.intersects(shapely.Polygon(c).buffer(off)): ok[i] = True; break
            P[i] += D[i] * .3
    return P, ok


def scatter(kit, script, P, D, y, lod):
    """The same part at many places. P: positions (x, z); D: direction in which its y axis points."""
    if not len(P): return 0
    x = np.c_[-D[:, 1], D[:, 0]]
    for name, (v, n, t) in solids.solid(script).items():
        k = len(P); turn = lambda q: np.stack([np.outer(x[:, 0], q[:, 0]) + np.outer(D[:, 0], q[:, 1]), np.tile(q[:, 2], (k, 1)), np.outer(x[:, 1], q[:, 0]) + np.outer(D[:, 1], q[:, 1])], -1)
        V = turn(v) + np.stack([P[:, 0], y, P[:, 1]], -1)[:, None]; kit.m.add(("marks", "VIS", 1, lod), V.reshape(-1, 3), turn(n).reshape(-1, 3), np.tile(kit.colour(name), (k * len(v), 1)), (t[None] + (np.arange(k) * len(v))[:, None, None]).reshape(-1, 3))
    return len(P)


def cars(kit, q, d, rng, lod=130):
    """q: positions (x, z, y) on the road, d: where the cars point."""
    pick, shape = rng.integers(0, len(PAINT), len(q)), rng.integers(0, 2, len(q))
    for s, words in enumerate(SHAPES):
        for colour in set(PAINT):
            i = np.flatnonzero((shape == s) & np.isin(pick, [k for k, c in enumerate(PAINT) if c == colour])); text = (LIGHT if lod < 100 else CAR).replace("BODY", colour)
            for a, b in words.items(): text = text.replace(a, b)
            scatter(kit, text, q[i, :2], np.c_[-d[i, 1], d[i, 0]], q[i, 2], lod)  # x of the model runs ahead


def furniture(kit, data, net, G, road, crossings):
    """Everything mapped beside the streets, turned towards the nearest one."""
    import shapely
    D = detail.load(data, net["region"])
    if not D: return
    C = np.vstack([c["xz"] for c in net["chains"]]); tree = cKDTree(C); count = {}; shapely.prepare(road)
    def put(name, script, P, off, lod, reach=14, half=.4, deep=.4):
        P = np.array(P, float).reshape(-1, 2); d, i = tree.query(P); P, i = P[d < reach], i[d < reach]
        if not len(P): return
        v = P - C[i]; v /= np.maximum(np.hypot(*v.T), 1e-6)[:, None]; e = shapely.distance(shapely.points(P), road.boundary); e = np.where(shapely.contains_xy(road, *P.T), -e, e); P = P + v * (off - e)[:, None]; P, ok = fits(road, P, v, half, deep); P, v = P[ok], v[ok]; count[name] = scatter(kit, script, P, v, G(*P.T) + .14, lod)
    at_ = lambda f: [p.mean(0) for _, k, t, p in D["osm"] if k == "node" and f(t)]
    put("bus shelters", SHELTER, at_(lambda t: t.get("highway") == "bus_stop" and t.get("operator") != "Maringá do vale" and t.get("local_ref") != "Terminal Urbano"), 1.3, 220, 14, 2.3, 1.2); put("phones", PHONE, at_(lambda t: t.get("amenity") == "telephone"), .7, 150)
    put("newsstands", STAND, at_(lambda t: t.get("shop") in ("newsagent", "kiosk")), 2.6, 250, 25, 1.9, 1.7)
    for kind, script, old, key, size in (("kiosks", STAND, "teal", "roof", (2.6, 250, 25, 1.9, 1.7)), ("shelters", SHELTER, "green", "colour", (1.3, 220, 14, 2.3, 1.2))):
        Q = survey.things(kind)
        for c, body in sorted({(q[key], q.get("body", "cream")) for q in Q}): put(f"{c} {kind}" + (f", {body}" if body != "cream" else ""), script.replace(f'"{old}"', f'"{c}"').replace('"cream"', f'"{body}"'), [(q["x"], q["z"]) for q in Q if (q[key], q.get("body", "cream")) == (c, body)], *size)
    B = at_(lambda t: t.get("amenity") == "bench")
    if B: P = np.array(B); d, i = tree.query(P); v = P - C[i]; v /= np.maximum(np.hypot(*v.T), 1e-6)[:, None]; P, ok = fits(road, P, v, .85, .3); P, v = P[ok], v[ok]; count["benches"] = scatter(kit, BENCH, P, v, G(*P.T) + .14, 120)
    print("street furniture:", count)
