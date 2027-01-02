"""Everyday vehicles for our own traffic: the cars that street photos of the city show most, recognisable by shape, without badges. One file per car and colour.

Here is how a car is built and checked; car_models.py says what each one looks like.
A half body is two bands round the car, the wall (bumpers, wings, doors) and the house (glass and pillars), closed by lids (bonnet, boot, roof).
Lamps, glass and gaps are painted at their place in space, so that they run on across corners. Both halves share one picture.
s is the distance from the front bumper backwards. In the files: x to the left, y up, z forward; the origin lies on the ground midway between the axles.
Usage: python pipeline/cars.py OUT_DIR [--table FILE] [KIND ...]      also writes the table with the sizes, so that driving and looks agree
       python pipeline/cars.py OUT_DIR --check [--table FILE]         compares the written files with the table
"""
import os, sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # each thread would reserve memory, 1 GB in all
import numpy as np
import shapely
from scipy.interpolate import PchipInterpolator

from PIL import Image

import buses, kn5
from skin import dds

SIZE = (2048, 1024)
SWATCH = {k: (i, c, g) for i, (k, c, g) in enumerate((("black", (9, 9, 10), 20), ("dark", (34, 35, 37), 70), ("grey", (120, 123, 126), 120), ("white", (246, 246, 242), 200), ("red", (200, 16, 18), 200), ("amber", (242, 140, 20), 200), ("body", None, 205), ("box", (222, 223, 222), 90), ("mirror", (70, 78, 86), 255), ("signal", (170, 24, 22), 120), ("chrome", (196, 200, 203), 240)))}
SHINE = {"lamp": 3.0, "tail": 1.0, "brake": 3.0, "turn_left": 2.0, "turn_right": 2.0}
# The last figure of a mesh name is its level of detail, and each level is a node `level_N`: mode.lua shows one at a time.
# Never store distances (lod_in, lod_out) in a file the script moves: the game does not honour them there, so the still wheels of the far levels covered the rolling ones.
LEVELS = (0, 1, 2)


def curve(points):
    """Smooth line through points that never overshoots; a place given twice makes a sharp bend."""
    p = np.array(points, float); cut = [0, *(np.flatnonzero(np.diff(p[:, 0]) <= 1e-9) + 1), len(p)]; parts = [p[a:b] for a, b in zip(cut, cut[1:])]
    def one(q, t): return np.full(np.shape(t), q[0, 1]) if len(q) < 2 else PchipInterpolator(*q.T)(np.clip(t, q[0, 0], q[-1, 0]))
    def f(t):
        t = np.asarray(t, float); y = one(parts[0], t)
        for q in parts[1:]: y = np.where(t >= q[0, 0], one(q, t), y)
        return y
    return f


class Band:
    """A band round half the car: front centre, side, rear centre. q is the way along it in metres."""
    def __init__(b, front, rear, half, corner_f, corner_r, hold=1, at=.5):
        b.front, b.rear, b.half, b.hold, b.at = front, rear, half, hold, at; b.df, b.dr = corner_f[0], corner_r[0]; b.up = [(c[2] if len(c) > 2 else c[0]) - c[0] for c in (corner_f, corner_r)]; b.tab = []
        for d, p, *_ in (corner_f, corner_r):  # round corner: share of the half width and of the depth, by the way along it
            a = np.linspace(0, np.pi / 2, 4000); g, c = np.sin(a) ** (2 / p), 1 - np.cos(a) ** (2 / p); w = np.r_[0, np.cumsum(np.hypot(np.diff(g) * half(at, 1.0), np.diff(c) * d))]; b.tab.append((w, g, c))
        b.a1 = b.tab[0][0][-1]; b.a2 = b.a1 + float(rear(at) - front(at)) - b.df - b.dr; b.end = b.a2 + b.tab[1][0][-1]
    def split(b, q):
        q = np.asarray(q, float); (w, g, c), (v, h, e) = b.tab; f = np.clip(q, 0, b.a1); r = np.clip(b.end - q, 0, v[-1])
        return np.where(q > b.a2, np.interp(r, v, h), np.interp(f, w, g)), np.interp(f, w, c), np.interp(r, v, e), np.clip((q - b.a1) / (b.a2 - b.a1), 0, 1)
    def point(b, q, h, inset=0.0):
        """Half width and distance from the nose at a way q and a height h."""
        g, c, e, m = b.split(q); s0, s1 = b.front(h) + (b.df + b.up[0] * h) * c + inset * (1 - c), b.rear(h) - (b.dr + b.up[1] * h) * e - inset * (1 - e); r0, r1 = b.front(b.at) + b.df, b.rear(b.at) - b.dr; s = r0 + (r1 - r0) * m + (s0 - r0) * (1 - m) ** b.hold + (s1 - r1) * m ** b.hold; s = np.where(m <= 0, s0, np.where(m >= 1, s1, s)); return g * (b.half(h, s) - inset), s
    def face(b, x, h, end, inset=0.0):
        """Distance from the nose of the front or rear skin at a half width x."""
        w, g, c = b.tab[end < 0]; base = b.front(h) if end > 0 else b.rear(h); s = base + end * .05
        for _ in range(6): e = np.interp(np.clip(np.abs(x) / (b.half(h, s) - inset), 0, .9999), g, c); s = base + end * ((b.df + b.up[0] * h if end > 0 else b.dr + b.up[1] * h) * e + inset * (1 - e))
        return s


