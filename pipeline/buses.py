"""City buses of São José dos Campos for the traffic mode and for the bus terminal: own models with liveries drawn after photos.

A body is a stack of rounded outlines with real wheel openings; the livery is painted on five flat pictures (both sides, front, back, roof).
Axes: x to the bus's left, y up, z forward; the middle between the axles is the origin, as the traffic mode expects.
Usage: python pipeline/buses.py OUT_DIR [KIND ...]      makes KIND.kn5, KIND_b.kn5, KIND_c.kn5 and KIND_show.kn5 (one flat model to look at)
"""
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont

import kn5
from skin import dds

F, B, W, AXLE, TYRE = 5.80, 6.60, 1.27, 3.05, .49  # front, back, half width, axles, wheel radius
PX, SS = 280, 2  # pixels per metre of the finished pictures, drawn twice as large
SIDE, FACE = (12.6, 3.7), (2.8, 3.7); SHEET = 4096
PLACE = {"left": (0, 0), "right": (0, 1040), "front": (0, 2080), "back": (800, 2080), "wheel": (1600, 2080), "misc": (2640, 2080), "roof": (0, 3130)}
FONTS = "C:/Windows/Fonts/"
LIME, INK, SKY, LEAF = (196, 232, 22), (17, 18, 20), (92, 184, 228), (112, 204, 66)


# ---------- body ----------
def profile(rake=1.0):
    """Outlines from the skirt to the roof: height, picture height, half width, front, back, depth of the rounded front and back."""
    zf = lambda y: np.interp(y, [.33, .5, .8, 1.05, 1.25, 2.3, 2.75, 2.98], [5.66, 5.75, 5.80, 5.78, 5.72, 5.72 - .13 * rake, 5.72 - .24 * rake, 5.72 - .34 * rake])
    rows = [(y, y, W, zf(y), -B, zf(y) - 4.95, .32) for y in (.33, .42, .5, .65, .8, .95, 1.05, 1.15, 1.25, 1.5, 1.8, 2.1, 2.4, 2.6, 2.8, 2.98)]; top = zf(2.98)
    for a in np.radians([12, 25, 38, 52, 66, 80, 90]): rows.append((2.98 + .4 * np.sin(a), 2.98 + .42 * a, .87 + .4 * np.cos(a), top - .85 * (1 - np.cos(a)), -B + .3 * (1 - np.cos(a)), .75, .32))
    return rows


def outline(w, zf, zb, df, db, n):
    """One closed outline, from the back left corner forward and round to the back right one and on."""
    q = lambda d, p, a: (np.cos(a) ** (2 / p), d * np.sin(a) ** (2 / p)); a = np.linspace(0, np.pi / 2, n); x, z = q(df, 3.0, a); r, s = q(db, 4.0, a)
    return np.vstack([np.c_[w * x, zf - df + z], np.c_[-w * x[::-1][1:], (zf - df + z)[::-1][1:]], np.c_[-w * r, zb + db - s], np.c_[w * r[::-1][1:], (zb + db - s)[::-1][1:]]])


class Mesh:
    """Triangles with pictures, collected per part."""
    def __init__(self): self.parts = {}
    def add(self, name, P, N, UV):
        P, N = np.asarray(P, float).reshape(-1, 3), np.asarray(N, float).reshape(-1, 3); N = N if len(N) == len(P) else np.tile(N[:1], (len(P), 1)); T = P.reshape(-1, 3, 3); turn = (np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]) * N.reshape(-1, 3, 3).mean(1)).sum(1) < 0
        ix = np.arange(len(P)).reshape(-1, 3); ix[turn] = ix[turn][:, [0, 2, 1]]; ix = ix.ravel(); self.parts.setdefault(name, []).append((P[ix], N[ix], np.broadcast_to(np.asarray(UV, float).reshape(-1, 2), (len(P), 2))[ix]))
    def box(self, name, c, s, uv, turn=0.0, pitch=0.0):
        """Box of size s round c, one colour or one picture area on every side."""
        s = np.array(s) / 2; R = np.array([[np.cos(turn), 0, np.sin(turn)], [0, 1, 0], [-np.sin(turn), 0, np.cos(turn)]]) @ np.array([[1, 0, 0], [0, np.cos(pitch), -np.sin(pitch)], [0, np.sin(pitch), np.cos(pitch)]])
        for a in range(3):
            for g in (-1, 1):
                n = np.zeros(3); n[a] = g; u, v = np.eye(3)[(a + 1) % 3], np.eye(3)[(a + 2) % 3]; q = [(n + i * u + j * v) * s for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; t = [q[k] for k in (0, 1, 2, 0, 2, 3)]; self.add(name, np.array(t) @ R.T + c, np.tile(R @ n, (6, 1)), np.tile(uv, (6, 1)))


def spot(panel, a, b):
    """Place on the sheet of a point of a picture, in metres from its left edge and above the ground."""
    x, y = PLACE[panel]; return np.stack([(x + np.asarray(a) * PX) / SHEET, (y + (FACE[1] - np.asarray(b)) * PX) / SHEET], -1)


SWATCH = {k: ((PLACE["misc"][0] + 40 + 80 * i) / SHEET, (PLACE["misc"][1] + 40) / SHEET) for i, k in enumerate(("black", "dark", "steel", "white", "lime", "red", "amber", "lamp"))}


def paint_uv(P, h, n):
    """Picture coordinates of body triangles by the way they face; h is the height along the skin."""
    x, z = P[..., 0], P[..., 2]; m = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9); out = np.zeros((*x.shape, 2)); roof = m[:, 1] > .8; end = ~roof & (np.abs(m[:, 2]) > np.abs(m[:, 0]) * 1.0)
    for sel, name, a, b in ((roof, "roof", F + .1 - z, x + 1.35 + 1.0), (end & (m[:, 2] > 0), "front", x + 1.4, h), (end & (m[:, 2] < 0), "back", 1.4 - x, h), (~roof & ~end & (m[:, 0] > 0), "left", F + .1 - z, h), (~roof & ~end & (m[:, 0] < 0), "right", z + B + .1, h)): out[sel] = spot(name, a[sel], b[sel])
    return out


