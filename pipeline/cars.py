"""Everyday vehicles for our own traffic: generic shapes typical of Brazilian streets, no real make. One file per vehicle and colour.

A body is a skin over cross-sections from nose to tail, steered by two side-view lines: the belt (bonnet, door tops, boot) and the roof.
Axes as in buses.py: x to the left, y up, z forward; the origin lies on the ground in the middle between the axles.
Usage: python pipeline/cars.py OUT_DIR [KIND ...]      also writes traffic/vehicles.lua, so that driving and looks agree on the sizes
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import kn5
from skin import dds

PX, SIZE = 150, (2048, 1024)
PANEL = {"side": (0, 0, 8.0, 3.2), "front": (1210, 0, 2.7, 3.2), "back": (1625, 0, 2.7, 3.2), "top": (0, 490, 8.0, 2.7), "wheel": (1210, 490, .8, .8), "swatch": (1340, 490, 1.2, .2)}  # place on the picture, size in metres
SWATCH = ("black", "dark", "steel", "white", "red", "amber")
COLOURS = {"white": (236, 236, 234), "silver": (176, 180, 184), "grey": (92, 96, 102), "black": (24, 25, 28), "red": (158, 22, 26), "blue": (32, 62, 112)}  # the usual order on Brazilian streets
# length, width, axles and nose (front bumper to front axle) in metres; wheel radius; belt and roof lines as (metres from the nose, height); share of the traffic
KINDS = {
    "hatch": dict(length=3.95, width=1.70, axles=2.49, nose=.78, wheel=.30, belt=[(0, .66), (.14, .76), (.55, .86), (1.02, .95), (2.2, .97), (3.5, 1.02), (3.95, 1.0)], roof=[(1.0, .95), (1.72, 1.40), (2.3, 1.47), (3.1, 1.43), (3.55, 1.34), (3.86, 1.0)], share=34, colours=("white", "silver", "grey", "black", "red", "blue")),
    "sedan": dict(length=4.45, width=1.74, axles=2.60, nose=.85, wheel=.31, belt=[(0, .66), (.14, .76), (.6, .87), (1.15, .95), (2.4, .98), (3.6, 1.04), (4.3, 1.05), (4.45, .98)], roof=[(1.12, .95), (1.9, 1.40), (2.5, 1.47), (3.2, 1.42), (3.95, 1.04)], share=20, colours=("white", "silver", "grey", "black", "red")),
    "suv": dict(length=4.35, width=1.82, axles=2.62, nose=.84, wheel=.35, belt=[(0, .80), (.12, .92), (.6, 1.02), (1.05, 1.09), (2.4, 1.11), (3.9, 1.16), (4.35, 1.12)], roof=[(1.02, 1.09), (1.68, 1.55), (2.3, 1.64), (3.4, 1.61), (3.95, 1.52), (4.26, 1.14)], share=18, colours=("white", "grey", "black", "silver", "red")),
    "pickup": dict(length=4.60, width=1.75, axles=2.74, nose=.85, wheel=.32, belt=[(0, .72), (.14, .83), (.6, .93), (1.08, 1.0), (2.3, 1.02), (4.5, 1.08), (4.60, 1.05)], roof=[(1.05, 1.0), (1.75, 1.47), (2.2, 1.54), (2.62, 1.50), (2.78, 1.06)], share=8, colours=("white", "silver", "red")),
    "van": dict(length=4.90, width=1.92, axles=3.00, nose=.90, wheel=.33, belt=[(0, .78), (.12, .92), (.5, 1.08), (.9, 1.2), (2.2, 1.22), (4.9, 1.22)], roof=[(.86, 1.2), (1.6, 1.82), (2.1, 1.95), (4.6, 1.95), (4.86, 1.86), (4.9, 1.24)], share=5, pull=1.3, blind=2.3, colours=("white", "silver")),
    "truck": dict(length=7.20, width=2.20, axles=4.20, nose=1.15, wheel=.42, belt=[(0, 1.18), (.06, 1.34), (.3, 1.42), (1.7, 1.42)], roof=[(.02, 1.36), (.42, 2.22), (.7, 2.34), (1.55, 2.32), (1.7, 2.2)], share=4, pull=1.0, pace=.9, cab=1.7, colours=("white", "blue", "red")),
}


class Shape:
    def __init__(s, o):
        s.o = o; s.F, s.end = o["nose"] + o["axles"] / 2, o.get("cab", o["length"]); s.W = o["width"] / 2; s.sill = .24 if o["wheel"] < .4 else .5; s.r = o["wheel"]; s.top_cab = max(h for _, h in o["roof"])
    def line(s, name, t):
        a, b = np.array(s.o[name]).T; y = np.interp(t, a, b)
        return y if name == "belt" else np.where((t >= a[0]) & (t <= a[-1]), y, 0)
    def half(s, t):
        """Half width in plan: nose and tail are rounded."""
        t = np.asarray(t, float); a, b = (.75, 2.6), ((.35, 3.4) if "cab" not in s.o else (.02, 4.0)); f = np.clip(1 - t / a[0], 0, 1); g = np.clip(1 - (s.end - t) / b[0], 0, 1)
        return s.W * (1 - f ** a[1]) ** (1 / a[1]) * (1 - g ** b[1]) ** (1 / b[1])
    def nose(s, x):
        """Distance of the front skin from the nose at a place x from the middle."""
        return .75 * (1 - (1 - np.clip(np.abs(x) / s.W, 0, 1) ** 2.6) ** (1 / 2.6))
    def low(s, t):
        """Lower edge, lifted over the wheels."""
        y = np.full(np.shape(t), s.sill); R = s.r * 1.2
        for c in (s.o["nose"], s.o["nose"] + s.o["axles"]): d = np.abs(t - c); y = np.maximum(y, np.where(d < R, s.r + np.sqrt(np.maximum(R * R - d * d, 0)), 0))
        return np.minimum(y, s.line("belt", t) - .06)


def spot(panel, a, b):
    """Picture coordinates of a point a metres from the left edge of a panel and b from its bottom."""
    x, y, _, h = PANEL[panel]; return np.stack([(x + np.asarray(a) * PX) / SIZE[0], (y + (h - np.asarray(b)) * PX) / SIZE[1]], -1)


def swatch(k): return spot("swatch", .1 + .2 * SWATCH.index(k), .1)


class Parts(dict):
    def add(s, name, P, N, UV):
        P = np.asarray(P, float).reshape(-1, 3); N = np.broadcast_to(np.asarray(N, float).reshape(-1, 3), P.shape); UV = np.broadcast_to(np.asarray(UV, float).reshape(-1, 2), (len(P), 2)); T = P.reshape(-1, 3, 3)
        turn = (np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]) * N.reshape(-1, 3, 3).mean(1)).sum(1) < 0; i = np.arange(len(P)).reshape(-1, 3); i[turn] = i[turn][:, ::-1]; i = i.ravel(); s.setdefault(name, []).append((P[i], N[i], UV[i]))
    def box(s, name, c, size, uv, faces=None):
        for a in range(3):
            for g in (-1, 1):
                n = np.zeros(3); n[a] = g; u, v = np.eye(3)[(a + 1) % 3], np.eye(3)[(a + 2) % 3]; q = np.array([(n + i * u + j * v) * np.array(size) / 2 + c for i, j in ((-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1))])
                s.add(name, q, n, uv if faces is None else faces(q, a, g))


def body(p, S, fine):
    o = S.o; m = (26, 12, 7)[fine]; ends = 1 - np.cos(np.linspace(0, np.pi / 2, m)); t = np.r_[ends * .75, S.end - ends * (.35 if "cab" not in o else .02), np.linspace(.75, S.end - .35, (34, 16, 7)[fine])]
    R = S.r * 1.2; w = [c + R * np.cos(a) for c in (o["nose"], o["nose"] + o["axles"]) for a in np.linspace(0, np.pi, (15, 9, 5)[fine])]; t = np.unique(np.round(np.r_[t, w, [a for a, _ in o["roof"] + o["belt"]]], 4)); t = t[(t >= 0) & (t <= S.end)]
    h, low, belt = S.half(t), S.low(t), S.line("belt", t); top = np.maximum(S.line("roof", t), belt + .012); glass = top - belt; lean = np.minimum(glass * .30, .17 * S.W / .87)  # the sides lean in above the belt
    mid = np.maximum(low + .02, np.minimum(.52 + S.sill - .24, belt - .1)); e = np.minimum(h, 1)
    X = [h * .965, h * .99, h, h * .992, h * .975, h * .96 - lean * .12, h * .955 - lean * .55, h * .95 - lean, h * .92 - lean * 1.15, (h * .92 - lean) * .62, (h * .92 - lean) * .3, 0 * h]
    Y = [low, low + (mid - low) * .3, mid, mid + (belt - mid) * .6, belt - .015, belt + glass * .02 + .004, belt + glass * .5, top - np.minimum(.07, glass * .2), top - .012, top + .018, top + .03, top + .034]
    G = np.stack([np.stack([x, y, S.F - t], -1) for x, y in zip(X, Y)], 1); A = np.gradient(G, axis=0); B = np.gradient(G, axis=1); N = np.cross(B, A); N *= np.where(N[..., :1] + N[..., 1:2] * .5 < 0, -1, 1); N /= np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-9); N[:, -1] = [0, 1, 0]
    N[0], N[-1] = [0, .05, 1], [0, .05, -1]; i, j = (v.ravel() for v in np.meshgrid(np.arange(len(t) - 1), np.arange(len(X) - 1), indexing="ij")); idx = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j), (i + 1, j + 1), (i, j + 1)]
    P, M = (np.stack([v[a] for a in idx], 1).reshape(-1, 3, 3) for v in (G, N)); flat = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); size = np.linalg.norm(flat, axis=1); keep = size > 1e-7; P, M, flat = P[keep], M[keep], flat[keep] / size[keep, None]; f = np.abs(flat)
    for g in (1, -1):
        Q, K = P * [g, 1, 1], M * [g, 1, 1]; z, y, x = Q[..., 2], Q[..., 1], Q[..., 0]; way = np.where(f[:, 1] > .45, 3, np.where(f[:, 2] > .75, np.where(z.mean(1) > 0, 1, 2), 0))
        uv = np.select([(way == k)[:, None, None] for k in range(4)], [spot("side", S.F - z, y), spot("front", 1.35 - x, y), spot("back", 1.35 + x, y), spot("top", S.F - z, 1.35 + x)]); p.add("paint", Q, K, uv)
    R = S.r * 1.2; a = np.linspace(-.3, np.pi + .3, (17, 9, 5)[fine])
    for c in (o["axles"] / 2, -o["axles"] / 2):  # wheel housings
        for g in (1, -1):
            q = np.c_[S.r + R * np.sin(a), c + R * np.cos(a)]; u, v = S.W * .97 * g, S.W * .45 * g; k = len(a) - 1; n = np.stack([np.zeros(k), S.r - (q[:-1, 0] + q[1:, 0]) / 2, c - (q[:-1, 1] + q[1:, 1]) / 2], 1).repeat(6, 0); F = lambda x, w: np.c_[np.full(len(w), x), w]
            p.add("plain", np.stack([F(u, q[:-1]), F(u, q[1:]), F(v, q[1:]), F(u, q[:-1]), F(v, q[1:]), F(v, q[:-1])], 1), n, swatch("black")); p.add("plain", np.stack([F(v, q[:-1]), F(v, q[1:]), np.tile([v, S.r, c], (k, 1))], 1), [g, 0, 0], swatch("black"))
    p.box("plain", (0, S.sill + .04, S.F - S.end / 2), (S.W * 1.1, .1, S.end - .5), swatch("black"))
    if "cab" in o:  # the box behind the cab, and the frame under it
        z1, z0 = S.F - o["cab"] - .12, S.F - o["length"]; c = (z0 + z1) / 2; w = o["width"] + .04
        def paint(q, a, g): return spot("side", S.F - q[:, 2], q[:, 1]) if a == 0 else spot("back", 1.35 + q[:, 0], q[:, 1]) if a == 2 and g < 0 else spot("top", S.F - q[:, 2], 1.35 + q[:, 0]) if a == 1 else swatch("white")
        p.box("paint", (0, 1.95, c), (w, 2.1, z1 - z0), None, paint); p.box("plain", (0, .78, c + .2), (.9, .22, z1 - z0 + .6), swatch("black")); p.box("plain", (0, .52, z0 + .1), (w * .9, .1, .08), swatch("dark"))


def wheels(S, fine):
    """Tyre and rim of each wheel, round its own middle: name, place, parts."""
    n = (24, 14, 8)[fine]; r = S.r; prof = np.array([(-.19, .7), (-.19, .93), (-.16, 1), (-.02, 1), (0, .94), (0, .7), (-.03, .64), (-.05, .2), (-.04, 0)]); a = np.linspace(0, 2 * np.pi, n + 1); out = []
    for name, g, z in (("LF", 1, 1), ("RF", -1, 1), ("LR", 1, -1), ("RR", -1, -1)):
        P = np.stack([np.repeat(prof[:, :1] * g, n + 1, 1), prof[:, 1:] * r * np.cos(a), prof[:, 1:] * r * np.sin(a)], 2); d = np.gradient(prof * [1, r], axis=0); q = np.c_[-d[:, 1], d[:, 0]]; N = np.stack([np.repeat(q[:, :1] * g, n + 1, 1), q[:, 1:] * np.cos(a), q[:, 1:] * np.sin(a)], 2)
        i, j = (v.ravel() for v in np.meshgrid(np.arange(len(prof) - 1), np.arange(n), indexing="ij")); idx = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j), (i + 1, j + 1), (i, j + 1)]; F = lambda v: np.stack([v[k] for k in idx], 1); w = Parts(); K = P / r; w.add("plain", F(P), F(N), F(spot("wheel", .4 + K[..., 2] * .39, .4 + K[..., 1] * .39)))
        out.append((f"WHEEL_{name}", (g * (S.W - .015), r, z * S.o["axles"] / 2), w))
    return out


def lights(p, S):
    """Lamps as thin patches on the skin. The lit ones are meshes of their own, which the script shows when they shine."""
    o = S.o; y = o["belt"][0][1] - .10; tail = o["length"]; back = S.F - tail - .012; box = "cab" in o
    def sheet(name, x0, x1, y0, y1, uv, front):
        x = np.linspace(x0, x1, 7)
        for g in (1, -1):
            z = S.F - S.nose(x) + .012 if front else np.full(7, back) if box else -(-back - .35 * (1 - (1 - np.clip(x / S.W, 0, 1) ** 3.4) ** (1 / 3.4))); q = lambda k, h: np.c_[g * x[k], np.full(6, h), z[k]]; a, b = slice(0, 6), slice(1, 7); n = np.array([g * .35, 0, 1 if front else -1.0])
            p.add(f"{name}_{'left' if g > 0 else 'right'}" if name == "turn" else name, np.stack([q(a, y0), q(b, y0), q(b, y1), q(a, y0), q(b, y1), q(a, y1)], 1), n / np.linalg.norm(n), swatch(uv))
    W = S.W; sheet("lamp", W * .52, W * .88, y - .07, y + .055, "white", True); sheet("turn", W * .885, W * .95, y - .07, y + .05, "amber", True)
    h = .62 if box else max(.72, S.line("belt", np.array(tail - .1)) - .16); x = (W * .7, W * .88); sheet("tail", *x, h - .09, h + .03, "red", False); sheet("brake", *x, h + .03, h + .12, "red", False); sheet("turn", W * .885, W * .93, h - .09, h + .12, "amber", False)


def paint(S, colour):
    """The picture of a body: sides, front, back and top, in metres, and how glossy it is."""
    o = S.o; big = 2; k = PX * big; img = Image.new("RGB", (SIZE[0] * big, SIZE[1] * big), colour); gloss = Image.new("L", img.size, 205); d, g = ImageDraw.Draw(img), ImageDraw.Draw(gloss); dark, glass, line = (26, 27, 29), (20, 25, 30), tuple(int(c * .45) for c in colour); L, W = o["length"], S.W; box = "cab" in o
    def at(panel, q): x, y, _, h = PANEL[panel]; return [((x + a * PX) * big, (y + (h - b) * PX) * big) for a, b in q]
    def poly(panel, q, c, shine=None): d.polygon(at(panel, q), fill=c); g.polygon(at(panel, q), fill=shine if shine is not None else 205)
    def stroke(panel, q, c=line, w=.012): d.line(at(panel, q), fill=c, width=int(w * k), joint="curve")
    rect = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]; belt = lambda t: float(S.line("belt", np.array(t))); roof = lambda t: float(S.line("roof", np.array(t)))
    # side
    poly("side", rect(0, 0, S.end, S.sill + .13), dark, 60); R = S.r * 1.27
    for c in (o["nose"], o["nose"] + o["axles"]): a = np.linspace(0, np.pi, 24); poly("side", [(c + R * np.cos(b), S.r + R * np.sin(b)) for b in a], dark, 60)
    a, z = o["roof"][0][0], o["roof"][-1][0]; t = np.linspace(a + .16, min(z - .13, o.get("blind", 99)), 40); up = np.array([max(roof(v) - .085, belt(v) + .03) for v in t]); dn = np.array([belt(v) + .035 for v in t]); win = [*zip(t, dn), *zip(t[::-1], up[::-1])]; poly("side", win, glass, 255); d.line(at("side", win + win[:1]), fill=dark, width=int(.02 * k))
    f0 = o["nose"] + S.r * 1.2 + .02; f1 = o["nose"] + o["axles"] - S.r * 1.2; two = not box and "blind" not in o and z - a > 2.2; posts = [f0 + .98, ] + ([min(f1 + .28, f0 + 1.9)] if two else [])
    if box: posts = [1.52]
    for q in posts: poly("side", [(q - .035, belt(q)), (q + .035, belt(q)), (q + .035 + .06, max(belt(q), roof(q)) - .06), (q - .035 + .06, max(belt(q), roof(q)) - .06)], dark, 90); stroke("side", [(q, S.sill + .14), (q, belt(q))]); stroke("side", [(q - .22, belt(q) - .13), (q - .07, belt(q) - .13)], dark, .03)
    stroke("side", [(f0, S.sill + .14), (f0, belt(f0) - .02)]); stroke("side", [(f0, S.sill + .15), (posts[-1], S.sill + .15)]); stroke("side", [(.5, belt(.5) - .17), (S.end - .4, belt(S.end - .4) - .17)], tuple(int(c * .82) for c in colour), .018)
    if box: poly("side", rect(o["cab"] + .1, .9, L, 3.0), (226, 227, 226), 110); [stroke("side", [(q, .9), (q, 3.0)], (196, 197, 198), .015) for q in np.arange(o["cab"] + .5, L, .6)]; poly("side", rect(o["cab"] + .1, .9, L, .98), (150, 30, 30), 110)
    # front and back
    y = o["belt"][0][1]; c = 1.35; poly("front", rect(c - W, 0, c + W, S.sill + .12), dark, 60); poly("front", rect(c - W * .5, y - .14, c + W * .5, y - .035), dark, 120); poly("front", rect(c - W * .62, S.sill + .04, c + W * .62, S.sill + .17), (14, 14, 15), 60); stroke("front", [(c - W * .5, y - .088), (c + W * .5, y - .088)], (150, 152, 155), .014)
    for s in (1, -1): poly("front", rect(c + s * W * .5, y - .18, c + s * W * .97, y - .03), (60, 63, 68), 255)
    plate = lambda p, h: (poly(p, rect(c - .2, h, c + .2, h + .13), (232, 232, 230), 90), poly(p, rect(c - .2, h + .1, c + .2, h + .13), (30, 60, 150), 90), [poly(p, rect(c - .17 + .05 * i, h + .025, c - .135 + .05 * i, h + .08), (40, 40, 44), 90) for i in range(7)]); plate("front", S.sill + .1)
    poly("back", rect(c - W, 0, c + W, S.sill + .14), dark, 60)
    if box: poly("back", rect(0, .9, 2.7, 3.0), (222, 223, 222), 110); stroke("back", [(c, .9), (c, 3.0)], (120, 121, 122), .025); [stroke("back", [(c + s * .12, 1.0), (c + s * .12, 2.9)], (140, 141, 142), .03) for s in (1, -1)]; plate("back", .6)
    else:
        b = belt(L - .1); stroke("back", [(c - W * .8, S.sill + .2), (c - W * .8, b), (c + W * .8, b), (c + W * .8, S.sill + .2), (c - W * .8, S.sill + .2)]); plate("back", b - .30 if o["roof"][-1][0] > L - .3 else b - .32)
        for s in (1, -1): poly("back", rect(c + s * W * .68, b - .28, c + s * W * .97, b - .02), (96, 10, 12), 255)
        if S.top_cab > 1.9: poly("back", rect(c - W * .72, b + .1, c - .05, b + .55), glass, 255); poly("back", rect(c + .05, b + .1, c + W * .72, b + .55), glass, 255); stroke("back", [(c, .4), (c, 1.9)], line, .02)
    if L - z > 1.2 and not box: poly("back", [(c - W * .78, 1.12), (c + W * .78, 1.12), (c + W * .7, 1.42), (c - W * .7, 1.42)], glass, 255)
    if box: poly("front", rect(c - W * .84, 1.48, c + W * .84, 2.16), glass, 255)  # a steep windscreen is on this panel
    # top: bonnet, windscreen, roof, rear window
    peak = [q for q, h in o["roof"] if h > S.top_cab - .09]; w = W * .80; poly("top", [(a + .07, c - W * .9), (peak[0] - .05, c - w * .9), (peak[0] - .05, c + w * .9), (a + .07, c + W * .9)], glass, 255); tailw = (peak[-1] + .1, z - .06)
    if not box and "blind" not in o and tailw[1] - tailw[0] > .1: poly("top", [(tailw[0], c - w * .85), (tailw[1], c - W * .82), (tailw[1], c + W * .82), (tailw[0], c + w * .85)], glass, 255)
    stroke("top", [(.12, c - W * .8), (a, c - W * .84)]); stroke("top", [(.12, c + W * .8), (a, c + W * .84)]); stroke("top", [(a + .02, c - W * .85), (a + .02, c + W * .85)], dark, .05)
    if o["length"] - z > 1.2 and not box: poly("top", rect(z + .12, c - W * .8, L - .1, c + W * .8), (38, 39, 41), 50)  # cover of a pickup bed
    if box: poly("top", rect(o["cab"], 0, L, 2.7), (214, 215, 214), 90)
    # wheel and plain colours
    x, y, s, _ = PANEL["wheel"]; m, q = (x + .4 * PX) * big, (y + .4 * PX) * big; disc = lambda r, c, e: (d.ellipse((m - r * k, q - r * k, m + r * k, q + r * k), fill=c), g.ellipse((m - r * k, q - r * k, m + r * k, q + r * k), fill=e)); disc(.4, (24, 24, 25), 40); disc(.262, (150, 153, 156) if not box else (196, 197, 196), 190)
    for b in np.arange(5) * 2 * np.pi / 5: d.polygon([(m + r * k * np.cos(b + e), q + r * k * np.sin(b + e)) for r, e in ((.10, .32), (.235, .42), (.235, .84), (.10, .94))], fill=(34, 35, 37))
    x, y, _, _ = PANEL["swatch"]; [d.rectangle([(x + .2 * i * PX) * big, y * big, (x + .2 * (i + 1) * PX) * big, (y + .2 * PX) * big], fill=v) for i, v in enumerate(((10, 10, 11), (40, 41, 43), (170, 172, 174), (244, 244, 240), (190, 14, 16), (240, 140, 20)))]
    return tuple(np.asarray(v.resize(SIZE, Image.LANCZOS), float) for v in (img, gloss))


def make(kind, out):
    import buses
    o = KINDS[kind]; S = Shape(o); flat, one = dds(np.full((8, 8, 3), (128, 128, 255.0))), dds(np.full((8, 8, 3), 255.0)); shine = {"lamp": 3.0, "tail": 1.0, "brake": 3.0, "turn_left": 2.0, "turn_right": 2.0}
    mats = [buses.material("paint", "ksPerPixelMultiMap"), buses.material("plain", "ksPerPixel", ksSpecular=.08)] + [buses.material(k, "ksPerPixel", ksEmissive=v) for k, v in shine.items()]; names = ["paint", "plain", *shine]
    buses.MATS = dict(zip(names, mats))
    near = []; spin = []
    for fine, (a, b) in enumerate(((0, 35), (35, 110), (110, 0))):
        p = Parts(); body(p, S, fine); fine < 2 and lights(p, S); rims = wheels(S, fine)
        if fine == 0:
            for g in (1, -1): p.box("plain", (g * (S.W + (.07 if "cab" not in o else -.02)), float(S.line("belt", np.array(o["roof"][0][0] + .35))) + .07 + (.35 if "cab" in o else 0), S.F - o["roof"][0][0] - .38 + (.5 if "cab" in o else 0)), (.17, .13 if "cab" not in o else .4, .09), swatch("dark"))
        far = {"lod_in": float(a), "lod_out": float(b)}
        if fine: p["paint"] += p.pop("plain", []) + [(P + c, N, UV) for _, c, w in rims for P, N, UV in w["plain"]]  # from here on all in one piece: every piece costs time
        near += [buses.node(f"{k}_{fine}", k, v) | far | {"flags": (int(k == "paint" and fine < 2), 1, 0)} for k, v in p.items()]
        if not fine: spin += [(n, c, buses.node(f"{n}_{fine}", "plain", w["plain"]) | far) for n, c, w in rims]
    at = {n: c for n, c, _ in spin}; root = [buses.group("body", near)] + [buses.group(n, [m for q, _, m in spin if q == n], c) for n, c in at.items()]
    for colour in o["colours"]:
        img, gloss = paint(S, COLOURS[colour]); T = [(1, "bus_d.dds", dds(img)), (1, "bus_m.dds", dds(np.dstack([gloss * .8, gloss, gloss * .7])[::2, ::2])), (1, "bus_n.dds", flat), (1, "bus_w.dds", one)]; T = [(a, f"{kind}_{colour}_{b[4:]}", c) for a, b, c in T]
        M = [q | {"samples": [(a, b, f"{kind}_{colour}_{c[4:]}") for a, b, c in q["samples"]]} for q in mats]; f = {"version": 5, "extra": None, "textures": T, "materials": M, "root": buses.group(kind, root)}; (out / f"{kind}_{colour}.kn5").write_bytes(kn5.dumps(f))
    (out / "show").mkdir(exist_ok=True); (out / "show" / f"{kind}.kn5").write_bytes(kn5.dumps(f | {"root": buses.group(kind, [n for n in near if n["name"].endswith("_0")] + [buses.node(n, "plain", [(P + c, N, UV) for P, N, UV in w["plain"]]) for n, c, w in wheels(S, 0)])}))
    print(f"{kind}: {[sum(len(n['indices']) // 6 for n in near + [m for *_, m in spin] if n['lod_in'] == a) for a in (0, 35, 110)]} triangles, {len(o['colours'])} colours, {(out / f'{kind}_{colour}.kn5').stat().st_size / 1e6:.1f} MB each")


def table(path):
    """Sizes for the driving, from the same numbers as the models."""
    import buses
    row = lambda k, files, **v: f"  {{id = '{k}', files = {{{', '.join(repr(f) for f in files)}}}, " + ", ".join(f"{a} = {b:g}" for a, b in v.items()) + "},"
    rows = [row(k, [f"{k}_{c}" for c in o["colours"]], length=o["length"], width=o["width"], axles=o["axles"], nose=o["nose"], wheel=o["wheel"], share=o["share"], pull=o.get("pull", 1.6), pace=o.get("pace", 1)) for k, o in KINDS.items()]
    rows += [row(k, [k], length=buses.F + buses.B, width=2 * buses.W, axles=2 * buses.AXLE, nose=buses.F - buses.AXLE, wheel=buses.TYRE, share=s, pull=1.0, pace=.85, bus=1) for k, s in (("sjc_azul", 1.6), ("sjc_laranja", 1.6), ("sjc_verde", 1.6), ("sjc_eletrico", .6))]
    Path(path).write_text("-- Written by pipeline/cars.py, metres. share: how many of them. pull: how hard they accelerate, m/s². pace: how fast they like to go compared with the road.\nreturn {\n" + "\n".join(rows) + "\n}\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); table(Path(__file__).parent.parent / "traffic/vehicles.lua")
    for k in sys.argv[2:] or KINDS: make(k, out)