class Shape:
    def __init__(k, o):
        k.o = o; k.F = o["nose"] + o["axles"] / 2; k.W = o.get("body", o["width"]) / 2; k.r = o["wheel"]; k.R = o.get("arch", k.r * 1.14); k.end = o.get("cab", o["length"]); k.hubs = [h for h in (o["nose"], o["nose"] + o["axles"]) if h < k.end]; k.skins = {}; k.far = [(min(o[n], key=lambda t: g * t[1])[0], s) for n, g, s in (("front", 1, 0), ("back", -1, k.end))]  # where the bumpers reach out most
        k.top, k.sill, k.crown, k.rail, k.dome = (curve(o[n]) for n in ("shoulder", "sill", "crown", "rail", "dome")); k.rf, k.rr = o.get("edge", .035), o.get("roof_edge", .07)
        side, plan, up = curve(o["side"]), curve(o["plan"]), curve(o["pillar"]); a, b, far = o.get("pillar_rear", (0, 1, o["pillar"])); far = curve(far)
        k.wall = Band(curve(o["front"]), curve(o["back"]), lambda y, s: k.W * side(np.clip((y - k.sill(s)) / (k.top(s) - k.sill(s)), 0, 1)) * plan(s), *o["corners"], 5); k.house = Band(curve(o["screen"]), curve(o["rear"]), lambda v, s: (up(v) + (far(v) - up(v)) * np.clip((s - a) / (b - a), 0, 1)) * plan(s), *o["pillars"])
    def round(k, d, r): u = np.clip(r - d, 0, r); return r - np.sqrt(np.maximum(r * r - u * u, 0))  # how far a rounded edge has turned in, d below its top
    def P_wall(k, q, y):
        s = k.wall.point(q, y)[1]
        for _ in range(2): x, s = k.wall.point(q, y, k.round(k.top(s) - y, k.rf))
        return np.stack([x, y + 0 * x, s], -1)
    def P_house(k, q, v):
        s = k.house.point(q, v)[1]
        for _ in range(2): h = k.rail(s) - k.top(s) + .012; x, s = k.house.point(q, v, k.round((1 - v) * h, k.rr))
        return np.stack([x, k.top(s) - .012 + v * h, s], -1)
    def rows_wall(k, q, t, fillet):
        """Heights of the wall at ways q: shares t of the height, then the steps of the rounded edge. Nothing below the wheel openings."""
        y = np.full(len(q), .6); out = []
        for i, a in enumerate((*t, *fillet)):
            for _ in range(5):
                s = k.P_wall(q, y)[:, 2]; top, low = k.top(s), k.sill(s); y = low + a * (top - k.rf - low) if i < len(t) else top - k.rf + k.rf * a
                for c in k.hubs: d = np.abs(s - c); y = np.maximum(y, np.where(d < k.R, k.r + np.sqrt(np.maximum(k.R ** 2 - d * d, 0)), 0))
                y = np.minimum(y, top)
            out.append(y)
        return np.stack(out, 1)
    def skin(k, band, fine):
        """Mesh of a band: ways, heights (metres or shares), places and normals."""
        if (band, fine) in k.skins: return k.skins[band, fine]
        b = getattr(k, band); wall = band == "wall"; q = ways(k, b, fine, wall)
        if wall:
            t = ((0, .1, .26, .42, .56, .7, .84, 1) if "wings" not in k.o else (0, .3, .6, .85, 1), (0, .2, .5, .8, 1), (0, 1))[fine]; t = t if fine < 2 else sorted({*t, *(min(max((y - k.sill(s)) / (k.top(s) - k.rf - k.sill(s)), 0), 1) for y, s in k.far)}); t = sorted({*t, *k.o.get("rows", ())}) if fine < 2 else t; h = k.rows_wall(q, t, [*(np.sin(np.radians([40, 75])), [.9], [])[fine], 1]); g = h.copy(); g[:, -1] -= .0015; P, N = grid(k.P_wall, q, g, .008, .006, 0, 9); P[:, -1, 1] = h[:, -1]; up = .15
        else:
            n = len(q); s = k.P_house(q, np.ones(n))[:, 2]; r = k.rr / (k.rail(s) - k.top(s) + .012); h = np.stack([c * (1 - r) for c in ((0, .25, .5, .75, 1), (0, .5, 1), (0, 1))[fine]] + [1 - r + r * c for c in ((.5, .87), (.7,), ())[fine]] + [np.ones(n)], 1); P, N = grid(k.P_house, q, np.where(h > .9999, 1 - 1e-3, h), .008, .01, 0, .9995); P[:, -1] = k.P_house(q, np.ones(n)); up = .3
        way = np.stack([P[..., 0], np.full(P.shape[:2], up), np.where(q < b.a1, -1.0, np.where(q > b.a2, 1.0, 0))[:, None] + 0 * h], -1); N = N * np.sign((N * way).sum(-1, keepdims=True) + 1e-12); N[0, :, 0] = N[-1, :, 0] = 0; N = N / np.linalg.norm(N, axis=-1, keepdims=True) * [1, 1, -1]
        k.skins[band, fine] = q, h, P, N; return k.skins[band, fine]
    def lid(k, edge, which):
        """Height of a lid at half width x and place s, between the edges that the bands leave."""
        e = edge[np.argsort(edge[:, 2], kind="stable")]; c, n = (k.crown, 2.4) if which == "deck" else (lambda s: k.dome(s) * np.sin(np.pi / 2 * np.clip(np.minimum((s - e[0, 2]) / .45, (e[-1, 2] - s) / .3), 0, 1)) ** .8, 2.2)
        def f(x, s): X, y = np.interp(s, e[:, 2], e[:, 0]), np.interp(s, e[:, 2], e[:, 1]); return y + c(s) * (1 - np.clip(np.abs(x) / np.maximum(X, 1e-3), 0, 1) ** n)
        return f
    def face(k, x, y, end):
        """Place of the front or rear skin at x and height y, on the wall or on the house above it."""
        s = k.wall.face(x, np.minimum(y, .6), end)
        for _ in range(3): s = k.wall.face(x, np.minimum(y, k.top(s) - .002), end, k.round(k.top(s) - y, k.rf))
        u = s
        for _ in range(4): v = (y - k.top(u) + .012) / (k.rail(u) - k.top(u) + .012); u = k.house.face(x, np.clip(v, 0, 1), end)
        return np.where(y > k.top(s), u, s)


def bake(u, h, q, a, P):
    """Place in space of each dot of a band, on the near mesh itself: straight lines stay straight."""
    i = np.clip(np.searchsorted(q, u) - 1, 0, len(q) - 2); w = np.clip((u - q[i]) / (q[i + 1] - q[i]), 0, 1)
    def rows(g): f, t = g[i], g[i + 1]; v = w.reshape(-1, *[1] * (g.ndim - 1)); o = np.empty((len(u), 2 * g.shape[1] - 1, *g.shape[2:])); o[:, ::2] = f + (t - f) * v; o[:, 1::2] = f[:, :-1] + (t[:, 1:] - f[:, :-1]) * v; return o  # and between the rows the diagonals of the triangles
    A, B = rows(a), rows(P)
    return np.stack([np.stack([np.interp(h, x, y) for x, y in zip(A, B[..., c])], 1) for c in range(3)], -1)


class Parts(dict):
    def add(s, name, P, N, UV):
        """Triangles; they are turned to face along their normals."""
        P = np.asarray(P, float).reshape(-1, 3); N = np.broadcast_to(np.asarray(N, float).reshape(-1, 3), P.shape); UV = np.broadcast_to(np.asarray(UV, float).reshape(-1, 2), (len(P), 2)); T = P.reshape(-1, 3, 3); n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        i = np.arange(len(P)).reshape(-1, 3); turn = (n * N.reshape(-1, 3, 3).mean(1)).sum(1) < 0; i[turn] = i[turn][:, ::-1]; i = i[np.linalg.norm(n, axis=1) > 1e-7].ravel(); s.setdefault(name, []).append((P[i], N[i], UV[i]))
    def both(s, name, P, N, UV):
        for g in (1, -1): s.add(name, P * [g, 1, 1], N * [g, 1, 1], UV)
    def sheet(s, name, P, N, UV, both=True):
        i, j = (v.ravel() for v in np.meshgrid(np.arange(P.shape[0] - 1), np.arange(P.shape[1] - 1), indexing="ij")); f = lambda v: np.stack([v[a] for a in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j), (i + 1, j + 1), (i, j + 1))], 1).reshape(-1, v.shape[-1])
        (s.both if both else s.add)(name, f(P), f(N), f(UV))
    def box(s, name, c, size, uv):
        for a in range(3):
            for g in (-1, 1):
                n = np.zeros(3); n[a] = g; u, v = np.eye(3)[(a + 1) % 3], np.eye(3)[(a + 2) % 3]; q = np.array([(n + i * u + j * v) * np.array(size) / 2 + c for i, j in ((-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1))]); s.add(name, q, n, uv(q, a, g) if callable(uv) else uv)
    def egg(s, name, c, size, uv, n=(8, 5), p=.55):
        """Rounded box, for mirrors."""
        a, b = np.meshgrid(np.linspace(0, 2 * np.pi, n[0] + 1), np.linspace(-np.pi / 2, np.pi / 2, n[1] + 1), indexing="ij"); w = lambda v: np.sign(v) * np.abs(v) ** p; D = np.stack([w(np.cos(b)) * w(np.cos(a)), w(np.sin(b)), w(np.cos(b)) * w(np.sin(a))], -1); N = D / np.maximum(np.linalg.norm(D, axis=-1, keepdims=True), 1e-9); s.sheet(name, D * np.array(size) / 2 + c, N, np.broadcast_to(uv, (*a.shape, 2)).copy(), False)


# ---------- the picture ----------
def inside(poly, x, y):
    """Distance to the outline of a polygon, below zero inside."""
    q = np.array(poly, float); d = np.full(x.shape, 9e9); w = np.zeros(x.shape, bool)
    for (ax, ay), (bx, by) in zip(q, np.roll(q, -1, 0)):
        ex, ey = bx - ax, by - ay; px, py = x - ax, y - ay; t = np.clip((px * ex + py * ey) / max(ex * ex + ey * ey, 1e-12), 0, 1); d = np.minimum(d, (px - t * ex) ** 2 + (py - t * ey) ** 2)
        w ^= ((ay > y) != (by > y)) & (px < ex * py / (ey if abs(ey) > 1e-12 else 1e-12))
    return np.where(w, -np.sqrt(d), np.sqrt(d))