def body(m, n, look):
    """Skin with wheel openings, wheel housings and underside."""
    rows = profile(look.get("rake", 1)); G = np.stack([np.insert(outline(w, zf, zb, df, db, n), 1, y, 1) for y, _, w, zf, zb, df, db in rows]); Hh = np.array([r[1] for r in rows])[:, None] * np.ones(G.shape[1]); k = G.shape[1]
    A = np.roll(G, -1, 1) - np.roll(G, 1, 1); V = np.gradient(G, axis=0); N = np.cross(V, A); N *= np.sign((N * (G - [0, 1.8, 0])).sum(2, keepdims=True)); N /= np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-9); N[-1] = N[-1] * .3 + [0, .95, 0]; N[-1] /= np.linalg.norm(N[-1], axis=1, keepdims=True); low = 7  # rows below have the wheel openings
    side = {2 * n - 2 + 0: 1, k - 1: 1}  # outline steps that run along a side: right (front end to back end) and left (last to first)
    i, j = np.meshgrid(np.arange(len(rows) - 1), np.arange(k), indexing="ij"); keep = ~((i < low) & np.isin(j, list(side))); i, j = i[keep], j[keep]; q = (j + 1) % k; idx = [(i, j), (i, q), (i + 1, q), (i, j), (i + 1, q), (i + 1, j)]
    P = np.stack([G[a] for a in idx], 1).reshape(-1, 3, 3); NN = np.stack([N[a] for a in idx], 1).reshape(-1, 3, 3); hh = np.stack([Hh[a] for a in idx], 1).reshape(-1, 3); m.add("pintura", P, NN, paint_uv(P, hh, NN.mean(1)))
    # roof between the two edges
    t = G[-1]; o = np.argsort(t[:, 2]); left, right = t[t[:, 0] >= 0], t[t[:, 0] < 0]; zz = np.linspace(t[:, 2].min(), t[:, 2].max(), 14); wx = lambda s: np.interp(zz, s[np.argsort(s[:, 2]), 2], s[np.argsort(s[:, 2]), 0]); a, b = np.c_[wx(left), np.full(14, t[0, 1]), zz], np.c_[wx(right), np.full(14, t[0, 1]), zz]
    P = np.stack([a[:-1], a[1:], b[1:], a[:-1], b[1:], b[:-1]], 1).reshape(-1, 3, 3); m.add("pintura", P, np.tile([0, 1.0, 0], (len(P), 3, 1)), paint_uv(P, P[..., 1], np.tile([0, 1.0, 0], (len(P), 1))))
    # sides below the belt, with openings
    y0, y1 = rows[0][0], rows[low][0]; z0, z1 = -B + .32, 4.95; panel = shapely.box(z0, y0, z1, y1); r = .60; seg = max(4, n)
    for z in (AXLE, -AXLE): panel = panel - shapely.Point(z, TYRE).buffer(r, quad_segs=seg)
    tri = [np.array(t.exterior.coords)[:3] for t in shapely.get_parts(shapely.constrained_delaunay_triangles(panel))]; T = np.array(tri)
    for g in (1, -1): P = np.stack([np.full(T.shape[:2], g * W), T[..., 1], T[..., 0]], 2); nn = np.tile([g, 0, 0.0], (len(T), 3, 1)); m.add("pintura", P, nn, paint_uv(P, T[..., 1], nn[:, 0]))
    a0 = np.arcsin((y0 - TYRE) / r); an = np.linspace(a0, np.pi - a0, 2 * seg + 1); arc = np.c_[np.cos(an) * r, TYRE + np.sin(an) * r]
    for z in (AXLE, -AXLE):
        for g in (1, -1):
            o, i = np.c_[np.full(len(arc), g * W), arc[:, 1], arc[:, 0] + z], np.c_[np.full(len(arc), g * .55), arc[:, 1], arc[:, 0] + z]; P = np.stack([o[:-1], o[1:], i[1:], o[:-1], i[1:], i[:-1]], 1); nn = np.array([0, TYRE, z]) - P; nn[..., 0] = 0; m.add("interior", P, nn, SWATCH["black"])
            c = np.array([g * .55, TYRE, z]); P = np.stack([np.tile(c, (len(i) - 1, 1)), i[:-1], i[1:]], 1); m.add("interior", P, np.tile([g, 0, 0.0], (len(P), 3, 1)), SWATCH["black"])
    m.box("interior", (0, .45, -.4), (1.1, .2, 12.0), SWATCH["black"]); [m.box("interior", (0, .4, z), (2.45, .1, d), SWATCH["black"]) for z, d in ((0, 4.8), (4.4, 1.4), (-5.0, 2.6))]
    return rows


def ahead(rows, x, y, end=1):
    """z of the front (or back) skin at x and y."""
    Y = np.array([r[0] for r in rows]); f = lambda c: np.interp(y, Y, [r[c] for r in rows]); w, d, p = f(2), f(5 if end > 0 else 6), 3.0 if end > 0 else 4.0; s = d * np.clip(1 - np.clip(np.abs(x) / w, 0, 1) ** p, 0, 1) ** (1 / p); return f(3) - d + s if end > 0 else f(4) + d - s


def patch(m, rows, name, poly, end=1, off=.012, step=.09):
    """Lamp or sign lying on the front or back skin; poly in x and y."""
    P = shapely.Polygon(poly); x0, y0, x1, y1 = P.bounds; tri = []
    for a in np.arange(x0, x1, step):
        for b in np.arange(y0, y1, step):
            for g in shapely.get_parts(P & shapely.box(a, b, a + step, b + step)):
                if g.area > 1e-6: tri += [np.array(t.exterior.coords)[:3] for t in shapely.get_parts(shapely.constrained_delaunay_triangles(g))]
    T = np.array(tri); x, y = T[..., 0], T[..., 1]; z = ahead(rows, x, y, end); e = 1e-3; n = np.stack([-(ahead(rows, x + e, y, end) - ahead(rows, x - e, y, end)) / (2 * e) * end, -(ahead(rows, x, y + e, end) - ahead(rows, x, y - e, end)) / (2 * e) * end, np.ones_like(x)], 2) * [1, 1, end]; n /= np.linalg.norm(n, axis=2, keepdims=True)
    m.add(name, np.stack([x, y, z], 2) + n * off, n, spot("front", x + 1.4, y) if end > 0 else spot("back", 1.4 - x, y))


def wheel(m, name, g, dual, n):
    """Tyre and rim, turned round the axle; g is the outward side."""
    out = .14 if not dual else .28; prof = [(-out, .36), (-out, .46), (-out + .03, .487), (out - .05, .487), (out - .015, .465), (out, .40), (out - .005, .295), (out - .03, .285), (out - .045, .27), (out - .1, .24), (out - (.13 if not dual else .15), .17), (out - (.05 if not dual else .13), .15), (out - (.03 if not dual else .1), .1), (out - (.03 if not dual else .1), 0)]
    x, r = np.array(prof).T; a = np.linspace(0, 2 * np.pi, n + 1); P = np.stack([np.repeat(x[:, None], n + 1, 1) * g, r[:, None] * np.sin(a), r[:, None] * np.cos(a)], 2); d = np.gradient(np.c_[x, r], axis=0); nn = np.c_[d[:, 1], -d[:, 0]] * -1; nn = np.stack([np.repeat(nn[:, :1], n + 1, 1) * -g * -1, nn[:, 1:] * np.sin(a) * -1 * -1, nn[:, 1:] * np.cos(a)], 2)
    c = np.array([-out, 0, 0]) * 0; nn = np.where(((nn * (P - [0, 0, 0])).sum(2, keepdims=True)) < 0, -nn, nn); nn /= np.maximum(np.linalg.norm(nn, axis=2, keepdims=True), 1e-9); nn[-1] = [g, 0, 0]
    i, j = (v.ravel() for v in np.meshgrid(np.arange(len(prof) - 1), np.arange(n), indexing="ij")); idx = [(i, j), (i, j + 1), (i + 1, j + 1), (i, j), (i + 1, j + 1), (i + 1, j)]; x0, y0 = PLACE["wheel"]; uv = np.stack([(x0 + 500 + P[..., 2] / .5 * 490 * g) / SHEET, (y0 + 500 - P[..., 1] / .5 * 490) / SHEET], 2); f = lambda v: np.stack([v[a] for a in idx], 1); m.add(name, f(P), f(nn), f(uv))


