"""Everything between the buildings and the lanes: road wear, arrows, painted footway strips, poles and cables, traffic lights, front walls, and signs."""
import re

import numpy as np
import shapely
from scipy.spatial import cKDTree

import shopfront, survey
from buildings import SHOP_H, Batch, at, from_box, wall
from facades import FENCES, PAINT, sign_sheet
from lanes import length, right, tangent

O = np.zeros((1, 2))
PARKED = False  # parked cars in areas of full detail; off at the player's wish, and they are heavy


def along(p, t):
    """Points and unit directions at distances t along a 3D lane line (x, z, y)."""
    s = length(p); q = np.c_[[np.interp(t, s, p[:, k]) for k in range(3)]].T; i = np.clip(np.searchsorted(s, t), 1, len(s) - 1)
    d = p[i, :2] - p[i - 1, :2]; d = d / np.maximum(np.hypot(*d.T), 1e-9)[:, None]
    return q, d, np.c_[-d[:, 1], d[:, 0]], s[-1]


def edge(l):
    return l["road"]["lane"] / 2 + l["road"]["right"]


def flat(B, key, q, d, r, half, long, up, uv, side=None):
    """Quads lying on the road: q start points, d ahead, r to the right."""
    side = np.zeros(len(q)) if side is None else side; c = lambda e, f: np.c_[q[:, 0] + d[:, 0] * e + r[:, 0] * (f + side), q[:, 2] + up, q[:, 1] + d[:, 1] * e + r[:, 1] * (f + side)]
    u0, v0, u1, v1 = (np.broadcast_to(k, len(q)) for k in uv)
    B.add(key, c(0, -half), c(0, half), c(long, half), c(long, -half), [np.c_[u0, v1], np.c_[u1, v1], np.c_[u1, v0], np.c_[u0, v0]], np.tile([0, 1.0, 0], (len(q), 1)))


def road_paint(L, walk, m, strip=True):
    """Wear along every lane, arrows before the lights, and the red strip on the footways of the avenues."""
    B = Batch(m); shapely.prepare(walk); arrows = 0
    for l in L:
        if l["connector"] or l["road"]["rank"] > 4.6: continue
        s = length(l["p"])[-1]; t = np.append(np.arange(0, s, 5.0), s)
        if s < 4: continue
        q, _, _, _ = along(l["p"], t); R = right(tangent(q[:, :2])); w = l["road"]["lane"] / 2; v = (t + (l["way"] * 7.3) % 28) / 28; X = lambda f: np.c_[q[:, 0] + R[:, 0] * f, q[:, 2] + .008, q[:, 1] + R[:, 1] * f]; P, Q = X(-w), X(w); o = np.zeros(len(t))
        B.add(("wear", "VIS", 1, 260), P[:-1], Q[:-1], Q[1:], P[1:], [np.c_[o, v][:-1], np.c_[o + 1, v][:-1], np.c_[o + 1, v][1:], np.c_[o, v][1:]], np.tile([0, 1.0, 0], (len(t) - 1, 1)))
        if strip and l["right"] is None and 1.9 < l["road"]["rank"] < 3.6:
            a, b = edge(l) + .16, edge(l) + .75; P, Q = X(a), X(b); P[:, 1] += .148; Q[:, 1] += .148; ok = shapely.contains_xy(walk, P[:, 0], P[:, 2]) & shapely.contains_xy(walk, Q[:, 0], Q[:, 2]); ok = ok[:-1] & ok[1:]
            if ok.any(): B.add(("red", "VIS", 1, 220), P[:-1][ok], Q[:-1][ok], Q[1:][ok], P[1:][ok], [np.c_[o, t / 2][:-1][ok], np.c_[o + .3, t / 2][:-1][ok], np.c_[o + .3, t / 2][1:][ok], np.c_[o, t / 2][1:][ok]], np.tile([0, 1.0, 0], (ok.sum(), 1)))
        if l["stop"] is not None and s > 25:
            turns = [L[k]["turn"] for k in l["next"] if k < len(L)]; go, lf, rt = any(abs(x) < .6 for x in turns), any(x < -.6 and x > -2.6 for x in turns), any(.6 < x < 2.6 for x in turns)
            k = (3 if lf else 4 if rt else 0) if go else 1 if lf else 2 if rt else 0
            for back in (14, 42):
                if s > back + 8:
                    q, d, r, _ = along(l["p"], np.array([s - back])); flat(B, ("arrows", "VIS", 1, 260), q, d, r, .75, 5, .021, (k / 8, 0, (k + 1) / 8, 1)); arrows += 1
    B.flush(); print(f"arrows: {arrows}")