def soft(poly, r):
    """Round the corners of a polygon."""
    p = shapely.Polygon(poly).buffer(0); q = p.buffer(-r, quad_segs=5).buffer(2 * r, quad_segs=5).buffer(-r, quad_segs=5) if r else p; q = max(shapely.get_parts(q), key=lambda g: g.area) if not q.is_empty else p; return np.array(q.exterior.coords)[:-1]


class Sheet:
    """Pictures of the wall, the house and the lids, with the place in space of every dot. What is painted is tested against that place."""
    def __init__(p, k):
        p.k = k; o = k.o; W, H = k.wall, k.house; y0 = float(k.sill([0, k.end / 2, k.end]).min()); y1 = float(k.top(np.linspace(0, k.end, 99)).max()); p.y0 = y0; p.high = float((k.rail(np.linspace(0, k.end, 99)) - k.top(np.linspace(0, k.end, 99)))[20:80].mean()) * 1.1; p.cowl, p.boot = float(H.front(0)) + H.df + .06, float(H.rear(0)) - H.dr - .06
        size = {"wall": (W.end, y1 - y0), "house": (H.end, p.high), "bonnet": (p.cowl, k.W), "roof": (float(H.rear(1) - H.front(1)) + .02, k.W), "wheel": (2 * k.r, 2 * k.r), "swatch": (.036 * len(SWATCH), .09), "plate": (.42, .14)}
        if k.end - p.boot > .02: size["boot"] = (k.end - p.boot, k.W)
        if "wings" in o: size["eye"] = (.24, .24)
        if "box" in o: size["box"] = (o["length"] - o["cab"], 2.1)
        for px in range(420, 100, -5):  # as sharp as the sheet allows
            p.at, x, y, h = {}, 2, 2, 0
            for n, (w, v) in sorted(size.items(), key=lambda t: -t[1][1]):
                a, b = int(w * px) + 5, int(v * px) + 5
                if x + a > SIZE[0]: x, y, h = 2, y + h, 0
                p.at[n] = (x, y, a - 5, b - 5); x += a; h = max(h, b)
                if x > SIZE[0] or y + b > SIZE[1]: break
            else: break
        p.px = px; E = lambda b, f, z: np.concatenate([f(np.linspace(0, b.a1, 150), z), f(np.linspace(b.a1, b.a2, 200)[1:-1], z), f(np.linspace(b.a2, b.end, 150), z)]); q = np.linspace(0, W.end, 600); s = k.P_wall(q, np.full(600, .6))[:, 2]
        for _ in range(4): s = k.P_wall(q, k.top(s))[:, 2]
        p.edge = {"deck": k.P_wall(q, k.top(s)), "roof": E(H, k.P_house, 1.0)}; p.lids = {n: k.lid(e, n) for n, e in p.edge.items()}
        p.X, p.Y, p.S, p.q = (np.zeros(SIZE[::-1], "f4") for _ in range(4)); p.zone = np.zeros(SIZE[::-1], "i1")  # 1 wall, 2 house, 3 deck, 4 roof
        for n, (x, y, w, h) in p.at.items():
            u, v = np.meshgrid((np.arange(w + 3) - .5) / px, (h - np.arange(h + 3) + .5) / px); c = (slice(y - 1, y + h + 2), slice(x - 1, x + w + 2))
            if n in ("wall", "house"): q, a, P, _ = k.skin(n, 0); z = 1 + (n == "house"); G = bake(u[0], v[:, 0] + y0 if z == 1 else v[:, 0] / p.high, q, a, P)
            elif n in ("bonnet", "boot", "roof"):
                s, which = np.clip(u, 0, None) + (0 if n == "bonnet" else p.boot if n == "boot" else float(H.front(1))), "roof" if n == "roof" else "deck"; z = 3 + (n == "roof"); G = np.stack([v, p.lids[which](v, s), s], -1)
            else: continue
            G = G.reshape(*u.shape, 3); p.X[c], p.Y[c], p.S[c], p.q[c], p.zone[c] = G[..., 0], G[..., 1], G[..., 2], u, z
        p.rgb = np.zeros((*SIZE[::-1], 3), "f4"); p.body = (p.zone > 0).astype("f4"); p.gloss = np.full(SIZE[::-1], 205, "f4"); p.shade = np.ones(SIZE[::-1], "f4"); p.ends = {1: (W.a1, W.a2), 2: (H.a1, H.a2)}; p.hole = (x := p.at["wheel"])
        front = np.select([p.zone == 1, p.zone == 2], [p.q < W.a1 + .25, p.q < H.a1 * .93], p.S < k.end * .4); rear = np.select([p.zone == 1, p.zone == 2], [p.q > W.a2 - .25, p.q > H.a2 + .07 * (H.end - H.a2)], p.S > k.end * .6)
        p.where = {"front": front, "rear": rear, "side": np.where(p.zone == 2, (p.q > H.a1 * .6) & (p.q < H.end - .6 * (H.end - H.a2)), p.zone > 0), "top": p.zone > 2, "bonnet": p.zone == 3, "screen": p.zone == 2, "wall": p.zone == 1}
    def uv(p, n, u, v):
        x, y, w, h = p.at[n]; return np.stack([(x + np.asarray(u) * p.px) / SIZE[0], (y + h - np.asarray(v) * p.px) / SIZE[1]], -1)
    def swatch(p, k): return p.uv("swatch", .018 + .036 * SWATCH[k][0], .045)
    def axes(p, view): return {"side": (p.S, p.Y), "front": (p.X, p.Y), "rear": (p.X, p.Y), "top": (p.S, p.X), "bonnet": (p.S, p.X), "wall": (p.q, p.Y)}[view]
    def put(p, sel, a, c, gloss=None):
        """Blend a colour in where a is; None darkens the paint instead."""
        if c is None: p.shade[sel] *= 1 - a; return
        b = (1 - a)[:, None]; p.rgb[sel] = p.rgb[sel] * b + np.array(c, float) * a[:, None]; p.body[sel] *= 1 - a
        if gloss is not None: p.gloss[sel] = p.gloss[sel] * (1 - a) + gloss * a
    def fill(p, view, poly, c, gloss=None, r=.01, also=None, grow=0.0, blur=0.0, alpha=1.0, only=None):
        """Paint a polygon seen from one side. `also`: a second outline (view, polygon) that it must lie in as well."""
        q = soft(poly, r); X, Y = p.axes(view); m = .03 + grow + blur; lo, hi = q.min(0) - m, q.max(0) + m; sel = np.nonzero(p.where[view] & (X > lo[0]) & (X < hi[0]) & (Y > lo[1]) & (Y < hi[1]) & (True if only is None else p.zone == only))
        if not len(sel[0]): return
        d = inside(q, X[sel], Y[sel]) - grow
        if also: A, B = p.axes(also[0]); d = np.maximum(d, inside(soft(also[1], r), A[sel], B[sel]) - grow)
        p.put(sel, np.clip(.5 - d / max(1 / p.px, blur), 0, 1) * alpha, c, gloss)
    def line(p, view, pts, w=.008, c=None, gloss=None, alpha=.72, only=None): a = shapely.LineString(pts).buffer(w / 2, cap_style="round", join_style="round", quad_segs=3); p.fill(view, np.array(a.exterior.coords)[:-1], c, gloss, 0, alpha=alpha, only=only)
    def disc(p, view, x, y, r, c, gloss=None, **k): a = np.linspace(0, 2 * np.pi, 20, endpoint=False); p.fill(view, np.c_[x + r * np.cos(a), y + r * np.sin(a)], c, gloss, 0, **k)
    def glass(p, view, poly, r=.03, frame=.018, tone=1.0, only=2, seal=(15, 16, 17)):
        """A window: black seal round a dark pane that is a little paler at the bottom."""
        p.fill(view, poly, seal, 90, r, grow=frame, only=only); p.fill(view, poly, tuple(v * tone for v in (17, 21, 24)), 255, r, only=only); q = np.array(poly); lo, hi = q.min(0), q.max(0); m = lo[1] + (hi[1] - lo[1]) * .42
        part = shapely.Polygon(soft(poly, r)).buffer(-.02) & shapely.box(lo[0], lo[1], hi[0], m)
        for g in shapely.get_parts(part):
            if g.area > .002: p.fill(view, np.array(g.exterior.coords)[:-1], tuple(v * tone for v in (38, 44, 47)), 255, 0, only=only, blur=.07, alpha=.8)
    def screen(p, end, v0=.03, v1=.9, pillar=.055, wipers=2, v_black=.0, tone=1.0):
        """Windscreen or rear window, laid out along the band, so that the pillars keep their width."""
        H = p.k.house; u = p.q if end > 0 else H.end - p.q; w = (H.a1 if end > 0 else H.end - H.a2) * .88 - pillar; v = (p.rows_v()); hi = p.high; sel = np.nonzero((p.zone == 2) & (u < w + .1)); a, b = u[sel], v[sel] * hi; lean = .05 * (v[sel] - .5)
        box = lambda g, y0, y1: np.maximum(np.maximum(a - w + lean - g, 0), 0) + np.maximum(np.maximum(y0 * hi - g - b, b - y1 * hi - g), 0) + np.minimum(np.maximum.reduce([a - w + lean - g, y0 * hi - g - b, b - y1 * hi - g]), 0); f = lambda d, s=1 / p.px: np.clip(.5 - d / s, 0, 1)
        p.put(sel, f(box(.02, v0, v1)), (15, 16, 17), 90); p.put(sel, f(box(0, v0, v1)), tuple(c * tone for c in (18, 22, 25)), 255); p.put(sel, f(box(-.05, v0 + .04, v0 + (v1 - v0) * .5), .1) * .7, tuple(c * tone for c in (40, 47, 50)), 255)
        if end > 0: p.put(sel, f(box(-.0, v1 - .1, v1), .03) * .5, (30, 52, 50), 255)
        for i in range(wipers):  # dark arms lying low on the glass
            x0, x1 = ((.04, .52), (.5, w - .06))[i] if end > 0 else (0, .3); t = np.clip((a - x0) / (x1 - x0), 0, 1); d = np.hypot(a - (x0 + t * (x1 - x0)), b - (v0 * hi + .03 + .05 * t)); p.put(sel, f(d - .009), (8, 8, 9), 30)
    def rows_v(p): x, y, w, h = p.at["house"]; return np.clip((h - (np.arange(SIZE[1])[:, None] - y) - .5) / p.px / p.high, 0, 1) * np.ones((1, SIZE[0]))
    def wheel(p, draw):
        """The wheel seen from outside: draw gets distance (1 at the tread) and angle, and gives colour and gloss."""
        x, y, w, h = p.at["wheel"]; u, v = np.meshgrid((np.arange(w + 2) + .5) / w * 2 - 1, (np.arange(h + 2) + .5) / h * 2 - 1); c, g = draw(np.hypot(u, v), np.arctan2(v, u)); p.rgb[y:y + h + 2, x:x + w + 2], p.gloss[y:y + h + 2, x:x + w + 2] = c, g; p.body[y:y + h + 2, x:x + w + 2] = 0
    def finish(p, text="TRAFEGO"):
        from PIL import Image, ImageDraw, ImageFont
        x, y, w, h = p.at["swatch"]
        for n, (i, c, g) in SWATCH.items(): a = (slice(y, y + h), slice(x + int(.036 * i * p.px), x + int(.036 * (i + 1) * p.px))); p.rgb[a] = c or 0; p.body[a] = c is None; p.gloss[a] = g
        x, y, w, h = p.at["plate"]; im = Image.new("RGB", (w * 4, h * 4), (20, 20, 22)); d = ImageDraw.Draw(im); m = .008 * p.px * 4; d.rounded_rectangle((m, m, w * 4 - m, h * 4 - m), m * 2, fill=(236, 236, 232)); d.rectangle((m, m * 1.5, w * 4 - m, h * .27 * 4), fill=(24, 58, 142)); f = ImageFont.truetype(buses.FONTS + "bahnschrift.ttf", int(h * 4 * .68)); d.text((w * 2, h * 4 * .63), text, (26, 26, 30), f, anchor="mm")
        p.rgb[y:y + h, x:x + w] = np.asarray(im.resize((w, h), Image.LANCZOS), float); p.body[y:y + h, x:x + w] = 0; p.gloss[y:y + h, x:x + w] = 110
        if "eye" in p.at:  # round head lamp, and the same place squeezed for the rear: see eyes()
            x, y, w, h = p.at["eye"]; u, v = np.meshgrid((np.arange(w + 2) + .5) / w * 2 - 1, 1 - (np.arange(h + 2) + .5) / h * 2); r = np.hypot(u, v); a = (slice(y, y + h + 2), slice(x, x + w + 2)); c = np.where((r > .76)[..., None], (198, 202, 205), (150 + 34 * np.cos(u * 60) + 40 * v)[..., None] + np.array([0, 4, 7])); p.rgb[a] = np.where((np.abs(r - .76) < .03)[..., None], 20, c); p.gloss[a] = 245; p.body[a] = 0
        if "box" in p.at: x, y, w, h = p.at["box"]; a = (slice(y - 1, y + h + 3), slice(x - 1, x + w + 3)); u = np.arange(w + 4) / p.px; v = np.arange(h + 4)[:, None] / p.px; p.rgb[a] = (np.where(u % .55 < .012, .82, 1.0) * np.where((v < .07) | (v > 1.98), .62, 1.0))[..., None] * 226; p.body[a] = 0; p.gloss[a] = 90  # panels between rails
        low = np.clip((p.Y - .2) / .5, 0, 1); p.shade *= np.where(p.zone == 1, .8 + .2 * low, 1); p.rgb *= np.where(p.zone == 1, .85 + .15 * low, 1)[..., None]
        for n in ("X", "Y", "S", "q", "zone", "where"): delattr(p, n)  # big, and no longer needed
    def colours(p, c): return p.rgb + (p.body * p.shade)[..., None] * np.array(c, "f4"), p.gloss