# ---------- livery ----------
class Picture:
    """One flat picture in metres: a from the left edge, b above the ground."""
    def __init__(self, size, base): self.k = PX * SS; self.h = size[1]; self.img = Image.new("RGB", (int(size[0] * self.k), int(size[1] * self.k)), base); self.gloss = Image.new("L", self.img.size, 150); self.d = ImageDraw.Draw(self.img); self.g = ImageDraw.Draw(self.gloss)
    def at(self, q): return [(a * self.k, (self.h - b) * self.k) for a, b in q]
    def poly(self, q, c, gloss=None): self.d.polygon(self.at(q), fill=c); gloss is not None and self.g.polygon(self.at(q), fill=gloss)
    def line(self, q, c, w): self.d.line(self.at(q), fill=c, width=max(1, int(w * self.k)), joint="curve")
    def rect(self, a0, b0, a1, b1, c, r=0.0, gloss=None, edge=None, w=.012):
        q = self.at([(min(a0, a1), max(b0, b1)), (max(a0, a1), min(b0, b1))]); q = [*q[0], *q[1]]; self.d.rounded_rectangle(q, r * self.k, fill=c, outline=edge, width=int(w * self.k) if edge else 0); gloss is not None and self.g.rounded_rectangle(q, r * self.k, fill=gloss)
    def disc(self, a, b, r, c, edge=None, w=.01): (x, y), = self.at([(a, b)]); r *= self.k; self.d.ellipse((x - r, y - r, x + r, y + r), fill=c, outline=edge, width=int(w * self.k) if edge else 0)
    def words(self, s, a, b, high, c, font="bahnschrift.ttf", style=None, wide=None, stripes=None, anchor="l", slant=0.0):
        """Text with capitals of a given height standing on b; wide stretches it to a width; stripes cuts it into slanting bars."""
        f = ImageFont.truetype(FONTS + font, 300); style and f.set_variation_by_name(style); base = f.getbbox("H", anchor="ls"); cap = -base[1]; l, t, r, u = f.getbbox(s, anchor="ls"); im = Image.new("L", (r - l + 8, u - t + 8)); ImageDraw.Draw(im).text((4 - l, 4 - t), s, 255, f, anchor="ls"); z = high * self.k / cap; w = im.width * z if wide is None else wide * self.k; im = im.resize((max(1, int(w)), max(1, int(im.height * z))), Image.LANCZOS)
        if slant: im = im.transform((im.width + int(slant * im.height), im.height), Image.AFFINE, (1, slant, -slant * im.height, 0, 1, 0), Image.BICUBIC)
        if stripes: x, y = np.meshgrid(np.arange(im.width), np.arange(im.height)); im = Image.fromarray((np.asarray(im) * (((x + y * .75) / self.k % stripes) < stripes * .6)).astype("u1"))
        (x, y), = self.at([(a, b)]); x -= {"l": 0, "m": im.width / 2, "r": im.width}[anchor]; self.img.paste(Image.new("RGB", im.size, c), (int(x), int(y + (t - 4) * z)), im)
    def done(self): return tuple(np.asarray(v.resize((v.width // SS, v.height // SS), Image.LANCZOS), float) for v in (self.img, self.gloss))


def glass(p, a0, b0, a1, b1, rng, seats=True, tone=1.0, r=.05):
    """Dark tinted window with a hint of seats, yellow poles and daylight from the other side."""
    a0, a1 = sorted((a0, a1)); p.rect(a0, b0, a1, b1, tuple(int(v * tone) for v in (26, 30, 33)), r, 235); h = b1 - b0; p.rect(a0 + .05, b0 + h * .5, a1 - .05, b1 - .1, tuple(int(v * tone) for v in (40, 47, 50)), r)
    if seats:
        for a in np.arange(a0 + .3, a1 - .35, .78): p.rect(a, b0 + .02, a + .42, b0 + h * .36, (30, 40, 52), .06)
        for a in np.arange(a0 + .7, a1 - .2, 1.56): p.rect(a, b0 + .02, a + .035, b1 - .05, (128, 112, 22))
    p.rect(a0, b0, a1, b1, None, r, None, (10, 10, 11), .025)


def bolt(p, q, rng, c=SKY):
    """Forked lightning along a line of points."""
    for k, (w, col) in enumerate(((.05, tuple(v // 4 for v in c)), (.018, c), (.007, (225, 245, 255)))):
        rr = np.random.default_rng(4); pts = [np.array(q[0], float)]
        for a, b in zip(q, q[1:]):
            for t in np.linspace(0, 1, 9)[1:]: pts.append(np.array(a) + (np.array(b) - a) * t + rr.normal(0, .035, 2))
        p.line([tuple(v) for v in pts], col, w)
        for i in range(2, len(pts) - 2, 2):
            e = pts[i]; g = [tuple(e)]
            for _ in range(5): e = e + [rr.normal(.03, .07), rr.normal(-.035, .04)]; g.append(tuple(e))
            p.line(g, col, w * .5)


def skyline(p, a, b, w, c=SKY):
    x = np.linspace(0, 1, 15); h = [.05, .16, .08, .24, .12, .3, .14, .2, .1, .33, .16, .09, .22, .07, .12]
    for i in range(14): q = [(a + x[i] * w, b), (a + x[i] * w, b + h[i]), (a + (x[i + 1] - .008) * w, b + h[i] * (1.0 if i % 3 else 1.15)), (a + (x[i + 1] - .008) * w, b)]; p.line(q, c, .008)
    p.line([(a + w * .1, b), (a + w * .3, b + .3), (a + w * .5, b)], c, .008)


def crest(p, a, b, s):
    """City arms, simplified: shield with a crown between two supporters and a ribbon."""
    p.poly([(a - s * .5, b + s * .1), (a - s * .62, b - s * .35), (a - s * .3, b - s * .45), (a - s * .3, b + s * .3)], (212, 214, 216)); p.poly([(a + s * .5, b + s * .1), (a + s * .62, b - s * .35), (a + s * .3, b - s * .45), (a + s * .3, b + s * .3)], (212, 214, 216))
    p.poly([(a - s * .32, b + s * .25), (a + s * .32, b + s * .25), (a + s * .32, b - s * .15), (a, b - s * .42), (a - s * .32, b - s * .15)], (178, 36, 34)); p.rect(a - s * .32, b, a, b + s * .25, (44, 118, 60)); p.rect(a, b, a + s * .32, b + s * .25, (212, 170, 44)); p.disc(a, b - s * .12, s * .1, (236, 200, 70))
    for i in range(5): p.rect(a - s * .3 + i * s * .125, b + s * .28, a - s * .3 + i * s * .125 + s * .09, b + s * .46, (206, 164, 46))
    p.poly([(a - s * .5, b - s * .42), (a + s * .5, b - s * .42), (a + s * .42, b - s * .54), (a - s * .42, b - s * .54)], (232, 232, 228))


def icons(p, a, b, n, step=.115):
    for i in range(n): p.disc(a + i * step, b, .046, INK, SKY, .009); p.rect(a + i * step - .017, b - .02, a + i * step + .017, b + .02, SKY, .008)


def trims(p, s, left):
    """Things every side has: seams, side lamps, reflectors. s maps z to the picture."""
    for z in (4.95, 2.2, .1, -1.95, -4.05): p.line([(s(z), .35), (s(z), .98)], (8, 8, 9), .006)
    for z in (4.75, 1.75, -.2, -2.15, -5.0): a = s(z); p.rect(a - .13, .53, a, .565, (205, 205, 208)); p.rect(a, .53, a + .11, .565, (196, 22, 22)); p.rect(a - .05, .6, a + .07, .635, (240, 120, 16), .015)


def eletrica(rng):
    """The all-electric city bus of 2026: black with a lime frame, striped lettering and lightning (Caio e-Millennium, Eletra)."""
    out = {}
    for name in ("left", "right"):
        left = name == "left"; s = (lambda z: F + .1 - z) if left else (lambda z: z + B + .1); p = Picture(SIDE, INK); X = lambda q: [(s(z), y) for z, y in q]
        p.rect(0, 2.84, 12.6, 3.02, (52, 54, 58)); p.rect(0, 3.02, 12.6, 3.7, LIME, 0, 170); p.line([(0, 2.84), (12.6, 2.84)], (6, 6, 7), .012); p.line(X([(4.3, 2.93), (-6.2, 2.93)]), (30, 31, 34), .02)
        glass(p, s(2.45), 1.36, s(-5.75), 2.66, rng, tone=.8); [p.line([(s(z), 1.36), (s(z), 2.66)], (9, 9, 10), .02) for z in (.9, -.7, -2.3, -3.9)]
        p.rect(s(5.3), .33, s(-6.6), .63, LIME, 0, 170); p.rect(s(-6.46), .33, s(-6.7), 3.1, LIME, 0, 170)
        for z in (AXLE, -AXLE): q = [(z + 1.18, .5), (z + 1.0, .74), (z + .82, 1.04), (z + .6, 1.18), (z + .3, 1.235), (z - .3, 1.235), (z - .6, 1.18), (z - .82, 1.04), (z - 1.0, .74), (z - 1.18, .5)]; p.poly(X(q), LIME, 170); (x, y), = p.at([(s(z), TYRE)]); r = .66 * p.k; p.d.ellipse((x - r, y - r, x + r, y + r), fill=(12, 12, 13))
        p.poly(X([(4.55, 3.2), (4.85, 3.0), (5.02, 2.7), (5.1, 2.2), (5.12, 1.5), (5.06, 1.36), (4.9, 1.3), (5.3, 1.12), (6, 1.1), (6, 1.26), (5.42, 1.34), (5.34, 1.5), (5.34, 2.4), (5.28, 2.8), (5.1, 3.2)]), LIME, 170); p.poly(X([(5.34, 1.45), (6, 1.42), (6, 2.98), (5.24, 2.98), (5.34, 2.4)]), (24, 28, 31), 235)
        p.poly(X([(5.3, .33), (6, .33), (6, .52), (5.2, .63)]), LIME, 170); trims(p, s, left)
        p.poly(X([(4.45, 2.72), (4.35, 2.8), (3.45, 2.8), (3.35, 2.72), (3.45, 2.64), (4.35, 2.64)]), (30, 32, 38)); p.line(X([(4.45, 2.72), (4.35, 2.8), (3.45, 2.8), (3.35, 2.72), (3.45, 2.64), (4.35, 2.64), (4.45, 2.72)]), (70, 120, 190), .012); p.words("eMILLENNIUM", s(3.9), 2.69, .06, (90, 160, 235), style="Bold", anchor="m", slant=.2)
        for z in (3.35, 3.3): p.line(X([(z - 1.15, 1.32), (z - 1.3, 1.24), (z - 1.38, .98), (z - 1.52, .72), (-1.7, .69)]), SKY, .009)
        p.words("SÃO JOSÉ DOS CAMPOS", s(1.9 if left else -1.9), 3.12, .19, (38, 42, 20), style="SemiBold", wide=3.5); [p.rect(s(-1.75) + i * .043 if left else s(-6.1) + i * .043, 3.13, (s(-1.75) if left else s(-6.1)) + i * .043 + .018, 3.29, (38, 42, 20)) for i in range(0)]
        if left:
            [p.rect(s(-1.75) + i * .045, 3.13, s(-1.75) + i * .045 + .02, 3.3, (38, 42, 20)) for i in range(34)]; p.words("1ª CIDADE DO BRASIL", s(-3.4), 3.13, .15, (38, 42, 20), style="SemiBold", wide=2.3); p.words("4012", s(3.0), 2.87, .12, (240, 240, 240), style="Bold")
            p.rect(s(4.86), 1.5, s(3.12), 2.52, (12, 13, 14), .08); p.rect(s(4.8), 1.56, s(3.18), 2.46, (92, 104, 104), .06, 235); p.rect(s(4.8), 1.56, s(3.18), 1.95, (58, 66, 68), .06); p.rect(s(3.75), 1.6, s(3.5), 2.44, (28, 66, 104)); p.line([(s(4.0), 1.56), (s(4.0), 2.46)], (14, 14, 15), .035)
            p.words("100%ELÉTRICA", s(1.95), 1.52, .98, LEAF, style="Bold Condensed", wide=7.6, stripes=.062); crest(p, s(4.72), 1.09, .44); p.words("PREFEITURA", s(4.44), 1.13, .056, (235, 235, 235), style="Light"); p.words("SÃO JOSÉ DOS CAMPOS", s(4.44), 1.02, .056, (240, 240, 240), style="Bold", wide=.7); icons(p, s(4.86), .77, 5); p.words("caio eletra", s(2.72), 1.27, .055, (190, 194, 198), style="Bold", anchor="m")
            p.words("Mobilidade Sustentável e Inteligente. Movida a Inovação", s(1.6), .78, .085, SKY, style="Light", wide=3.3, slant=.2); bolt(p, X([(3.15, 2.78), (2.9, 2.35), (2.45, 1.9), (2.35, 1.5), (2.2, 1.33)]), rng); skyline(p, s(-4.45), .72, 1.5)
            for i in range(14): p.rect(s(-6.05), 1.2 + i * .075, s(-6.38), 1.235 + i * .075, (5, 5, 6))
            p.disc(s(-6.2), 2.45, .09, (214, 226, 226)); p.words("eletra", s(-6.2), 2.29, .04, (225, 225, 225), style="Bold", anchor="m")
        else:
            [p.rect(s(-2.1) - i * .045, 3.13, s(-2.1) - i * .045 + .02, 3.3, (38, 42, 20)) for i in range(34)]; p.words("4012", s(2.6), 2.87, .12, (240, 240, 240), style="Bold")
            for z0, z1, t in ((4.92, 3.86, "ENTRADA"), (-.85, -1.98, "SAÍDA"), (-4.18, -5.3, "SAÍDA")):
                a0, a1 = sorted((s(z0), s(z1))); p.rect(a0 - .04, .42, a1 + .04, 2.6, (8, 8, 9), .03); mid = (a0 + a1) / 2
                for u0, u1 in ((a0, mid - .015), (mid + .015, a1)): p.rect(u0, .45, u1, 2.57, (30, 31, 33), .03); p.rect(u0 + .06, .56, u1 - .06, 2.5, (44, 52, 55), .05, 235); p.rect(u0 + .06, .56, u1 - .06, 1.2, (30, 34, 37), .05); p.line([(u0 + .1, 1.0), (u1 - .1, 1.42)], (214, 176, 22), .035); p.rect(u0 + .12, 2.3, u1 - .16, 2.4, (212, 212, 214))
                p.words(t, mid, 2.7, .06, (235, 235, 235), style="SemiBold", anchor="m")
            a = s(-.62); p.words("SÃO JOSÉ DOS CAMPOS", a, 2.44, .1, (240, 240, 240), style="SemiBold", wide=1.95); p.words("100%", a, 1.96, .42, LEAF, style="Bold Condensed", wide=1.95, stripes=.05); p.words("ELÉTRICA", a, 1.6, .27, LEAF, style="Bold Condensed", wide=1.95); [p.rect(a + i * .036, 1.46, a + i * .036 + .017, 1.53, (235, 235, 235)) for i in range(20)]; p.words("1ª Cidade do Brasil", a + .78, 1.46, .07, (240, 240, 240), style="SemiBold", wide=1.17)
            for i, t in enumerate(("Mobilidade", "Sustentável e", "Inteligente.", "Movida a Inovação.")): p.words(t, s(-3.75), 2.36 - i * .17, .09, SKY, style="Light", slant=.2)
            bolt(p, X([(3.4, 2.72), (3.0, 2.4), (2.65, 1.95), (2.5, 1.55), (2.2, 1.33)]), rng); skyline(p, s(.45), .72, 1.25); p.words("EU", s(-.3), 1.12, .1, (60, 140, 220), style="Bold"); p.words("SJC", s(.02), 1.12, .1, (240, 130, 30), style="Bold"); p.disc(s(-.06), 1.17, .05, (214, 32, 40)); p.disc(s(1.55), 1.12, .1, (226, 190, 30)); p.words("PISO BAIXO", s(1.45), .4, .06, (40, 44, 20), style="SemiBold"); p.disc(s(-5.75), 2.45, .09, (214, 226, 226)); p.words("eletra", s(-5.75), 2.29, .04, (225, 225, 225), style="Bold", anchor="m")
        out[name] = p
    p = Picture(FACE, INK); f = lambda q: [(x + 1.4, y) for x, y in q]; both = lambda q, c, g=None: [p.poly(f([(k * x, y) for x, y in q]), c, g) for k in (1, -1)]
    p.rect(0, 2.98, 2.8, 3.7, (46, 48, 52), 0, 200); both([(.72, 3.7), (.84, 3.3), (1.06, 2.95), (1.08, 2.4), (1.1, 1.5), (1.06, 1.36), (1.4, 1.3), (1.4, 3.7)], LIME, 170)
    p.poly(f([(-1.05, 1.42), (-.98, 1.35), (0, 1.29), (.98, 1.35), (1.05, 1.42), (1.03, 2.5), (.98, 2.58), (-.98, 2.58), (-1.03, 2.5)]), (20, 24, 27), 245)
    for i in range(44): t = i / 44; p.poly(f([(-.98 + .02 * t, 1.62 + t * .9), (.98 - .02 * t, 1.62 + t * .9), (.98 - .02 * t, 1.645 + t * .9), (-.98 + .02 * t, 1.645 + t * .9)]), tuple(int(a + (b - a) * t) for a, b in ((40, 74), (48, 90), (52, 98))))
    p.poly(f([(-.95, 1.44), (0, 1.38), (.95, 1.44), (.92, 1.62), (-.92, 1.6)]), (30, 31, 33)); p.rect(.4 + 1.4, 1.62, .85 + 1.4, 2.12, (38, 44, 54), .08); p.rect(.5 + 1.4, 1.5, .78 + 1.4, 1.7, (16, 16, 17), .1); [p.rect(x + 1.4, 1.6, x + 1.43, 2.5, (150, 132, 30)) for x in (-.62, -.1, .28)]; p.rect(1.36 - .2, 1.44, 1.36, 1.6, (60, 180, 220), .01)
    p.rect(.42, 2.64, 2.38, 2.94, (14, 15, 17), .07, 240, (110, 112, 116), .012)
    p.poly(f([(-1.4, 1.3), (-1.02, 1.27), (0, 1.2), (1.02, 1.27), (1.4, 1.3), (1.4, 1.0), (0, .9), (-1.4, 1.0)]), INK, 220); both([(1.4, 1.34), (1.1, 1.3), (.86, 1.13), (.3, 1.045), (0, 1.04), (0, .965), (.4, .975), (.95, 1.03), (1.4, 1.16)], LIME, 170); both([(0, .955), (.4, .962), (.95, 1.01), (.95, .99), (.4, .94), (0, .93)], (44, 76, 206)); p.words("100%ELÉTRICO", 1.4, 1.185, .055, LEAF, style="Bold", anchor="m"); p.words("CAIO", 1.4, 1.085, .055, (205, 208, 212), style="Bold", anchor="m", wide=.24); p.words("eletra", 1.4, .82, .05, (205, 208, 212), style="Bold", anchor="m")
    both([(0, .33), (1.4, .33), (1.4, .68), (.95, .54), (.35, .5), (0, .5)], LIME, 170); both([(1.24, 1.0), (.8, .87), (.86, .74), (1.02, .68), (1.27, .8)], (206, 214, 222), 250); both([(1.2, .93), (.9, .84), (.93, .79), (1.2, .87)], (120, 128, 138)); p.rect(1.2, .56, 1.6, .69, (226, 226, 228), .01); p.words("SJC4E12", 1.4, .59, .07, (20, 20, 24), style="Bold", anchor="m"); p.words("4012", .55, .6, .07, (235, 235, 235), style="Bold"); [p.line(f([(x, .9), (x * .92, .72)]), (10, 10, 11), .006) for x in (-.7, .7)]
    out["front"] = p
    p = Picture(FACE, INK); p.rect(0, 2.98, 2.8, 3.7, LIME, 0, 170); both([(1.2, .33), (1.4, .33), (1.4, 3.1), (1.2, 3.1)], LIME, 170); p.rect(0, .33, 2.8, .56, LIME, 0, 170); glass(p, .5, 1.95, 2.3, 2.62, rng, False); p.words("100%", 1.4, 1.55, .28, LEAF, style="Bold Condensed", anchor="m", stripes=.045); p.words("ELÉTRICO", 1.4, 1.27, .2, LEAF, style="Bold Condensed", anchor="m"); [p.rect(.6, .72 + i * .06, 2.2, .75 + i * .06, (6, 6, 7)) for i in range(7)]; p.rect(1.2, .585, 1.6, .7, (226, 226, 228), .01); p.words("SJC4E12", 1.4, .61, .065, (20, 20, 24), style="Bold", anchor="m"); p.words("4012", 1.4, 2.76, .11, (240, 240, 240), style="Bold", anchor="m")
    for k in (1, -1): a = 1.4 + k * 1.09; p.rect(a - .075, 1.05, a + .075, 1.75, (20, 8, 8), .03); p.rect(a - .06, 1.5, a + .06, 1.72, (190, 24, 24), .02, 240); p.rect(a - .06, 1.27, a + .06, 1.47, (226, 120, 20), .02, 240); p.rect(a - .06, 1.08, a + .06, 1.24, (206, 30, 30), .02, 240)
    out["back"] = p
    p = Picture((12.6, 3.7), (40, 42, 45)); p.rect(0, 1.0, 12.6, 1.6, LIME); p.rect(0, 3.12, 12.6, 3.7, LIME); [p.line([(a, 1.6), (a, 3.1)], (26, 27, 29), .015) for a in np.arange(1, 12, 1.1)]; out["roof"] = p
    return out


def frota(colour, dark, light, number, plate):
    """Regular city bus since 2021: silver with one colour per operating lot (1 blue, 2 orange, 3 green), black window band (Caio Apache Vip and alike)."""
    silver, grey, white = (176, 179, 183), (120, 123, 128), (236, 237, 238)

    def paint(rng):
        out = {}
        for name in ("left", "right"):
            left = name == "left"; s = (lambda z: F + .1 - z) if left else (lambda z: z + B + .1); p = Picture(SIDE, silver); X = lambda q: [(s(z), y) for z, y in q]; p.g.rectangle((0, 0, *p.img.size), fill=130)
            p.rect(0, 2.98, 12.6, 3.7, silver, 0, 130); p.rect(0, 3.12, 12.6, 3.3, colour); p.rect(0, 1.52, 12.6, 2.86, (18, 19, 21), 0, 200); p.rect(0, .33, 12.6, .5, grey)
            p.poly(X([(-2.2, .33), (-3.4, 1.0), (-4.3, 1.52), (-6.8, 1.52), (-6.8, .33)]), colour); p.poly(X([(-3.0, .33), (-4.3, 1.02), (-5.0, 1.52), (-5.5, 1.52), (-4.6, .9), (-3.9, .33)]), dark); p.poly(X([(-4.2, .33), (-4.9, .86), (-5.8, 1.52), (-6.05, 1.52), (-5.1, .8), (-4.7, .33)]), light); p.poly(X([(5.05, .33), (6, .33), (6, 1.02), (5.35, .98), (5.05, .7)]), silver)
            p.line([(0, 1.505), (12.6, 1.505)], colour, .02); p.line([(0, 1.06), (12.6, 1.06)], (128, 131, 136), .012)
            wins = np.array([2.42, 1.12, -.18, -1.48, -2.78, -4.08, -5.38]) if left else np.array([3.66, 2.36, 1.06, -.24, -2.2, -3.3, -4.4, -5.5])
            for z0, z1 in zip(wins, wins[1:]):
                if not left and z0 == -.24: continue
                glass(p, s(z0 - .03), 1.6, s(z1 + .03), 2.72, rng, tone=1.5, r=.09); a, b = sorted((s(z0 - .06), s(z1 + .06))); p.rect(a, 2.34, b, 2.37, (12, 12, 13)); p.line([((a + b) / 2, 2.36), ((a + b) / 2, 2.7)], (12, 12, 13), .03)
            for z in (AXLE, -AXLE): (x, y), = p.at([(s(z), TYRE)]); r = .7 * p.k; p.d.ellipse((x - r, y - r, x + r, y + r), fill=(44, 45, 48)); r = .645 * p.k; p.d.ellipse((x - r, y - r, x + r, y + r), fill=(12, 12, 13))
            p.poly(X([(5.14, 1.52), (6, 1.5), (6, 2.98), (5.1, 2.98)]), (22, 25, 28), 235); p.poly(X([(4.98, 1.4), (5.16, 1.36), (5.16, 2.98), (4.98, 2.98)]), silver)
            trims(p, s, left); p.words(number, s(3.9 if left else 2.5), 2.89, .13, white, style="Bold"); crest(p, s(1.3 if left else 2.05), 1.29, .22); t = s(1.12 if left else 2.23); p.words("PREFEITURA", t, 1.31, .05, (40, 42, 46), style="Light"); p.words("SÃO JOSÉ DOS CAMPOS", t, 1.21, .05, (40, 42, 46), style="Bold")
            a = s(.2) if left else s(.9); p.rect(a, 1.18, a + .24, 1.42, (24, 92, 190), .02); p.disc(a + .11, 1.375, .02, white); p.line([(a + .11, 1.35), (a + .11, 1.28), (a + .17, 1.28), (a + .19, 1.22)], white, .016); p.d.arc([*p.at([(a + .05, 1.32)])[0], *p.at([(a + .16, 1.2)])[0]], 60, 260, fill=white, width=int(.014 * p.k))
            if left:
                p.rect(s(4.86), 1.5, s(3.3), 2.66, (18, 19, 21), .08); p.rect(s(4.78), 1.56, s(3.38), 2.58, (96, 108, 110), .07, 235); p.rect(s(4.78), 1.56, s(3.38), 1.98, (58, 66, 68), .06); p.line([(s(4.08), 1.56), (s(4.08), 2.58)], (14, 14, 15), .035)
                [p.rect(s(-5.5), .62 + i * .07, s(-6.2), .655 + i * .07, tuple(v // 2 for v in dark)) for i in range(9)]
            else:
                p.rect(s(4.98), 2.6, s(3.62), 2.98, (24, 25, 27))
                for z0, z1, w in ((4.92, 3.88, "ENTRADA"), (-.36, -1.62, "SAÍDA"), (-4.2, -5.3, "SAÍDA")):
                    a0, a1 = sorted((s(z0), s(z1))); p.rect(a0 - .04, .4, a1 + .04, 2.7, (14, 14, 15), .03); mid = (a0 + a1) / 2; p.rect(a0, .4, a1, .44, (222, 184, 24))
                    for k, (u0, u1) in enumerate(((a0, mid - .012), (mid + .012, a1))): p.rect(u0, .46, u1, 2.62, (26, 27, 29), .03); p.rect(u0 + .06, .56, u1 - .06, 2.55, (62, 70, 72), .05, 235); p.rect(u0 + .06, .56, u1 - .06, 1.2, (36, 40, 43), .05); p.line([(u0 + .1, 1.42), (u1 - .1, 1.05)] if k else [(u0 + .1, 1.05), (u1 - .1, 1.42)], (222, 184, 24), .035)
                    p.words(w, mid, 2.48, .055, (222, 184, 24), style="Bold", anchor="m")
            out[name] = p
        p = Picture(FACE, silver); f = lambda q: [(x + 1.4, y) for x, y in q]; both = lambda q, c, g=None: [p.poly(f([(k * x, y) for x, y in q]), c, g) for k in (1, -1)]; p.g.rectangle((0, 0, *p.img.size), fill=130)
        p.poly(f([(-1.12, 1.3), (0, 1.2), (1.12, 1.3), (1.13, 2.6), (1.05, 3.06), (-1.05, 3.06), (-1.13, 2.6)]), (17, 18, 20), 240)
        for i in range(44): t = i / 44; p.poly(f([(-1.03, 1.52 + t), (1.03, 1.52 + t), (1.03, 1.548 + t), (-1.03, 1.548 + t)]), tuple(int(a + (b - a) * t) for a, b in ((44, 84), (52, 98), (56, 106))))
        p.poly(f([(-1.03, 1.4), (0, 1.32), (1.03, 1.4), (1.0, 1.6), (-1.0, 1.58)]), (28, 29, 31)); p.rect(1.8, 1.6, 2.25, 2.12, (38, 44, 54), .08); p.rect(1.9, 1.5, 2.18, 1.68, (16, 16, 17), .1); [p.rect(x + 1.4, 1.6, x + 1.43, 2.5, (176, 148, 30)) for x in (-.66, -.2, .2)]; p.line(f([(0, 1.36), (0, 2.54)]), (16, 17, 18), .02); p.rect(.58, 1.48, .76, 1.66, (24, 92, 190), .01); p.rect(.42, 2.64, 2.38, 2.94, (12, 13, 15), .05, 240)
        p.poly(f([(-1.04, 1.17), (-.95, 1.2), (0, 1.12), (.95, 1.2), (1.04, 1.17), (1.0, .95), (.8, .72), (0, .66), (-.8, .72), (-1.0, .95)]), colour); p.poly(f([(-.95, 1.2), (0, 1.12), (.95, 1.2), (.7, 1.06), (0, 1.0), (-.7, 1.06)]), (20, 21, 23)); [p.line(f([(-.8 + i * .02, 1.14 - i * .03), (0, 1.08 - i * .03), (.8 - i * .02, 1.14 - i * .03)]), (44, 46, 49), .008) for i in range(3)]
        both([(1.27, 1.04), (.82, .92), (.86, .76), (1.0, .7), (1.27, .82)], (24, 25, 28), 220); both([(1.24, 1.0), (.88, .9), (.91, .79), (1.02, .75), (1.24, .84)], (214, 220, 226), 250); [p.disc(1.4 + k * a, .87, .05, (150, 158, 166), (90, 94, 100)) for k in (1, -1) for a in (1.0, 1.14)]
        p.disc(1.4, .93, .075, (30, 31, 33), (206, 209, 213), .012); [p.line([(1.4, .93), (1.4 + .06 * np.cos(a), .93 + .06 * np.sin(a))], (206, 209, 213), .012) for a in np.radians((90, 210, 330))]; p.words(number, .72 if number[0] != "3" else .74, .86, .1, white, style="Bold"); p.rect(1.2, .56, 1.6, .69, (226, 226, 228), .01); p.words(plate, 1.4, .59, .07, (20, 20, 24), style="Bold", anchor="m"); p.rect(.55, .37, 2.25, .5, (34, 35, 38), .03); out["front"] = p
        p = Picture(FACE, silver); p.g.rectangle((0, 0, *p.img.size), fill=130); p.rect(0, .33, 2.8, 1.45, colour); p.poly([(0, .9), (1.3, 1.45), (2.0, 1.45), (0, .55)], dark); p.poly([(1.3, .33), (2.8, 1.1), (2.8, .8), (1.9, .33)], light); p.rect(.28, 1.75, 2.52, 2.92, (17, 18, 20), .1, 240); glass(p, .36, 1.82, 2.44, 2.62, rng, False, 1.4); p.words(number, 2.35, 1.55, .11, (40, 42, 46), style="Bold", anchor="r"); crest(p, .62, 1.6, .2); p.words("PREFEITURA SÃO JOSÉ DOS CAMPOS", .8, 1.57, .045, (40, 42, 46), style="SemiBold"); [p.rect(.75, .72 + i * .06, 2.05, .745 + i * .06, tuple(v // 2 for v in dark)) for i in range(6)]; p.rect(1.2, .585, 1.6, .7, (226, 226, 228), .01); p.words(plate, 1.4, .61, .065, (20, 20, 24), style="Bold", anchor="m"); p.rect(.2, .36, 2.6, .5, (40, 41, 44), .02)
        for k in (1, -1): a = 1.4 + k * 1.09; p.rect(a - .075, 1.05, a + .075, 1.75, (20, 8, 8), .03); p.rect(a - .06, 1.5, a + .06, 1.72, (190, 24, 24), .02, 240); p.rect(a - .06, 1.27, a + .06, 1.47, (226, 120, 20), .02, 240); p.rect(a - .06, 1.08, a + .06, 1.24, (206, 30, 30), .02, 240)
        out["back"] = p; p = Picture((12.6, 3.7), (188, 190, 193)); [p.line([(a, 1.0), (a, 3.7)], (160, 162, 166), .015) for a in np.arange(1, 12, 1.1)]; out["roof"] = p; return out
    return paint


def sheet(pictures, sign):
    """Lay the pictures on one sheet, with wheel, plain colours and the lit sign."""
    img, gloss = np.zeros((SHEET, SHEET, 3)) + 20, np.zeros((SHEET, SHEET)) + 60
    for k, p in pictures.items(): c, g = p.done(); c, g = (c[:784], g[:784]) if k == "roof" else (c, g); x, y = PLACE[k]; img[y:y + c.shape[0], x:x + c.shape[1]], gloss[y:y + c.shape[0], x:x + c.shape[1]] = c, g
    n = 1000; w = Image.new("RGB", (n, n), (24, 24, 25)); d = ImageDraw.Draw(w); disc = lambda r, c: d.ellipse((500 - r, 500 - r, 500 + r, 500 + r), fill=c); g = Image.new("L", (n, n), 30); e = ImageDraw.Draw(g)
    for r, c in ((478, (30, 30, 31)), (450, (25, 25, 26)), (400, (32, 32, 33)), (300, (20, 20, 21)), (288, (196, 199, 203)), (268, (150, 153, 158)), (258, (186, 189, 193)), (160, (130, 133, 138)), (148, (170, 173, 178)), (96, (96, 98, 102)), (60, (60, 62, 66))): disc(r, c)
    for a in np.arange(10) * np.pi / 5: x, y = 500 + np.cos(a) * 214, 500 + np.sin(a) * 214; d.ellipse((x - 27, y - 27, x + 27, y + 27), fill=(24, 24, 26)); x, y = 500 + np.cos(a + .314) * 128, 500 + np.sin(a + .314) * 128; d.ellipse((x - 13, y - 13, x + 13, y + 13), fill=(222, 224, 227), outline=(70, 70, 74), width=3)
    e.ellipse((212, 212, 788, 788), fill=230); x, y = PLACE["wheel"]; img[y:y + n, x:x + n], gloss[y:y + n, x:x + n] = np.asarray(w), np.asarray(g); x, y = PLACE["misc"]
    for i, (c, s) in enumerate((((10, 10, 11), 10), ((34, 35, 38), 120), ((150, 153, 158), 200), ((225, 226, 228), 150), (LIME, 170), ((190, 24, 24), 200), ((235, 125, 20), 200), ((240, 240, 235), 240))): img[y:y + 80, x + 80 * i:x + 80 * i + 80], gloss[y:y + 80, x + 80 * i:x + 80 * i + 80] = c, s
    s = Image.new("RGB", (680, 100), (8, 8, 9)); f = ImageFont.truetype(FONTS + "bahnschrift.ttf", 74); f.set_variation_by_name("SemiBold"); ImageDraw.Draw(s).text((340, 52), sign, (255, 214, 120), f, anchor="mm"); a = np.asarray(s, float).copy(); a[::4] *= .35; a[:, ::4] *= .35; img[y + 200:y + 300, x:x + 680] = a
    return img, gloss


# ---------- model ----------
def material(name, shader, alpha=False, **p):
    base = dict(ksAmbient=.24, ksDiffuse=.24, ksSpecular=.4, ksSpecularEXP=90, ksAlphaRef=0, ksEmissive=0, fresnelC=.05, fresnelEXP=4, fresnelMaxLevel=.55) | (dict(isAdditive=1, useDetail=0, detailUVMultiplier=1, shadowBiasMult=0, nmObjectSpace=0, sunSpecular=0, sunSpecularEXP=0) if "Multi" in shader else {}) | p
    tex_ = [("txDiffuse", 0, "bus_d.dds")] + ([("txNormal", 1, "bus_n.dds"), ("txMaps", 2, "bus_m.dds"), ("txDetail", 3, "bus_w.dds")] if "Multi" in shader else []); return {"name": name, "shader": shader, "blend": int(alpha), "alpha_test": 0, "depth": 0, "props": [(k, (float(v),) + (0.0,) * 9) for k, v in base.items()], "samples": tex_}


MATS = {k: material(k, "ksPerPixelMultiMap") for k in ("pintura", "roda")} | {"interior": material("interior", "ksPerPixel", ksSpecular=.05), "placa": material("placa", "ksPerPixel", ksSpecular=.1)} | {k: material(k, "ksPerPixelReflection", fresnelC=.08) for k in ("cromado", "farol", "lanterna", "freio", "seta_e", "seta_d")} | {"letreiro": material("letreiro", "ksPerPixel", ksEmissive=1.2)}


def build(kind, lod):
    """Meshes of a bus at one level of detail: body parts, and four wheels round their own middle."""
    look = KINDS[kind]; m, n = Mesh(), (12, 6, 3)[lod]; rows = body(m, n, look); fine = lod < 2; mir = [("L", 1), ("R", -1)]
    sq = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]; st = (.09, .16, .4)[lod]
    for g in (1, -1): patch(m, rows, "farol", [(g * x, y) for x, y in look["lamp"]], step=st); patch(m, rows, "seta_e" if g > 0 else "seta_d", [(g * x, y) for x, y in ((1.2, .87), (.93, .79), (.93, .755), (1.2, .83))], step=st, off=.018); patch(m, rows, "lanterna", sq(g * 1.03, 1.08, g * 1.15, 1.24), -1, step=st); patch(m, rows, "freio", sq(g * 1.03, 1.5, g * 1.15, 1.72), -1, step=st); patch(m, rows, "seta_e" if g > 0 else "seta_d", sq(g * 1.03, 1.27, g * 1.15, 1.47), -1, step=st)
    a = Mesh(); patch(a, rows, "letreiro", sq(-.94, 2.67, .94, 2.91), step=st, off=.015); P, N, UV = a.parts["letreiro"][0]; x, y = PLACE["misc"]; m.add("letreiro", P, N, np.c_[(x + (P[:, 0] + .94) / 1.88 * 680) / SHEET, (y + 200 + (2.91 - P[:, 1]) / .24 * 100) / SHEET])
    if fine:
        patch(m, rows, "placa", sq(-.2, .56, .2, .69), off=.02, step=st); patch(m, rows, "placa", sq(-.2, .585, .2, .7), -1, off=.02, step=st)
        for g in (1, -1):  # mirrors on bent arms, wipers
            z = 5.25; [m.box("pintura", (g * (1.24 + .07 * k), 2.6 + .03 * k, z + .1 + .16 * k), (.05, .05, .34), SWATCH["black"], turn=g * .5) for k in (0, 1)]; m.box("pintura", (g * 1.40, 2.22, 5.58), (.1, .5, .26), SWATCH["black"], turn=g * .35); m.box("pintura", (g * 1.38, 2.53, 5.56), (.05, .16, .05), SWATCH["black"]); m.box("cromado", (g * 1.385, 2.22, 5.45), (.07, .42, .02), SWATCH["steel"], turn=g * .35)
            for u in ((0, 1) if lod == 0 else (0,)):
                p0, p1 = np.array([g * (.16 + .1 * u), 1.4]), np.array([g * (.5 + .1 * u), 2.15 - .1 * u]); t = np.linspace(0, 1, 6); q = p0 + (p1 - p0) * t[:, None]; z = ahead(rows, q[:, 0], q[:, 1]) + .035; e = np.array([.012, 0, 0]); c = np.c_[q, z]; T = np.stack([c[:-1] - e, c[:-1] + e, c[1:] + e, c[:-1] - e, c[1:] + e, c[1:] - e], 1); m.add("pintura", T, np.tile([0, .1, 1.0], (len(T), 3, 1)), SWATCH["black"])
    for z, l, h, c in look["pods"]: m.box("pintura", (0, 3.38 + h / 2, z), (1.35, h, l), SWATCH[c]); fine and m.box("pintura", (0, 3.38 + h * .5 + .02, z), (1.2, h, l - .15), SWATCH["dark"])
    wheels = {}
    for tag, g, z, dual in (("LF", 1, AXLE, 0), ("RF", -1, AXLE, 0), ("LR", 1, -AXLE, 1), ("RR", -1, -AXLE, 1)): w = Mesh(); wheel(w, f"roda_{tag}", g, dual, (28, 16, 9)[lod]); wheels[tag] = ((g * (1.08 if not dual else .94), TYRE, z), w)
    return m, wheels


def node(name, mat, tris, shift=(0, 0, 0)):
    """One mesh of the file; equal points are joined."""
    P, N, UV = (np.vstack([t[k] for t in tris]) for k in range(3)); N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9); v = np.zeros((len(P), 11), "<f4"); v[:, :3] = P + shift; v[:, 3:6] = N; v[:, 6:8] = UV; t = np.cross([0, 1.0, 0], N); v[:, 8:] = t / np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    v, i = np.unique(v.round(5), axis=0, return_inverse=True); i = i.ravel(); c = (v[:, :3].min(0) + v[:, :3].max(0)) / 2; assert len(v) < 65536, name
    return {"type": 2, "name": name, "active": 1, "flags": (1, 1, 0), "vertices": v.astype("<f4").tobytes(), "indices": i.astype("<u2").tobytes(), "material": list(MATS).index(mat), "layer": 0, "lod_in": 0.0, "lod_out": 0.0, "sphere": (*map(float, c), float(np.linalg.norm(v[:, :3] - c, axis=1).max())), "renderable": 1, "children": []}


def group(name, kids, at=(0, 0, 0)): return {"type": 1, "name": name, "active": 1, "matrix": (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, *map(float, at), 1), "children": kids}


def make(kind, out):
    """Three files of a bus, by distance, and the wheels."""
    img, gloss = sheet(KINDS[kind]["paint"](np.random.default_rng(1)), KINDS[kind]["sign"]); Image.fromarray(np.clip(img, 0, 255).astype("u1")).save(out / f"{kind}.png"); flat = dds(np.full((8, 8, 3), (128, 128, 255.0))); white = dds(np.full((8, 8, 3), 255.0)); spin = {"LF": [], "LR": []}
    for lod, end in enumerate(("", "_b", "_c")):
        cut = (1, 2, 4)[lod]; r = lambda a: np.asarray(Image.fromarray(np.clip(a, 0, 255).astype("u1")).resize((SHEET // cut, SHEET // cut), Image.BOX), float); g = np.asarray(Image.fromarray(np.clip(gloss, 0, 255).astype("u1")).resize((SHEET // cut // 2,) * 2, Image.BOX), float)
        T = [(1, "bus_d.dds", dds(r(img))), (1, "bus_m.dds", dds(np.dstack([g * .8, np.minimum(g * 1.05, 255), g * .85]))), (1, "bus_n.dds", flat), (1, "bus_w.dds", white)]; m, wheels = build(kind, lod); parts = [node(k, k, v) for k, v in m.parts.items()]
        one = [node("rodas", "roda", [(P + at, N, UV) for at, w in wheels.values() for t in w.parts.values() for P, N, UV in t])]
        f = {"version": 5, "extra": None, "textures": T, "materials": list(MATS.values()), "root": group(kind, [group("corpo", parts + [n | {"lod_in": 60.0 if lod == 1 else 0.0} for n in one if lod])])}; (out / f"{kind}{end}.kn5").write_bytes(kn5.dumps(f)); print(f"{kind}{end}: {sum(len(n['indices']) // 6 for n in parts + one)} triangles, {(out / f'{kind}{end}.kn5').stat().st_size / 1e6:.1f} MB")
        if lod < 2: [spin[k].append(wheels[k][1].parts[f"roda_{k}"]) for k in spin]
        if lod == 0: (out / "show").mkdir(exist_ok=True); (out / "show" / f"{kind}.kn5").write_bytes(kn5.dumps(f | {"root": group(kind, parts + one)}))
    import cars  # every bus has the same wheels: models of their own near by, as the script rolls and steers them
    x, y = PLACE["wheel"]
    for k, name in (("LF", "bus_wheel"), ("LR", "bus_wheel_rear")): cars.roller(out / f"{name}.kn5", spin[k], lambda uv: (uv * SHEET - (x, y)) / 1000, img[y:y + 1000, x:x + 1000], gloss[y:y + 1000, x:x + 1000])


def stand(show, data, out):
    """Buses waiting at the bays of the terminals, nose at the platform, as one model of the map. A bay stays empty when its bus would reach into the street."""
    import pickle, shapely, detail
    from surface import Ground, settle
    net = pickle.load(open(out / "heights.pkl", "rb")); settle(net); G = Ground(net); road = pickle.load(open(out / "shapes.pkl", "rb"))[1][0].buffer(-.3); shapely.prepare(road); f = {"version": 5, "extra": None, "textures": [], "materials": []}; kids, used, full = [], {}, 0; order = ["sjc_azul", "sjc_laranja", "sjc_eletrico", "sjc_verde", "sjc_azul", "sjc_verde", "sjc_laranja"]
    for n, p in enumerate(detail.bays(str(data), net["region"])):
        d = p[-1] - p[-2]; d /= np.hypot(*d); r = np.r_[-d[1], d[0]]; mid = p[-1] - d * (F + .5)
        if n % 4 == 3 or road.intersects(shapely.Polygon([mid + d * a + r * b for a, b in ((F, 1.3), (F, -1.3), (-B, -1.3), (-B, 1.3))])): continue
        kind = order[full % len(order)]; full += 1
        if kind not in used:
            m = kn5.loads((show / f"{kind}.kn5").read_bytes()); used[kind] = m, len(f["materials"]); f["textures"] += [(a, f"{kind}_{b}", c) for a, b, c in m["textures"]]; f["materials"] += [q | {"name": f"{kind}_{q['name']}", "samples": [(a, b, f"{kind}_{c}") for a, b, c in q["samples"]]} for q in m["materials"]]
        m, first = used[kind]; y = [float(v) for v in G(*np.array([mid + d * AXLE, mid - d * AXLE]).T)]; z = np.r_[d[0] * 2 * AXLE, y[0] - y[1], d[1] * 2 * AXLE]; z /= np.linalg.norm(z); x = np.cross([0, 1.0, 0], z); x /= np.linalg.norm(x); R = np.stack([x, np.cross(z, x), z]); at = np.r_[mid[0], sum(y) / 2 + .02, mid[1]]
        for q in m["root"]["children"]:
            v = np.frombuffer(q["vertices"], "<f4").reshape(-1, 11).copy()
            for c in (0, 3, 8): v[:, c:c + 3] = v[:, c:c + 3] @ R
            v[:, :3] += at; s = q["sphere"]; kids.append(q | {"name": f"VIS_bus{n}_{q['name']}", "vertices": v.tobytes(), "material": q["material"] + first, "sphere": (*map(float, np.array(s[:3]) @ R + at), s[3]), "lod_out": 120.0 if q["name"] in ("interior", "placa") else 500.0})
    if kids: (out / "models/buses.kn5").write_bytes(kn5.dumps(f | {"root": group("buses", kids)}))
    print(f"buses at the terminal: {full}")


LAMP = ((1.235, .99), (.885, .9), (.915, .795), (1.02, .755), (1.235, .845))
KINDS = {"sjc_eletrico": {"paint": eletrica, "sign": "TERMINAL CENTRAL", "rake": 1, "lamp": ((1.235, .99), (.81, .865), (.865, .745), (1.02, .69), (1.255, .8)), "pods": ((-1.2, 5.2, .13, "dark"), (3.2, 1.5, .1, "black"))},
         "sjc_azul": {"paint": frota((22, 142, 206), (20, 66, 150), (112, 200, 232), "1209", "GHV2B09"), "sign": "PUTIM / TERMINAL", "rake": .3, "lamp": LAMP, "pods": ((1.0, 2.2, .2, "white"),)},
         "sjc_laranja": {"paint": frota((240, 138, 20), (206, 84, 18), (252, 190, 60), "2689", "FQX6C89"), "sign": "NOVO HORIZONTE", "rake": .3, "lamp": LAMP, "pods": ((1.0, 2.2, .2, "white"),)},
         "sjc_verde": {"paint": frota((104, 192, 40), (40, 132, 48), (176, 224, 96), "3294", "GEL3C94"), "sign": "JD. SATÉLITE", "rake": .3, "lamp": LAMP, "pods": ((1.0, 2.2, .2, "white"),)}}

if __name__ == "__main__":
    if sys.argv[1] == "stand": stand(*map(Path, sys.argv[2:5])); sys.exit()
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    for k in sys.argv[2:] or KINDS: make(k, out)