def zebras(C, G, m):
    """Zebra crossings, bar by bar, following the slope of the street."""
    B = Batch(m)
    for p, d, w in C:
        r = np.array([-d[1], d[0]]); off = np.arange(-w + .45, w - .2, .85)[:, None]; c = [p + d * e + r * (off + f) for e, f in ((-1.8, -.21), (-1.8, .21), (1.8, .21), (1.8, -.21))]
        B.add(("zebra", "VIS", 1, 350), *(np.c_[q[:, 0], G(*q.T) + .02, q[:, 1]] for q in c), [np.tile(v, (len(off), 1)) for v in ((0, 0), (.4, 0), (.4, 3.6), (0, 3.6))], np.tile([0, 1.0, 0], (len(off), 1)))
    B.flush(); print(f"zebra crossings: {len(C)}")


def parked(L, C, m, kit=None):
    """Cars parked along the kerb where the street is wide enough, clear of corners and crossings."""
    rng = np.random.default_rng(12); Q, D = [], []; near = cKDTree([c[0] for c in C]) if C else None
    for l in L:
        s = length(l["p"])[-1]
        if l["connector"] or l["road"]["layer"] or s < 30: continue
        for ok, off in ((l["right"] is None and l["road"]["right"] >= 1.95, l["road"]["lane"] / 2 + l["road"]["right"] - 1.02), (l["left"] is None and not l["two_way"] and l["road"]["left"] >= 1.95, -l["road"]["lane"] / 2 - l["road"]["left"] + 1.02)):
            if not ok: continue
            t = np.arange(13, s - 13, 5.5); t = t[rng.random(len(t)) < .72] + rng.uniform(-.3, .3)
            if not len(t): continue
            q, d, r, _ = along(l["p"], t); q = q.copy(); q[:, :2] += r * off
            if near is not None: k = near.query(q[:, :2])[0] > 7.5; q, d = q[k], d[k]
            Q.append(q); D.append(d)
    if kit and not PARKED: Q = []
    if Q and kit: import props; props.cars(kit, np.vstack(Q), np.vstack(D), rng)
    elif Q: cars(np.vstack(Q), np.vstack(D), rng, m)
    print(f"cars parked at the kerb: {sum(map(len, Q))}")


# outline of a small hatchback, metres from its middle and above the ground
CAR = np.array([(-1.98, .3), (-1.96, .85), (-1.72, 1.38), (-1.3, 1.47), (.35, 1.45), (1.15, .98), (1.86, .84), (1.98, .55), (1.98, .3)])