# ---------- the mesh ----------
def steps(a, b, n): return np.linspace(a, b, n + 1)


def ways(k, band, fine, arches=True):
    """Where to cut a band across: closer where it bends, and round the wheel openings."""
    n, m, r = ((9, 10, 8), (6, 5, 5), (3, 1, 3))[fine]; out = [[0, band.a1, band.a2, band.end]]
    for (w, g, c), at in ((band.tab[0], lambda v: v), (band.tab[1], lambda v: band.end - v)):
        turn = np.unwrap(np.arctan2(np.gradient(c * (band.df if at(1) == 1 else band.dr)), np.gradient(g * k.W))); j = w / w[-1] * .9 + np.abs(turn - turn[0]) / np.pi * 2 * 1.3; out.append(at(np.interp(np.linspace(0, j[-1], n + 1), j, w)))
    out.append(steps(band.a1, band.a2, m)); g = (.012, .03, .06)[fine]; q = np.unique(np.concatenate(out)); q = q[np.r_[True, np.diff(q) > g]]; q[-1] = band.end
    if arches:
        w = np.linspace(0, band.end, 3000); A = []; n = (13, 9, 5)[fine] if "wings" not in k.o else (5, 5, 3)[fine]  # wings hide the opening
        for c in k.hubs:
            for a in np.linspace(0, np.pi, n): A.append(np.interp(c - k.R * np.cos(a) * .9995, k.P_wall(w, np.full(3000, max(k.r + k.R * np.sin(a), .3)))[:, 2], w))
            A += [A[-n] - .003, A[-1] + .003]  # the edge of the opening stands upright
        A = np.sort(A) if A else np.array([-9.0]); q = np.sort(np.r_[q[np.abs(q[:, None] - A).min(1) > g], A[A >= 0]])
    else:
        t = np.linspace(float(band.front(1)) + .45, float(band.rear(1)) - .3, 99); cuts = [*k.o.get("cuts", ()), *([t[np.argmax(k.rail(t) + k.dome(t))]] if fine == 2 else [])]  # far away the highest place of the roof would get lost
        if cuts: w = np.linspace(0, band.end, 3000); A = np.interp(cuts, k.P_house(w, np.full(3000, .9))[:, 2], w); q = np.sort(np.r_[q[np.abs(q[:, None] - A).min(1) > g], A])
    return q


def grid(f, q, h, dq, dh, lo, hi):
    """Points and normals of a band."""
    Q = np.broadcast_to(q[:, None], h.shape); g = lambda a, b: f(a.ravel(), b.ravel()).reshape(*h.shape, 3); P = g(Q, h); u = g(np.minimum(Q + dq, q[-1]), h) - g(np.maximum(Q - dq, 0), h); w = g(Q, np.minimum(h + dh, hi)) - g(Q, np.maximum(h - dh, lo)); N = np.cross(w, u); N /= np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-12)
    return P, N


def body(d, k, p, fine):
    """Skin, wheel housings and floor."""
    z = lambda P: P * [1, 1, -1] + [0, 0, k.F]; H = k.house; q, a, W, N = k.skin("wall", fine); d.sheet("paint", z(W), N, p.uv("wall", np.broadcast_to(q[:, None], a.shape), a - p.y0)); h, v, R, M = k.skin("house", fine); d.sheet("paint", z(R), M, p.uv("house", np.broadcast_to(h[:, None], v.shape), v * p.high))
    def lid(E, NE, name, which, s0, s1, off):
        s1 = max(s1, E[E[:, 2] > s1, 2].min(initial=99)) if fine == 2 and s1 < 99 else s1  # far away the cuts are wide: the bonnet must still reach under the glass
        sel = (E[:, 2] >= s0) & (E[:, 2] <= s1); E, NE = E[sel], NE[sel]; f = p.lids[which]; w = np.array(((1, .9, .7, .4, 0), (1, .75, 0), (1, 0))[fine]); x = E[:, :1] * w; s = np.repeat(E[:, 2:], len(w), 1); h = f(x, s); h[:, 0] = E[:, 1]; e = .01; n = np.stack([-(f(x + e, s) - f(x - e, s)) / (2 * e), np.ones_like(x), (f(x, s + e) - f(x, s - e)) / (2 * e)], -1); n[:, 0] = NE; n[:, -1, 0] = 0; n /= np.linalg.norm(n, axis=2, keepdims=True)
        d.sheet("paint", z(np.stack([x, h, s], -1)), n, p.uv(name, s - off, x))
    lid(W[:, -1], N[:, -1], "bonnet", "deck", 0, p.cowl, 0); lid(R[:, -1], M[:, -1], "roof", "roof", 0, 99, float(H.front(1)))
    if "boot" in p.at: lid(W[:, -1], N[:, -1], "boot", "deck", p.boot, 99, p.boot)
    dark = p.swatch("black"); S, X = W[:, 0, 2], W[:, 0, 0]; low = float(k.sill(k.end / 2))
    for c in k.hubs if "wings" not in k.o else ():  # wheel housings, from the edge of the opening inwards
        t = np.arcsin(np.clip((float(k.sill(c)) + .02 - k.r) / k.R, -.9, 0)); a = np.linspace(t, np.pi - t, (11, 7, 4)[fine]); y = k.r + (k.R + .002) * np.sin(a); s = c - (k.R + .002) * np.cos(a); q = np.interp(s, W[len(W) // 8:-len(W) // 8, 0, 2], k.skin("wall", fine)[0][len(W) // 8:-len(W) // 8]); i = k.W * .5; x = k.P_wall(q, y)[:, 0] - .006
        g = np.stack([np.c_[x, y, s], np.c_[np.full(len(a), i), y, s]], 1); n = np.stack([0 * a, -np.sin(a), np.cos(a)], 1)[:, None].repeat(2, 1); d.sheet("plain", z(g), n * [1, 1, -1], np.broadcast_to(dark, (*g.shape[:2], 2)))
        d.both("plain", z(np.stack([np.tile([i, k.r, c], (len(a) - 1, 1)), g[:-1, 1], g[1:, 1]], 1).reshape(-1, 3)), np.tile([1.0, 0, 0], (3 * len(a) - 3, 1)), dark)
    j = np.unique(np.linspace(0, len(S) - 1, (17, 9, 5)[fine]).astype(int)); x = np.where(np.min([np.abs(S[j] - c) for c in k.hubs], 0) < k.R, k.W * .5, X[j] - .01); y = k.sill(S[j]) + .012; g = np.stack([np.c_[-x, y, S[j]], np.c_[x, y, S[j]]], 1); d.sheet("plain", z(g), np.broadcast_to([0, -1.0, 0], g.shape), np.broadcast_to(dark, (*g.shape[:2], 2)), False)
    d.box("plain", (0, low + .1, k.F - k.end / 2), (k.W, .16, k.end - .9), dark)


def wheels(k, p, fine):
    """Tyre and rim of each wheel, round its own middle: name, place, parts."""
    n = (18, 12, 8)[fine]; r = k.r; rim = k.o.get("rim", .66); prof = np.array([(-.17, .8), (-.165, .96), (-.14, 1), (-.03, 1), (-.008, .965), (0, .86), (-.006, rim + .03), (-.022, rim - .01), (-.03, rim * .6), (-.02, .16), (-.018, 0)] if fine == 0 else [(-.16, .9), (-.15, 1), (-.02, 1), (-.005, .8), (-.02, 0)]); a = np.linspace(0, 2 * np.pi, n + 1); out = []
    for name, g, z in (("LF", 1, 1), ("RF", -1, 1), ("LR", 1, -1), ("RR", -1, -1)):
        P = np.stack([np.repeat(prof[:, :1] * g, n + 1, 1), prof[:, 1:] * r * np.cos(a), prof[:, 1:] * r * np.sin(a)], 2); e = np.gradient(prof * [1, r], axis=0); q = np.c_[-e[:, 1], e[:, 0]]; q[0] = [-1, .2]; q[-1] = [1, 0]; N = np.stack([np.repeat(q[:, :1] * g, n + 1, 1), q[:, 1:] * np.cos(a), q[:, 1:] * np.sin(a)], 2)
        w = Parts(); w.sheet("paint", P, N, p.uv("wheel", r + P[..., 2] * .995, r + P[..., 1] * .995), False); out.append((f"WHEEL_{name}", (g * (k.W * k.o.get("track", .985) - .02), r, z * k.o["axles"] / 2), w))
    return out


def patch(d, k, name, poly, end, uv, step, off=.006, both=True, fine=0):
    """A thin piece lying on the front or rear skin, in x and height. The lit lamps are such pieces; the script shows them when they shine."""
    off += .012 * fine; g = shapely.Polygon(soft(poly, .008)); x0, y0, x1, y1 = g.bounds; tri = []
    for a in np.arange(x0, x1, step):
        for b in np.arange(y0, y1, step * 1.5): tri += [np.array(t.exterior.coords)[:3] for c in shapely.get_parts(g & shapely.box(a, b, a + step, b + step * 1.5)) if c.area > 1e-6 for t in shapely.get_parts(shapely.constrained_delaunay_triangles(c))]
    T = np.array(tri); x, y = T[..., 0], T[..., 1]; e = .004; f = lambda a, b: k.face(np.abs(a), b, end); n = np.stack([(f(x + e, y) - f(x - e, y)) / (2 * e) * end, (f(x, y + e) - f(x, y - e)) / (2 * e) * end, np.ones_like(x)], -1); n[..., :2] = np.clip(n[..., :2], -3, 3); n /= np.linalg.norm(n, axis=-1, keepdims=True); n[..., 2] *= end; P = np.stack([x, y, k.F - f(x, y)], -1) + n * off; P[..., 2] = np.clip(P[..., 2], k.F - k.o["length"] - .014, k.F + .014); u = uv(x, y) if callable(uv) else uv
    (d.both if both else d.add)(name, P.reshape(-1, 3), n.reshape(-1, 3), np.broadcast_to(u, (*x.shape, 2)).reshape(-1, 2))


def lights(d, k, p, fine):
    o = k.o; step = (.09, .16)[fine]
    for name, end, poly in o["lit"]:
        c = {"lamp": "white", "turn": "amber"}.get(name, "red")
        if name == "turn":
            for g, n in ((1, "turn_left"), (-1, "turn_right")): patch(d, k, n, [(g * a, b) for a, b in poly], end, p.swatch(c), step, both=False, fine=fine)
        else: patch(d, k, name, poly, end, p.swatch(c), step, both=min(a for a, _ in poly) >= 0, fine=fine)
    for end, h in ((1, o["plates"][0]), (-1, o["plates"][1]))[:1 if "box" in o else 2]:
        if h: patch(d, k, "paint", [(-.2, h - .065), (.2, h - .065), (.2, h + .065), (-.2, h + .065)], end, lambda x, y, end=end, h=h: p.uv("plate", .21 + end * x, .07 + y - h), .11, .014, False, fine)


def extras(d, k, p, fine):
    """Mirrors, roof bars, exhaust, and the box of a truck."""
    o = k.o; s, y, (w, h, l), c = o["mirror"]; n = ((8, 5), (5, 3))[fine]
    for g in (1, -1):
        x = float(k.P_wall(np.array([np.interp(s, k.P_wall(np.linspace(0, k.wall.end, 500), np.full(500, .6))[:, 2], np.linspace(0, k.wall.end, 500))]), np.array([float(k.top(s)) - k.rf]))[0, 0]) + w * .42; d.egg("paint", (g * x, y, k.F - s), (w, h, l), p.swatch(c), n); d.box("plain", (g * (x - w * .5), y - h * .3, k.F - s), (w * .5, .035, .05), p.swatch("black"))
        if fine == 0: d.add("paint", np.array([(g * (x + a * w * .36), y + b * h * .32, k.F - s - l / 2 - .002) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1))]), (0, 0, -1), p.swatch("mirror"))
    for q in o.get("bars", ()): x, y, a, b = q; [d.box("plain", (g * x, y, k.F - (a + b) / 2), (.03, .04, b - a), p.swatch("dark")) for g in (1, -1)]
    for name, (x, y, s), size, c in o.get("bits", ()):  # small rounded pieces: horns of the bumper, indicators that stand on the skin
        for g in (1, -1) if x else (1,): d.egg({"turn": "turn_left" if g > 0 else "turn_right"}.get(name, name), (g * x, y, k.F - s), size, p.swatch(c), ((6, 4), (4, 2))[fine])
    if "box" in o: box(d, k, p, fine)