def cars(q, d, rng, m):
    """Parked cars: painted sides cut out along the outline, and a strip over the top; 9 quads each."""
    pick = np.array([0, 0, 1, 1, 2, 3, 3, 4, 5, 0])[rng.integers(0, 10, len(q))]; r = np.c_[-d[:, 1], d[:, 0]]; B = Batch(m); key = ("cars", "VIS", 1, 220); y = q[:, 2]; W = .82
    at_ = lambda a, b, h: np.c_[q[:, 0] + d[:, 0] * a + r[:, 0] * b, y + h, q[:, 1] + d[:, 1] * a + r[:, 1] * b]; uv = lambda u, v: np.c_[(pick % 2 + u) / 2, (pick // 2 + v) / 3]
    for sg in (1, -1): B.add(key, at_(-2, W * sg, 0), at_(2, W * sg, 0), at_(2, W * sg, 1.5), at_(-2, W * sg, 1.5), [uv(.01, .74), uv(.99, .74), uv(.99, .01), uv(.01, .01)], np.c_[r[:, 0], np.zeros(len(q)), r[:, 1]] * sg)
    for i, (a, b) in enumerate(zip(CAR, CAR[1:])):
        u = (i + .06) / 8, (i + .94) / 8; t = (b - a) / np.hypot(*(b - a)); n = np.c_[-d[:, 0] * t[1], np.full(len(q), t[0]), -d[:, 1] * t[1]]
        B.add(key, at_(a[0], -W, a[1]), at_(a[0], W, a[1]), at_(b[0], W, b[1]), at_(b[0], -W, b[1]), [uv(u[0], .78), uv(u[0], .98), uv(u[1], .98), uv(u[1], .78)], n)
    B.flush()


def car_sheet():
    """Six colours; each cell holds the side view on top and the eight strips (bumper to bumper) below."""
    from PIL import Image, ImageDraw
    w, h = 512, 256; img = Image.new("RGBA", (w * 2, h * 3), (0, 0, 0, 0)); g = ImageDraw.Draw(img)
    for k, c in enumerate(((232, 232, 230), (168, 172, 176), (96, 100, 106), (34, 35, 38), (156, 26, 30), (38, 58, 96))):
        x, y = k % 2 * w, k // 2 * h; X = lambda a: x + (a + 2) / 4 * w; Y = lambda b: y + (1.5 - b) / 1.5 * h * .75; low = tuple(int(v * .8) for v in c); glass = (28, 36, 44)
        g.polygon([(X(a), Y(b)) for a, b in CAR], fill=(*c, 255)); g.polygon([(X(a), Y(b)) for a, b in ((-1.96, .3), (1.96, .3), (1.96, .5), (-1.96, .5))], fill=(*low, 255))
        g.polygon([(X(a), Y(b)) for a, b in ((-1.6, .95), (-1.45, 1.33), (-.42, 1.37), (-.42, .95))], fill=(*glass, 255)); g.polygon([(X(a), Y(b)) for a, b in ((-.34, .95), (-.34, 1.37), (.3, 1.36), (.95, .95))], fill=(*glass, 255))
        for a in (-.38, .98): g.line((X(a), Y(.95), X(a), Y(.36)), fill=(*low, 255), width=2)
        for a in (-1.25, 1.22): g.ellipse((X(a - .36), Y(.7), X(a + .36), Y(-.02)), fill=(20, 20, 22, 255)); g.ellipse((X(a - .2), Y(.52), X(a + .2), Y(.12)), fill=(150, 152, 156, 255))
        g.rectangle((X(-1.96), Y(.85), X(-1.8), Y(.68)), fill=(190, 24, 24, 255)); g.rectangle((X(1.74), Y(.78), X(1.94), Y(.64)), fill=(226, 230, 232, 255))
        for i in range(8):
            a, b = x + i * w // 8, x + (i + 1) * w // 8 - 1; t, e = y + int(h * .76), y + h - 1; g.rectangle((a, t, b, e), fill=(*c, 255))
            if i in (1, 4): g.rectangle((a + 4, t + 9, b - 4, e - 9), fill=(*glass, 255))
            if i == 0: g.rectangle((a, t, a + 20, e), fill=(*low, 255)); g.rectangle((a + 24, t + 24, a + 38, e - 24), fill=(214, 214, 210, 255)); [g.rectangle((a + 38, s, b, s + 9), fill=(190, 24, 24, 255)) for s in (t + 2, e - 11)]
            if i == 6: [g.rectangle((a + 4, s, b - 4, s + 11), fill=(228, 232, 234, 255)) for s in (t + 2, e - 13)]
            if i == 7: g.rectangle((a, t, b, e), fill=(*low, 255)); g.rectangle((a + 20, t + 23, a + 36, e - 23), fill=(214, 214, 210, 255))
    return img


def car_parks(lots, G, road, feet, box, m, kit=None):
    """Rows of painted bays with parked cars in the mapped car parks, clear of roads and buildings."""
    rng = np.random.default_rng(8); tree = shapely.STRtree(feet); B = Batch(m); Q, D = [], []; bays = 0
    for P in lots:
        c = P.centroid
        if not (box[0] < c.x < box[2] and box[1] < c.y < box[3]): continue
        R = P.minimum_rotated_rectangle; k = shapely.get_coordinates(R.exterior)[:4]
        if np.hypot(*(k[1] - k[0])) < np.hypot(*(k[2] - k[1])): k = np.roll(k, -1, 0)
        L, W = np.hypot(*(k[1] - k[0])), np.hypot(*(k[2] - k[1])); d, r = (k[1] - k[0]) / L, (k[2] - k[1]) / W
        across = [v for s in np.arange(2.6, W, 16) for v in (s, s + 11)]; i, j = np.meshgrid(np.arange(1.3, L - 1, 2.5), across); q = k[0] + d * i.reshape(-1, 1) + r * j.reshape(-1, 1); face_ = np.where(np.arange(len(across)) % 2 == 0, -1, 1).repeat(i.shape[1])
        shell = P.buffer(-2.2).difference(road.intersection(R.buffer(5)).buffer(2.5)); shell = shell.difference(shapely.union_all([feet[v].buffer(2.6) for v in tree.query(shell)]))
        if shell.is_empty: continue
        shapely.prepare(shell); ok = shapely.contains_xy(shell, *q.T); q, f = q[ok], face_[ok]
        if not len(q): continue
        y = G(*q.T); bays += len(q); e = np.tile(d, (len(q), 1)); s = r * f[:, None]; flat(B, ("white", "VIS", 1, 160), np.c_[q - e * 1.25 - s * 2.4, y + .15], s, e, .05, 4.8, .012, (0, 0, .1, 1))
        full = rng.random(len(q)) < .55; Q.append(np.c_[q, y + .14][full]); D.append(s[full] * np.where(rng.random(full.sum()) < .8, 1, -1)[:, None])
    B.flush()
    if kit and not PARKED: Q = []
    if Q and kit: import props; props.cars(kit, np.vstack(Q), np.vstack(D), rng, 90)
    elif Q: cars(np.vstack(Q), np.vstack(D), rng, m)
    print(f"car parks: {bays} bays, {sum(map(len, Q))} parked cars")


def aside(road, p, off=.5, tries=3):
    """Nearest place off the carriageway, or None: posts must never stand in a lane."""
    p = np.asarray(p, float)
    for _ in range(tries):
        c = shapely.Point(p)
        if not road.intersects(c.buffer(off * .8)): return p
        q = np.array(road.boundary.interpolate(road.boundary.project(c)).coords[0]) if False else np.array(shapely.shortest_line(road.boundary, c).coords[0]); v = q - p; l = np.hypot(*v)
        if not road.contains(c): v = -v
        if l > 9: return None
        p = q + (v / l if l > 1e-6 else np.array([1.0, 0])) * off
    return None


def pipe(B, key, P, r, sides=6):
    """Round bar through the points P."""
    P = np.asarray(P, float); d = np.gradient(P, axis=0); d /= np.linalg.norm(d, axis=1)[:, None]; s = np.cross(d, [.31, .17, .93]); s /= np.linalg.norm(s, axis=1)[:, None]; t = np.cross(d, s); ring = [P + (s * np.cos(a) + t * np.sin(a)) * r for a in np.arange(sides) * 2 * np.pi / sides]; o = np.zeros((len(P) - 1, 2))
    for a, b in zip(ring, ring[1:] + ring[:1]): n = (a + b) / 2 - P; n /= np.linalg.norm(n, axis=1)[:, None]; B.add(key, b[:-1], a[:-1], a[1:], b[1:], [o, o + [.2, 0], o + [.2, 1], o + [0, 1]], n[:-1])


def poles(L, road, m, real=()):
    """Concrete poles with cables along one side of the street and lamp arms on both; steel lamp posts on the motorways. Returns the lamps for night lighting.
    real: poles seen in photos. A street side where they are known gets exactly those; elsewhere they stand at even distances."""
    seen = cKDTree(real) if len(real) else None; placed = 0
    B = Batch(m); shapely.prepare(road); lamps, spans = [], 0; driven = cKDTree(np.vstack([along(l["p"], np.arange(0, length(l["p"])[-1], 1.0))[0][:, :2] for l in L if length(l["p"])[-1] > 1]))  # solid poles keep clear of every lane
    for l in L:
        if l["connector"] or l["right"] is not None or l["road"]["layer"]: continue
        s = length(l["p"])[-1]
        if s < 20: continue
        fast = l["road"]["rank"] < 2; t = np.arange(12, s - 6, 36 if fast else 34); known = False
        if seen is not None and not fast:
            g = np.arange(1.0, s, 1.0); q, d, r, _ = along(l["p"], g); near, k = seen.query(q[:, :2] + r * (edge(l) + .8)); close = [int(v) for v in np.unique(k[near < 3.2])]; at_t = sorted(float(g[np.argmin(np.hypot(*(q[:, :2] - real[v]).T))]) for v in close); keep = []
            for v in at_t:
                if 4 < v < s - 3 and (not keep or v - keep[-1] > 9): keep.append(v)
            if len(keep) >= max(1, s / 75): t = np.array(keep); known = True; placed += len(t)
        q, d, r, _ = along(l["p"], t); p = q[:, :2] + r * (edge(l) + (.9 if fast else .62)) if len(t) else np.zeros((0, 2)); ok = ~shapely.contains_xy(road, *p.T) & (driven.query(p)[0] > 1.7) if len(t) else []
        grid = not fast and (known or not l["two_way"] or d[0] @ (.8, .6) > 0) if len(t) else False; last = None
        for i in range(len(t)):
            if ok[i] and road.intersects(shapely.Point(p[i]).buffer(.28)): ok[i] = False
            if not ok[i]: last = None; continue
            y = q[i, 2]; lamps.append((p[i], d[i], r[i], y))
            if fast:
                f = np.r_[0, np.linspace(0, np.pi / 2, 7)]; arm = p[i] - r[i] * np.r_[0, 2.4 * (1 - np.cos(f[1:]))][:, None]; pipe(B, ("metal", "VIS", 1, 450), np.c_[arm[:, 0], y + np.r_[-.3, 7.2 + 1.9 * np.sin(f[1:])], arm[:, 1]], .07, 5); from_box(B, p[i] - r[i] * 2.75, d[i], .14, .4, y + 9.02, y + 9.16, 450, "metal"); continue  # one arm that bends over the lane
            if grid:
                from_box(B, p[i], d[i], .15, .13, y - .3, y + 10.2, 500, "pole", "1WALL"); from_box(B, p[i], d[i], .06, 1.05, y + 9.55, y + 9.7, 260, "pole")
                if (i * 7 + l["way"]) % 9 == 3: from_box(B, p[i] + d[i] * .5, d[i], .38, .32, y + 7.4, y + 8.6, 260, "metal")  # transformer
                if last is not None and np.hypot(*(p[i] - p[last])) < 50:
                    f = np.linspace(0, 1, 5); k = p[last] + (p[i] - p[last]) * f[:, None]; h = q[last, 2] + (y - q[last, 2]) * f + 9.75 - 2.4 * f * (1 - f); n = np.r_[r[i][0], 0, r[i][1]]; spans += 1
                    for off in (-.7, .55):
                        g = k + r[i] * off; A, C = np.c_[g[:, 0], h, g[:, 1]], np.c_[g[:, 0], h - 3, g[:, 1]]; c = lambda v: np.c_[f * 4, np.full(5, v)]
                        if off > 0: C[:, 1] = h - .7
                        z = 1 if off < 0 else .23
                        for sg in (1, -1): B.add(("wires", "VIS", 1, 200), *((C[:-1], C[1:], A[1:], A[:-1]) if sg > 0 else (C[1:], C[:-1], A[:-1], A[1:])), [c(z)[:-1], c(z)[1:], c(0)[1:], c(0)[:-1]] if sg > 0 else [c(z)[1:], c(z)[:-1], c(0)[:-1], c(0)[1:]], np.tile(n * sg, (4, 1)))
                last = i
            else:
                from_box(B, p[i], d[i], .08, .08, y - .3, y + 8.6, 400, "pole", "1WALL")
            f = np.linspace(0, 1, 6); arm = p[i] - r[i] * (2.5 * f)[:, None]; pipe(B, ("metal", "VIS", 1, 300), np.c_[arm[:, 0], y + 7.5 + 1.15 * np.sin(f * np.pi / 2), arm[:, 1]], .035); from_box(B, p[i] - r[i] * 2.75, d[i], .13, .35, y + 8.58, y + 8.72, 300, "metal")
    B.flush(); print(f"poles: {len(lamps)} ({placed} where photos show them), cable spans: {spans}")
    return lamps


def face(B, key, c, y0, y1, r, half, d, uv, lift=0.0, both=True):
    """Upright board centred on c, half as wide as given, facing against d (towards oncoming drivers)."""
    u0, v0, u1, v1 = uv
    for sg in (1, -1) if both else (1,):
        a, b = c - r * half * sg - d * lift * sg, c + r * half * sg - d * lift * sg; n = -np.r_[d[0], 0, d[1]] * sg
        B.add(key, *(np.array([[q[0], y, q[1]]]) for q, y in ((a, y0), (b, y0), (b, y1), (a, y1))), [np.array([[u, v]]) for u, v in ((u0, v1), (u1, v1), (u1, v0), (u0, v0))], n[None])


def signals(L, m, road):
    """Traffic lights: a green pole with an arm over the lanes, two heads, lit by the clock the traffic obeys (see export.config). Returns name plates to letter."""
    B = Batch(m); plates, n = [], 0
    for l in L:
        if l["stop"] is None or l["right"] is not None: continue
        ph = "ab"[int(l["stop"]) % 2]; q, d, r, s = along(l["p"], np.array([1e9])); q, d, r = q[0], d[0], r[0]; y = q[2]; p = q[:2] + r * (edge(l) + .55) + d * .6; lanes = 1; k = l; was = p; p = aside(road, p)
        if p is None: continue
        while k["left"] is not None and lanes < 5: k = L[k["left"]]; lanes += 1
        reach = max(2.6, min(8.5, (lanes - .5) * l["road"]["lane"] + max(0, float((p - was) @ r)))); half = reach / 2
        f = np.linspace(0, np.pi / 2, 7); bend = 1.6; c = p - r * (bend * (1 - np.cos(f)))[:, None]; line = np.vstack([[p[0], y - .3, p[1]], np.c_[c[:, 0], y + 4.5 + bend * np.sin(f), c[:, 1]], [*(p - r * reach)[[0]], y + 6.2, (p - r * reach)[1]]]); pipe(B, ("steel", "VIS", 1, 400), line, .075, 8)  # galvanised post bent over the lanes
        for at_, h in ((p - r * (reach - .2), 5.15), (p - r * (reach - .75), 5.15), (p - r * .24, 2.7)):
            from_box(B, at_, d, .13, .19, y + h, y + h + 1.12, 350, "black")
            for j, c in enumerate("ryg"): face(B, (f"sig_{c}_{ph}", "VIS", 1, 350), at_, y + h + .78 - j * .36, y + h + 1.08 - j * .36, r, .15, d, (0, 0, 1, 1), .14, False)
        n += 1
        turn = [L[k] for k in l["next"] if k < len(L)]; cross = {L[k]["road"]["name"] for x in turn for k in x["next"] if k < len(L)} - {l["road"]["name"], ""}
        if cross: plates.append((sorted(cross)[0], p - r * half * .9, y + 5.45, r, d))
    B.flush(); print(f"traffic lights: {n}")
    return plates


def corner_plates(L):
    """Street-name plates on a post where a named street starts or ends without lights."""
    out, seen = [], []
    for l in L:
        if l["connector"] or l["right"] is not None or l["stop"] is not None or not l["road"]["name"] or not 2 <= l["road"]["rank"] < 8 or l["road"]["layer"] or length(l["p"])[-1] < 40: continue
        q, d, r, s = along(l["p"], np.array([length(l["p"])[-1] - 4])); p = q[0, :2] + r[0] * (edge(l) + .5); out.append((l["road"]["name"], p, q[0, 2], r[0], d[0]))
    keep, at = [], {}
    for o in out:  # one plate per street and corner is enough; where two streets meet, each has its own
        P = at.setdefault(o[0], [])
        if not P or min(np.hypot(*(np.array(P) - o[1]).T)) > 22: keep.append(o); P.append(o[1])
    return keep


def short(name):
    for a, b in (("Avenida", "Av."), ("Rua", "R."), ("Rodovia", "Rod."), ("Praça", "Pç."), ("Doutor", "Dr."), ("Presidente", "Pres."), ("Professor", "Prof."), ("Engenheiro", "Eng."), ("Deputado", "Dep."), ("Coronel", "Cel."), ("Governador", "Gov."), ("Brigadeiro", "Brig."), ("Estrada", "Estr.")): name = re.sub(rf"\b{a}\b", b, name)
    return name


def signs(L, net, places, road, m):
    """All lettering: street names, destinations at the motorway exits, and the names of shops, schools, churches and other real places. Returns the texture sheets."""
    B = Batch(m); shapely.prepare(road); lit = signals(L, m, road); posts = corner_plates(L); sheets = {}
    names = sorted({short(p[0]) for p in lit + posts}); img, uv = sign_sheet([(t, (24, 62, 150), (255, 255, 255), "plate") for t in names], 8, (256, 48)); sheets["names"] = img; where = dict(zip(names, uv)); far = ("names", "VIS", 1, 160)
    for name, p, y, r, d in lit: face(B, ("names", "VIS", 1, 220), p, y - .2, y + .22, r, 1.15, d, where[short(name)], .08)
    for name, p, y, r, d in posts:
        p = aside(road, p, .4)
        if p is None: continue
        from_box(B, p, d, .035, .035, y, y + 2.75, 160, "sign_pole"); face(B, far, p, y + 2.42, y + 2.72, r, .75, d, where[short(name)], .05)
    ways = net["ways"]; exits = []
    for l in L:
        if l["connector"] or l["right"] is not None or l["road"]["layer"]: continue
        t = ways[l["way"]]["tags"]
        text = t.get("destination") or t.get("destination:forward")
        if text: exits.append((l, "\n".join([*( [t["destination:ref"].replace(";", "  ")] if t.get("destination:ref") else []), *text.split(";")][:4])))
    texts = sorted({t for _, t in exits})
    if texts:
        img, uv = sign_sheet([(t, (0, 104, 72), (255, 255, 255), "green") for t in texts], 4, (512, 256)); sheets["green"] = img; where = dict(zip(texts, uv)); done = []; count = 0
        for l, t in exits:
            q, d, r, s = along(l["p"], np.array([min(12.0, length(l["p"])[-1] / 2)])); p = q[0, :2] + r[0] * (edge(l) + 2.6); y = q[0, 2]
            if road.contains(shapely.Point(p).buffer(1.9)) or any(np.hypot(*(p - x)) < 60 for x in done): continue
            done.append(p); count += 1; face(B, ("green", "VIS", 1, 500), p, y + 2.4, y + 4.3, r[0], 1.9, d[0], where[t], .08, False)
            from_box(B, p + d[0] * .02, r[0], 1.92, .03, y + 2.38, y + 4.32, 500, "metal")
            for f in (-1.4, 1.4): from_box(B, p + r[0] * f, d[0], .06, .06, y - .5, y + 4.3, 500, "metal")
        print(f"direction signs: {count}")
    page = 8 * 85
    for k in range(0, len(places), page):
        part = places[k:k + page]; img, uv = sign_sheet([(a, b, c, "board") for a, b, c, *_ in part], 8, (256, 48)); sheets[f"places_{k // page}"] = img
        for (text, back, ink, mid, d, n, y, w, _), (u0, v0, u1, v1) in zip(part, uv):
            h = w * 48 / 256; c = mid + n * .16; a, b = c - d * w / 2, c + d * w / 2; key = (f"places_{k // page}", "VIS", 1, 350); f = lambda q, z: np.array([[q[0], z, q[1]]]); N = np.array([[n[0], 0, n[1]]])
            B.add(key, f(a, y), f(b, y), f(b, y + h), f(a, y + h), [np.array([x]) for x in ((u0, v1), (u1, v1), (u1, v0), (u0, v0))], N)
            from_box(B, mid + n * .07, d, w / 2 + .05, .08, y - .05, y + h + .05, 300, "metal")
    B.flush(); print(f"street names: {len(names)} on {len(lit) + len(posts)} plates; real places named: {len(places)}")
    return sheets


def fences(road, walk, info, lots, G, m, drawn=()):
    """Front walls between the footway and houses that stand back from it, one style per house, with a gate in each; none where a mapped wall (drawn) already stands."""
    B = Batch(m); known = survey.facts("buildings"); tree = shapely.STRtree([i[0] for i in info]); area = shapely.union_all([road, walk]); runs = []
    for p in shapely.get_parts(area):
        for k, ring in enumerate([p.exterior, *p.interiors]):
            r = shapely.get_coordinates(shapely.segmentize(ring.simplify(.4), 6.0)); a, b = r[:-1], r[1:]; L = np.hypot(*(b - a).T); ok = L > .8; a, b, L = a[ok], b[ok], L[ok]
            if len(a): runs.append((a, b, L))
    a, b, L = (np.concatenate([r[k] for r in runs]) for k in range(3)); d = (b - a) / L[:, None]; n = np.c_[d[:, 1], -d[:, 0]]; mid = (a + b) / 2; shapely.prepare(area)
    flip = shapely.contains_xy(area, *(mid + n * .3).T); n[flip] *= -1; mid = mid + n * .12
    ok = ~shapely.contains_xy(area, *(mid + n * .5).T); near_walk = shapely.distance(shapely.points(mid), road) > 1.2; ok &= near_walk  # not along bare roads
    if len(drawn): ok &= shapely.distance(shapely.points(mid), shapely.union_all(list(drawn))) > 3
    ray = shapely.linestrings(np.stack([mid, mid + n * 13], 1)); i, k = tree.query(ray, predicate="intersects"); F = np.array([x[0] for x in info], object)
    dist = shapely.distance(shapely.points(mid[i]), F[k]); o = np.lexsort((dist, i)); i, k, dist = i[o], k[o], dist[o]; first = np.r_[True, i[1:] != i[:-1]] if len(i) else np.zeros(0, bool); i, k, dist = i[first], k[first], dist[first]
    high = np.array([x[2] for x in info]); shut = ~np.array([x[4] for x in info]); size = shapely.area(F); use = ok[i] & (dist > .2) & (size[k] < 6000) & shut[k]
    # a house right at the footway has no room for a wall: its gate or garage door sits on the house itself
    own = np.array([str(x[3]) in shopfront.survey() for x in info]); at_ = np.flatnonzero(ok[i] & (dist <= .2) & shut[k] & ~own[k] & (high[k] < 9) & (size[k] < 900) & (L[i] > 2.6)); ends = [shapely.distance(shapely.points(e[i[at_]] + n[i[at_]] * .05), F[k[at_]]) for e in (a, b)]
    flat_ = (np.maximum(*ends) < .4) & (np.abs(ends[0] - ends[1]) < .25); at_ = at_[flat_]; da, dc = ends[0][flat_], ends[1][flat_]; _, one = np.unique(k[at_], return_index=True); gi, gk, da, dc = i[at_[one]], k[at_[one]], da[one], dc[one]
    use &= np.bincount(k[use], L[i[use]], len(info))[k] > 7  # a single piece on an open forecourt is no wall
    i, k = i[use], k[use]
    seed = np.array([info[x][3] for x in k]) % 9973; tall = high[k] > 13; turn = np.r_[0, np.cumsum(k[1:] == k[:-1])] if len(k) else k; per = np.zeros(len(k), int)
    for x in range(1, len(k)): per[x] = per[x - 1] + 1 if k[x] == k[x - 1] else 0
    style = seed % 8; kind = np.where(seed % 10 < 4, 0, np.where(seed % 10 < 8, 1, 3))
    green = np.zeros(len(k), bool)
    for x, f in ((x, known.get(str(info[y][3]), {})) for x, y in enumerate(k)):  # what photos show there; a house noted as bare wall was hidden behind one of that colour
        c = f.get("wall") or (f.get("building:colour") if f.get("facade") == "blank" else None)
        if c: style[x] = np.argmin([np.hypot.reduce(np.subtract(p, [int(c[z:z + 2], 16) for z in (1, 3, 5)])) for p in PAINT]); kind[x] = 0
        if f.get("wall:kind"): kind[x] = {"wall": 0, "railing": 1, "hedge": 3}[f["wall:kind"]]; green[x] = kind[x] == 3
    row = np.where(per == seed % 2, 2, kind); col = np.where(row == 3, np.where(seed % 7 < 2, 0, np.where(seed % 7 < 5, 2 + seed % 2, 6 + seed % 2)), style); col[green & (row == 3)] = 0; row = np.where(tall, 3, row); col = np.where(tall, 4 + seed % 2, col)
    A, C, N = a[i] + n[i] * .1, b[i] + n[i] * .1, n[i]; w = np.minimum(1, L[i] / 6); y0, y1 = G(*A.T) + .1, G(*C.T) + .1; e = 1 / 4096; u, v = col / FENCES[0], row / FENCES[1]
    H = np.where(tall, 2.7, 2.2 + (seed % 5) * .1); q = lambda P, y: np.c_[P[:, 0], y, P[:, 1]]; f = lambda x, z: np.c_[np.broadcast_to(x, len(i)), np.broadcast_to(z, len(i))]; nn = np.c_[-N[:, 0], np.zeros(len(i)), -N[:, 1]]
    uv = [f(u + e, v + 1 / FENCES[1] - 2 * e), f(u + w / FENCES[0] - e, v + 1 / FENCES[1] - 2 * e), f(u + w / FENCES[0] - e, v + 2 * e), f(u + e, v + 2 * e)]
    B.add(("fences", "1WALL", 1, 250), q(A, y0 - .3), q(C, y1 - .3), q(C, y1 + H), q(A, y0 + H), uv, nn); B.add(("fences", "VIS", 1, 250), q(A, y0 - .3), q(C, y1 - .3), q(C, y1 + H), q(A, y0 + H), uv, -nn)
    if len(gi):
        z = np.array([info[x][3] for x in gk]) % 8; N = n[gi]; w = np.minimum(1, L[gi] / 6); A, C = a[gi] + N * da[:, None], b[gi] + N * dc[:, None]; y0, y1 = G(*A.T), G(*C.T); u, v = z / FENCES[0], 2 / FENCES[1]; f = lambda x, y: np.c_[np.broadcast_to(x, len(gi)), np.broadcast_to(y, len(gi))]
        B.add(("fences", "VIS", 1, 250), q(A, y0), q(C, y1), q(C, y1 + 2.3), q(A, y0 + 2.3), [f(u + e, v + 1 / FENCES[1] - 2 * e), f(u + w / FENCES[0] - e, v + 1 / FENCES[1] - 2 * e), f(u + w / FENCES[0] - e, v + 2 * e), f(u + e, v + 2 * e)], -np.c_[N[:, 0], 0 * w, N[:, 1]]); print(f"gates on houses at the footway: {len(gi)}")
    # railings on a low wall around the car parks, open every ninth piece for the entrances
    A, C = [np.zeros((0, 2))], [np.zeros((0, 2))]
    for p in lots:
        if p.area > 800:
            r = shapely.get_coordinates(shapely.segmentize(p.exterior.simplify(1), 6.0)); far_ = shapely.distance(shapely.points((r[1:] + r[:-1]) / 2), road); use = (far_ > 1.4) & (far_ < 16) & (np.arange(len(r) - 1) % 9 != 4) & ~shapely.intersects(shapely.linestrings(np.stack([r[:-1], r[1:]], 1)), road); A.append(r[:-1][use]); C.append(r[1:][use])
    A, C = np.vstack(A), np.vstack(C); o = shapely.contains_xy(shapely.box(*area.bounds), *A.T); A, C = A[o], C[o]; D = C - A; w = np.hypot(*D.T); ok = w > .5; A, C, D, w = A[ok], C[ok], D[ok], w[ok]; n = np.c_[D[:, 1], np.zeros(len(D)), -D[:, 0]] / w[:, None]; y0, y1 = G(*A.T) + .1, G(*C.T) + .1; u = 4 / FENCES[0]; v = 3 / FENCES[1]; f = lambda x, z: np.c_[np.broadcast_to(x, len(A)), np.full(len(A), z)]; ww = u + np.minimum(1, w / 6) / FENCES[0] - e; vv = (v + 1 / FENCES[1] - 2 * e, v + 2 * e)
    for pre, far_, sg in (("1WALL", 250, 1), ("VIS", 250, -1)): B.add(("fences", pre, 1, far_), q(A, y0 - .3), q(C, y1 - .3), q(C, y1 + 1.9), q(A, y0 + 1.9), [f(u + e, vv[0]), f(ww, vv[0]), f(ww, vv[1]), f(u + e, vv[1])], n * sg)
    B.flush(); print(f"front walls: {len(i)} pieces, {L[i].sum() / 1000:.0f} km")