def bumpers(d, k, p, fine):
    """Blades that stand in front of the body: half width and distance from the end, then the middle height and the height."""
    for g, (line, y, h) in zip((1, -1), k.o["bumpers"]):
        q = np.array(line)[((slice(None)), slice(None), [0, 2, -2, -1])[fine]]; c = np.array([(.5, -.5), (.12, -.38), (0, 0), (.12, .38), (.5, .5), (1, .4)] if fine == 0 else [(.5, -.5), (0, 0), (.5, .5)]) * [.07, h]
        e = k.F if g > 0 else k.F - k.o["length"]; t = np.gradient(q, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True); w = np.gradient(c, axis=0); w /= np.linalg.norm(w, axis=1, keepdims=True); P = np.stack([q[:, :1] - c[:, 0] * t[:, 1:], y + np.broadcast_to(c[:, 1], (len(q), len(c))), e - g * (q[:, 1:] + c[:, 0] * t[:, :1])], -1)
        N = np.stack([t[:, 1:] * w[:, 1], np.broadcast_to(-w[:, 0], P.shape[:2]), g * t[:, :1] * w[:, 1]], -1); d.sheet("paint", P, N, np.broadcast_to(p.swatch("chrome"), (*P.shape[:2], 2)))
        for x in (-.36, .36)[:0 if fine == 2 else 2]: d.box("plain", (x, y, e - g * .15), (.05, .04, .2), p.swatch("black"))
        if g > 0 and fine < 2: x, v = np.array([(-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1)]).T; d.add("paint", np.c_[x * .2, y - .045 + v * .065, 0 * x + e + .006], (0, 0, 1), p.uv("plate", .21 + x * .2, .07 + v * .065))  # the front plate hangs on the blade


def wings(d, k, p, fine):
    """Separate wings over the wheels of an old car, its running boards and the round lamps on the wings. A wing bends from its outline on the body (way from the axle, height, half width there) to the edge of the wheel opening."""
    z = lambda P: P * [1, 1, -1] + [0, 0, k.F]; body, dark = p.swatch("body"), p.swatch("black"); R = k.o["opening"]; same = lambda g, uv: np.broadcast_to(uv, (*g.shape[:2], 2))
    for hub, (out, line) in zip(k.hubs, k.o["wings"]):
        q = np.array(line); way = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q[:, :2], axis=0), axis=1))]; O = PchipInterpolator(way / way[-1], q)
        def f(t, a): o = O(t); v = o[..., :2] - [0, k.r]; A = v / np.linalg.norm(v, axis=-1, keepdims=True) * R; g, h = np.sin(a) ** .8, np.cos(a) ** .8; e = A + (v - A) * h[..., None]; return np.stack([o[..., 2] + (out - o[..., 2]) * g, e[..., 1] + k.r, e[..., 0] + hub], -1)
        t, a = np.meshgrid(np.linspace(0, 1, (15, 9, 5)[fine]), np.linspace(0, np.pi / 2, (7, 4, 3)[fine]), indexing="ij"); P = f(t, a); e = 2e-3; m = lambda v, hi: np.clip(v, 0, hi); N = np.cross(f(m(t + e, 1), a) - f(m(t - e, 1), a), f(t, m(a + e, np.pi / 2)) - f(t, m(a - e, np.pi / 2))); N /= np.linalg.norm(N, axis=-1, keepdims=True)
        N *= np.sign((N * np.stack([np.sin(a), (P[..., 1] - k.r) * np.cos(a), (P[..., 2] - hub) * np.cos(a)], -1)).sum(-1, keepdims=True)); d.sheet("paint", z(P), N * [1, 1, -1], same(P, body))
        A = P[:, -1]; i = A * [0, 1, 1] + [.3, 0, 0]; G = np.stack([A, i], 1); n = (np.array([0, k.r, hub]) - A) * [0, 1, 1]; n = n / np.linalg.norm(n, axis=1, keepdims=True); d.sheet("plain", z(G), np.stack([n, n], 1) * [1, 1, -1], same(G, dark)); d.both("plain", z(np.stack([np.tile([.3, k.r, hub], (len(A) - 1, 1)), i[:-1], i[1:]], 1).reshape(-1, 3)), np.array([1.0, 0, 0]), dark)
    a, b, x0, x1, y = k.o["boards"]
    for g in (1, -1)[:0 if fine == 2 else 2]: d.box("plain", (g * (x0 + x1) / 2, y, k.F - (a + b) / 2), (x1 - x0, .045, b - a), p.swatch("dark"))
    if fine < 2: eyes(d, k, p, fine)


def eyes(d, k, p, fine):
    """Lamps of the wings: domed rounds on a short neck. Middle, half width and half height, lean backwards and outwards."""
    a = np.linspace(0, 2 * np.pi, (11, 8)[fine])
    def dome(name, end, c, size, lean, rings, uv, sides=(1, -1)):
        f = np.array([lean[1], lean[0], end]); f /= np.linalg.norm(f); u = np.array([0, 1, 0]) - f * f[1]; u /= np.linalg.norm(u); r = np.cross(u, f); C = np.array([c[0], c[1], k.F - c[2]]); q = np.array(rings)
        X, Y = q[:, :1] * np.cos(a), q[:, :1] * np.sin(a); P = C + X[..., None] * size[0] * r + Y[..., None] * size[1] * u + q[:, 1][:, None, None] * f; s = np.gradient(q * [np.mean(size), 1], axis=0); N = (np.cos(a)[None, :, None] * r + np.sin(a)[None, :, None] * u) * -s[:, 1][:, None, None] * np.sign(s[:, 0].sum()) + np.abs(s[:, 0])[:, None, None] * f; N /= np.linalg.norm(N, axis=-1, keepdims=True)
        for g in sides: d.sheet(name, P * [g, 1, 1], N * [g, 1, 1], uv(X * .118, Y * .118) if callable(uv) else np.broadcast_to(uv, (*X.shape, 2)).copy(), False)
    c, size, lean = k.o["eyes"][0]; dome("paint", 1, c, size, lean, [(1.04, -.14), (1.03, -.01)], p.swatch("body")); dome("paint", 1, c, size, lean, [(1.03, -.01), (.8, .014), (.4, .03), (.0, .036)], lambda u, v: p.uv("eye", .12 + u, .12 + v)); dome("lamp", 1, c, size, lean, [(.7, .024), (0, .043)], p.swatch("white"))
    c, size, lean = k.o["eyes"][1]; dome("paint", -1, c, size, lean, [(1.12, -.10), (1.06, .0), (.96, .008)], p.swatch("body"))
    for name, colour, lo, hi, off in (("tail", "red", -1, -.35, .02), ("brake", "red", -.35, .25, .02), ("turn", "amber", .25, 1, .02)):  # bands across an oval, one over the other
        y = np.linspace(lo, hi, (4, 2)[fine]); w = np.sqrt(np.clip(1 - y * y, 0, 1)) * .96; x = np.linspace(-1, 1, (5, 3)[fine]); X = w[:, None] * x; Y = np.broadcast_to(y[:, None] * .96, X.shape); f = np.array([lean[1], lean[0], -1.0]); f /= np.linalg.norm(f); u = np.array([0, 1, 0]) - f * f[1]; u /= np.linalg.norm(u); r = np.cross(u, f); lift = .03 * (1 - X ** 2 - Y ** 2) + .006
        for mesh, o in (("paint", 0), (name, .004)):
            P = np.array([c[0], c[1], k.F - c[2]]) + X[..., None] * size[0] * r + Y[..., None] * size[1] * u + (lift + o)[..., None] * f; N = f + X[..., None] * r * .5 + Y[..., None] * u * .4; N /= np.linalg.norm(N, axis=-1, keepdims=True)
            for g in (1, -1): d.sheet({"turn": "turn_left" if g > 0 else "turn_right"}.get(mesh, mesh), P * [g, 1, 1], N * [g, 1, 1], np.broadcast_to(p.swatch({"red": "signal"}.get(colour, colour) if mesh == "paint" else colour), (*X.shape, 2)).copy(), False)


def box(d, k, p, fine):
    """The load box of a truck with its frame, skirts and lamps, behind the cab."""
    o = k.o; z1, z0, lo, hi = k.F - o["cab"] - .12, k.F - o["length"], .95, o["height"]; c = (z0 + z1) / 2; w = o["width"]
    d.box("paint", (0, (lo + hi) / 2, c), (w, hi - lo, z1 - z0), lambda q, a, g: p.uv("box", (k.F - q[:, 2]) - o["cab"] - .1, (q[:, 1] - lo) / (hi - lo) * 2.05 + .02) if a == 0 else p.uv("box", (q[:, 0] + w / 2) * .98 + .02, (q[:, 1] - lo) / (hi - lo) * .03 + .01) * 0 + p.swatch("box"))
    d.box("plain", (0, .8, c + .3), (.86, .24, z1 - z0 + .5), p.swatch("black")); d.box("plain", (0, .56, z0 + .1), (w * .92, .12, .07), p.swatch("signal"))
    for g in (1, -1): d.box("plain", (g * w * .36, .7, c + .1), (.4, .36, .8), p.swatch("dark")); d.box("plain", (g * (w / 2 - .17), .62, k.F - o["nose"] - o["axles"] - k.r * 1.5), (.3, .5, .03), p.swatch("black"))
    d.box("plain", (0, (lo + hi) / 2, z0 + .002), (.025, hi - lo - .1, .012), p.swatch("dark"))
    def flat(name, x, y, w, h, uv, out=.008): u, v = np.array([(-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1)]).T / 2; d.add(name, np.c_[x + u * w, y + v * h, 0 * u + z0 - out], (0, 0, -1), uv if np.ndim(uv) == 1 else p.uv("plate", .21 - u * w, .07 + v * h))
    flat("paint", 0, .72, .4, .13, [[0]])
    for g in (1, -1):
        d.box("plain", (g * .78, .76, z0 + .03), (.44, .15, .06), p.swatch("black"))
        for name, x, c, t in (("tail", .92, "red", "signal"), ("brake", .78, "red", "signal"), ("turn_left" if g > 0 else "turn_right", .64, "amber", "amber")):
            flat("paint", g * x, .76, .12, .12, p.swatch(t), .002)
            if fine < 2: flat(name, g * x, .76, .11, .11, p.swatch(c))


def node(name, mat, tris):
    """One mesh, without the triangles that shrink to a line when equal points are joined."""
    n = buses.node(name, mat, tris); i = np.frombuffer(n["indices"], "<u2").reshape(-1, 3); return n | {"indices": i[(i[:, 0] != i[:, 1]) & (i[:, 1] != i[:, 2]) & (i[:, 2] != i[:, 0])].tobytes()}


def roller(path, levels, spot, rgb, gloss):
    """A left wheel round its own middle, outside towards +x, as a file of its own; the script turns it round for the right side."""
    f = lambda a: np.asarray(Image.fromarray(np.clip(a, 0, 255).astype("u1")).resize((256, 256), Image.LANCZOS), float); g = f(gloss); flat, one = dds(np.full((8, 8, 3), (128, 128, 255.0))), dds(np.full((8, 8, 3), 255.0)); name = path.stem; mats = buses.MATS
    m = buses.material("paint", "ksPerPixelMultiMap"); m["samples"] = [(a, b, f"{name}_{c[4:]}") for a, b, c in m["samples"]]; buses.MATS = {"paint": m}
    kids = [node(f"wheel_{n}", "paint", [(P, N, spot(UV)) for P, N, UV in t]) | {"lod_in": 0.0, "lod_out": 0.0} for n, t in enumerate(levels)]; buses.MATS = mats
    path.write_bytes(kn5.dumps({"version": 5, "extra": None, "textures": [(1, f"{name}_{n}.dds", t) for n, t in (("d", dds(f(rgb))), ("m", dds(np.dstack([g * .8, g, g * .7]))), ("n", flat), ("w", one))], "materials": [m], "root": buses.group(name, kids)}))


def make(kind, out):
    """All files of one vehicle: three levels in one file, shared by its colours, and its wheel."""
    import car_models
    o = car_models.KINDS[kind]; k = Shape(o); p = Sheet(k); o["look"](p); p.finish(); flat, one = dds(np.full((8, 8, 3), (128, 128, 255.0))), dds(np.full((8, 8, 3), 255.0))
    mats = [buses.material("paint", "ksPerPixelMultiMap"), buses.material("plain", "ksPerPixel", ksSpecular=.06)] + [buses.material(n, "ksPerPixel", ksEmissive=v) for n, v in SHINE.items()]; buses.MATS = {m["name"]: m for m in mats}; near, spin = [], []
    for fine in LEVELS:
        d = Parts(); body(d, k, p, fine); rims = wheels(k, p, fine)
        if fine < 2: lights(d, k, p, fine); extras(d, k, p, fine)
        elif "box" in o: box(d, k, p, fine)
        for n, f in (("bumpers", bumpers), ("wings", wings)):
            if n in o: f(d, k, p, fine)
        still = [(P + c, N, UV) for _, c, w in rims for P, N, UV in w["paint"]]
        if fine: d["paint"] += d.pop("plain", []) + (still if fine == 2 else [])  # from here on all in one piece: every piece costs time
        near += [node(f"{n}_{fine}", n, v) | {"flags": (int(n == "paint" and fine < 2), 1, 0)} for n, v in d.items()]
        if fine == 1: near.append(node("rims_1", "paint", still))  # shown while the rolling wheels are not
        if fine < 2: spin.append(rims[0][2]["paint"])
    x, y, w, h = p.at["wheel"]; roller(out / f"{kind}_wheel.kn5", spin, lambda uv: (uv * SIZE - (x, y)) / (w, h), p.rgb[y:y + h, x:x + w], p.gloss[y:y + h, x:x + w])
    root = [buses.group(f"level_{a}", [n for n in near if level(n) == a]) for a in LEVELS]; (out / "show").mkdir(exist_ok=True); g = p.gloss[::2, ::2]
    for colour in o["colours"]:
        img, _ = p.colours(car_models.COLOURS[colour]); T = [(1, f"{kind}_{colour}_{n}.dds", t) for n, t in (("d", dds(img)), ("m", dds(np.dstack([g * .8, g, g * .7]))), ("n", flat), ("w", one))]; M = [m | {"samples": [(a, b, f"{kind}_{colour}_{c[4:]}") for a, b, c in m["samples"]]} for m in mats]
        f = {"version": 5, "extra": None, "textures": T, "materials": M, "root": buses.group(kind, root)}; (out / f"{kind}_{colour}.kn5").write_bytes(kn5.dumps(f))
        (out / "show" / f"{kind}_{colour}.kn5").write_bytes(kn5.dumps(f | {"root": buses.group(kind, [n for n in near if level(n) == 0] + [node(f"{n}_0", "paint", [(P + c, N, UV) for P, N, UV in w["paint"]]) for n, c, w in wheels(k, p, 0)])}))  # one flat model to look at
    print(f"{kind}: {count(f)} triangles, {p.px} dots per metre, {len(o['colours'])} colours of {(out / f'{kind}_{colour}.kn5').stat().st_size / 1e6:.1f} MB", flush=True)


# ---------- table and check ----------
def meshes(n, at=(0, 0, 0)):
    """Meshes of a file with their place."""
    at = np.add(at, n["matrix"][12:15]) if n["type"] == 1 else at
    if n["type"] == 2: yield n, np.frombuffer(n["vertices"], "<f4").reshape(-1, 11), at
    for c in n["children"]: yield from meshes(c, at)


def inside_out(n, v):
    """Triangles whose corners run against their normals: the game does not draw them, Blender does."""
    t = v[np.frombuffer(n["indices"], "<u2").reshape(-1, 3)]; c = np.cross(t[:, 1, :3] - t[:, 0, :3], t[:, 2, :3] - t[:, 0, :3]); return int((((c * t[:, :, 3:6].mean(1)).sum(1) < 0) & (np.linalg.norm(c, axis=1) > 2e-5)).sum())


def level(n): return int(n["name"][-1])


def count(f): return [sum(len(n["indices"]) // 6 for n, _, _ in meshes(f["root"]) if level(n) == a) for a in LEVELS]


def table(path):
    """Sizes for the driving, from the same numbers as the models."""
    import car_models
    row = lambda k, files, wheels, **v: f"  {{id = '{k}', files = {{{', '.join(repr(f) for f in files)}}}, wheels = {{{wheels[0]!r}, {wheels[1]!r}}}, " + ", ".join(f"{a} = {b:g}" for a, b in v.items()) + "},"
    rows = [row(k, [f"{k}_{c}" for c in o["colours"]], (f"{k}_wheel",) * 2, track=round(Shape(o).W * o.get("track", .985) - .02, 3), track_rear=round(Shape(o).W * o.get("track", .985) - .02, 3), length=o["length"], width=o["width"], height=o["height"], axles=o["axles"], nose=o["nose"], wheel=round(o["wheel"], 3), share=o["share"], pull=o.get("pull", 1.6), pace=o.get("pace", 1)) for k, o in car_models.KINDS.items()]
    tall = lambda k: round(max(float(v[:, 1].max()) for v in (P + at for m in buses.build(k, 0)[:1] for t in m.parts.values() for P, _, _ in t for at in [0])), 2)
    rows += [row(k, [k], ("bus_wheel", "bus_wheel_rear"), track=1.08, track_rear=.94, length=buses.F + buses.B, width=2 * buses.W, height=tall(k), axles=2 * buses.AXLE, nose=buses.F - buses.AXLE, wheel=buses.TYRE, share=s, pull=1.0, pace=.85, bus=1) for k, s in (("sjc_azul", 1.6), ("sjc_laranja", 1.6), ("sjc_verde", 1.6), ("sjc_eletrico", .6))]
    Path(path).write_text("-- Written by pipeline/cars.py, metres. nose: front bumper to front axle. wheels: files of the front and rear wheel. track: middle line to the outside of the front wheel. share: how many of them. pull: how hard they accelerate, m/s². pace: how fast they like to go compared with the road.\nreturn {\n" + "\n".join(rows) + "\n}\n", encoding="utf8", newline="\n")


def check(out, path):
    """Every written car against the table: its box within 3 cm, the names mode.lua looks for, triangles and finite numbers."""
    import re
    bad = []
    for line in Path(path).read_text(encoding="utf8").splitlines():
        if "files" not in line or "bus = 1" in line: continue
        m = {a: float(b) for a, b in re.findall(r"(\w+) = ([\d.]+)", line)}
        for name in re.findall(r"'(\w+)'", line.split("files")[1].split("}")[0]):
            f = kn5.loads((out / f"{name}.kn5").read_bytes()); M = list(meshes(f["root"])); wheel = list(meshes(kn5.loads((out / re.search(r"wheels = .'(\w+)'", line)[1]).with_suffix(".kn5").read_bytes())["root"])); say = lambda what: bad.append(f"{name}: {what}"); tri = count(f)
            if not all(np.isfinite(v).all() and np.isfinite(at).all() for _, v, at in M): say("numbers that are not finite")
            if any(inside_out(n, v) for n, v, _ in M + wheel): say("triangles inside out")
            if tri[0] > 6200 or tri[1] > 2400 or tri[2] > 800: say(f"{tri} triangles")
            for a in LEVELS:
                V = np.vstack([v[:, :3] + at for n, v, at in M if level(n) == a] + ([v[:, :3] * [g, 1, 1] + [g * m["track"], m["wheel"], z * m["axles"] / 2] for n, v, _ in wheel for g in (1, -1) for z in (1, -1)] if a == 0 else [])); low = V[V[:, 1] < .45 * m["height"]]  # the width is without mirrors, as it is published
                got = {"length": np.ptp(V[:, 2]), "width": np.ptp((low if m["length"] < 6 else V[V[:, 2] < -.5])[:, 0]), "height": V[:, 1].max(), "nose": V[:, 2].max() - m["axles"] / 2}
                for g, v in got.items():
                    if abs(v - m[g]) > .03: say(f"{g} {v:.3f} m in level {a}, {m[g]:g} in the table")
                if abs(V[:, 1].min()) > .01: say(f"does not stand on the ground: {V[:, 1].min():.3f}")
            names = {n["name"][:-2] for n, _, _ in M if level(n) < 2}; lost = {*SHINE} - names
            if lost: say(f"missing {sorted(lost)}")
    print("\n".join(bad) or "all cars match the table"); return not bad


if __name__ == "__main__":
    import car_models
    args = sys.argv[1:]; where = args.pop(args.index("--table") + 1) if "--table" in args else str(Path(__file__).parent.parent / "traffic/vehicles.lua"); flags = {a for a in args if a.startswith("--")}; out, *kinds = [a for a in args if a not in flags]; out = Path(out); out.mkdir(parents=True, exist_ok=True)
    if "--check" not in flags:
        for n in kinds or car_models.KINDS: make(n, out)
        table(where)
    sys.exit(not check(out, where) if not kinds else 0)
