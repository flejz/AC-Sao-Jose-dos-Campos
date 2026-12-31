"""Well-known buildings modelled one by one on their mapped footprints. Shapes and colours judged from street photos; heights mapped or judged from storeys."""
import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

import network
from buildings import at, cap, from_box, wall
from facades import font, png, sign_sheet, window, worn, write

N, C = 8, 256  # cells per side of the painted sheet, pixels per cell
COLOURS = dict(white=(238, 238, 234), cream=(240, 226, 190), ochre=(228, 178, 98), peach=(222, 176, 140), blue=(24, 112, 200), navy=(34, 60, 92), dark=(48, 48, 50), red=(200, 34, 40), grey=(176, 178, 180), lightblue=(176, 204, 226), slate=(70, 84, 128), yellow=(238, 204, 110),
               orange=(226, 120, 40), green=(34, 92, 66), steel=(200, 204, 208), brick=(150, 84, 62), stone=(206, 190, 160), glass=(40, 58, 74), clay=(178, 92, 60), gold=(250, 206, 40))
CELLS = {k: i for i, k in enumerate(("tower_stripe", "tower_glass", "deck", "arch", "gate", "church", "door", "city_hall", "hotel", "bands", "mall_glass", "round", "office", "shopfront", "belfry", "ward"))}
ORDER = list(COLOURS)


def sheet():
    img = Image.new("RGB", (N * C, N * C), (200, 200, 200)); d = ImageDraw.Draw(img); rng = np.random.default_rng(3)
    for name, k in CELLS.items():
        x, y = k % N * C, k // N * C; R = lambda a, b, c, e, f: d.rectangle((x + a, y + b, x + c - 1, y + e - 1), fill=f); K = COLOURS; W = lambda a, b, w, h, **o: window(d, x + a, y + b, w, h, rng, **o)
        arch = lambda a, b, c, e, f: (d.pieslice((x + a, y + b, x + c, y + b + (c - a)), 180, 360, fill=f), R(a, b + (c - a) // 2, c, e, f))
        if name == "tower_stripe": R(0, 0, C, C, (44, 62, 80)); [R(i, 0, i + 2, C, (66, 84, 100)) for i in range(0, C, 32)]; R(0, 140, C, C, (232, 234, 234))
        elif name == "tower_glass": R(0, 0, C, C, (40, 58, 78)); [R(i, 0, i + 2, C, (62, 80, 98)) for i in range(0, C, 32)]; R(0, 0, C, 5, (62, 80, 98)); R(0, 128, C, 132, (54, 72, 90))
        elif name == "deck": R(0, 0, C, C, (24, 25, 28)); R(0, 120, C, C, (226, 226, 220)); R(0, 0, 16, C, (206, 206, 200)); [R(i, 92, i + 26, 100, (190, 186, 160)) for i in (60, 160)]
        elif name in ("arch", "gate"):
            R(0, 0, C, C, (236, 208, 130)); R(0, 0, C, 22, (222, 164, 74)); R(0, 208, C, C, (222, 164, 74)); R(0, 0, 28, C, (222, 164, 74)); arch(52, 48, 232, 208 if name == "arch" else C, (222, 164, 74)); arch(64, 60, 220, 186 if name == "arch" else C, (240, 236, 222) if name == "arch" else (40, 34, 30))
            if name == "gate": [R(i, 140, i + 3, C, (90, 80, 70)) for i in range(66, 220, 14)]
        elif name in ("church", "door", "belfry"):
            R(0, 0, C, C, K["lightblue"]); [R(a, 0, a + 22, C, K["white"]) for a in (0, 234)]; R(0, 0, C, 16, K["white"])
            if name == "church": arch(88, 40, 168, 176, K["white"]); arch(100, 52, 156, 164, (54, 70, 88)); [R(100, b, 156, b + 3, K["white"]) for b in range(90, 160, 24)]; R(0, 226, C, C, (150, 150, 152))
            elif name == "door": arch(76, 60, 180, C, K["white"]); arch(90, 74, 166, C, (74, 48, 34)); R(126, 110, 130, C, (40, 26, 20))
            else: arch(80, 60, 176, 220, K["white"]); arch(94, 74, 162, 210, (30, 32, 38))
        elif name == "city_hall": R(0, 0, C, C, (54, 60, 70)); R(0, 116, C, 176, (240, 236, 224)); R(0, 176, C, C, (234, 164, 84)); [R(i, 0, i + 4, 116, (120, 126, 134)) for i in range(0, C, 43)]
        elif name == "hotel": R(0, 0, C, C, (232, 220, 192)); R(0, 0, C, 10, (208, 194, 164)); R(0, 0, 10, C, (212, 198, 168)); W(62, 70, 132, 120, frame=(96, 84, 70)); R(52, 190, 204, 204, (206, 192, 160))
        elif name == "bands": R(0, 0, C, C, (216, 216, 210)); R(0, 60, C, 96, (150, 150, 146)); R(0, 160, C, 196, (150, 150, 146)); [R(0, i, C, i + 1, (190, 190, 186)) for i in range(0, C, 32)]
        elif name == "mall_glass": R(0, 0, C, C, K["cream"]); W(20, 40, 216, 170, glass=(66, 112, 176), frame=K["white"], panes=4, curtain=0)
        elif name == "round": R(0, 0, C, C, (232, 214, 172)); R(0, 0, C, 12, (200, 182, 142)); R(0, 128, C, 132, (206, 188, 148)); W(70, 36, 116, 66, glass=(60, 70, 80)); W(70, 160, 116, 66, glass=(60, 70, 80))
        elif name == "office": R(0, 0, C, C, (220, 218, 210)); W(0, 70, 256, 110, panes=6, curtain=0); R(0, 180, C, 190, (170, 168, 160))
        elif name == "shopfront": R(0, 0, C, C, (230, 200, 160)); R(8, 30, C - 8, C, (78, 66, 50)); [R(i, 30, i + 5, C, (180, 150, 90)) for i in range(8, C, 60)]; [R(14 + 60 * i, 150, 60 + 60 * i, 210, tuple(int(v) for v in rng.uniform(110, 210, 3) * (1, .8, .5))) for i in range(4)]
        elif name == "ward": R(0, 0, C, C, (236, 234, 226)); R(0, 214, C, C, (60, 130, 150)); W(44, 66, 168, 100, panes=4, frame=(244, 244, 244))
    img = worn(img, 5, .5, False)
    img = img if isinstance(img, Image.Image) else Image.fromarray(np.asarray(img).astype("u1")); d = ImageDraw.Draw(img)
    for i, k in enumerate(ORDER): x, y = i % N * C, (N - 1 - i // N) * C; d.rectangle((x, y, x + C - 1, y + C - 1), fill=COLOURS[k])
    return img


SIGNS = {"vale": ("VALE SUL SHOPPING", (238, 238, 234), (200, 34, 40)), "renner": ("RENNER", (200, 34, 40), (255, 255, 255)), "rchlo": ("RCHLO", (40, 40, 42), (255, 255, 255)), "cinema": ("CINÉPOLIS", (30, 60, 140), (255, 255, 255)), "colinas": ("COLINAS SHOPPING", (238, 238, 234), (60, 66, 70)), "green": ("GREEN TOWER", (40, 58, 74), (240, 240, 240)),
         "tulip": ("GOLDEN TULIP", (40, 48, 90), (250, 220, 120)), "center": ("CENTERVALE SHOPPING", (190, 194, 198), (60, 60, 64)), "ype": ("PADARIA FLOR DO YPÊ", (24, 112, 200), (255, 255, 255)), "posto": ("AUTO POSTO FLOR DE YPÊ", (24, 84, 170), (250, 206, 40)), "mercado": ("MERCADO MUNICIPAL", (222, 164, 74), (90, 50, 20)), "hosp": ("HOSPITAL MUNICIPAL", (236, 234, 226), (30, 90, 120)),
         "hall": ("PREFEITURA MUNICIPAL", (240, 236, 224), (40, 60, 90)), "camara": ("CÂMARA MUNICIPAL", (220, 218, 210), (40, 50, 60)), "dimas": ("CATEDRAL SÃO DIMAS", (232, 214, 172), (90, 70, 40)), "pav": ("PAVILHÃO DE EXPOSIÇÕES", (150, 84, 62), (245, 240, 230)), "c": ("C", (190, 194, 198), (200, 34, 40)), "terminal": ("TERMINAL CENTRAL", (24, 92, 62), (255, 255, 255))}


class Kit:
    """Boxes, painted walls and lettering on one shared sheet, so all landmarks together cost two materials."""

    def __init__(self, B, m, G, reach, uv):
        self.B, self.m, self.G, self.reach, self.sign_uv = B, m, G, reach, uv

    def ring(self, P):
        r = shapely.get_coordinates(shapely.geometry.polygon.orient(P, 1).exterior); A, D = r[:-1], r[1:]; L = np.hypot(*(D - A).T); ok = L > .2; A, D, L = A[ok], D[ok], L[ok]; d = (D - A) / L[:, None]
        return A, D, L, d, np.c_[d[:, 1], np.zeros(len(d)), -d[:, 0]]

    def base(self, P):
        r = shapely.get_coordinates(P.exterior); y = self.G(*r.T); return float(y.min()), float(y[np.argmin(self.reach.query(r)[0])])

    def colour(self, k):
        i = ORDER.index(k); return (i % N + .5) / N, (N - 1 - i // N + .5) / N

    def plain(self, P, y0, y1, colour, top=None, solid=False):
        """Plain painted block with a flat roof."""
        A, D, L, d, n = self.ring(P); u, v = self.colour(colour); wall(self.B, ("marks", "1WALL" if solid else "VIS", 1, 0), A, D, y0, y1, u, u, v, v, n)
        if top is not False: self.lid(P, y1, top or colour)

    def lid(self, P, y, colour):
        u, v = self.colour(colour); r = shapely.get_coordinates(P.exterior)[:-1]; t = shapely.constrained_delaunay_triangles(P); q = shapely.get_coordinates(t).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
        self.m.add(("marks", "VIS", 1, 0), at(q, y), np.tile([0, 1.0, 0], (len(q), 1)), np.tile([u, v], (len(q), 1)), np.arange(len(q)).reshape(-1, 3))

    def bays(self, P, y0, y1, cell, w, h, pick=None, edges=None, lift=0.0):
        """Repeat one painted cell, w wide and h high, over the walls. pick(i, j, row, rows, columns) may name another cell."""
        A, D, L, d, n = self.ring(P); rows = max(1, int(round((y1 - y0) / h))); parts = {}
        for i in range(len(L)):
            if edges is not None and not edges[i]: continue
            k = max(1, int(round(L[i] / w)))
            for j in range(k):
                for r in range(rows): parts.setdefault(pick(i, j, r, rows, k) if pick else cell, []).append((i, j / k, (j + 1) / k, r))
        for c, q in parts.items():
            i, f, g, r = (np.array(v) for v in zip(*q)); x, y = CELLS[c] % N / N, CELLS[c] // N / N; e = 1.5 / (N * C); o = n[i][:, [0, 2]] * lift; hh = (y1 - y0) / rows
            a, b = A[i] + d[i] * (L[i] * f)[:, None] + o, A[i] + d[i] * (L[i] * g)[:, None] + o; lo = y0 + r * hh; t = lambda u, v: np.tile([u, v], (len(i), 1))
            self.B.add(("marks", "VIS", 1, 0), at(a, lo), at(b, lo), at(b, lo + hh), at(a, lo + hh), [t(x + e, y + 1 / N - e), t(x + 1 / N - e, y + 1 / N - e), t(x + 1 / N - e, y + e), t(x + e, y + e)], n[i])

    def bar(self, c, d, a, b, y0, y1, colour):
        """Box centred on c: a half long along d, b half wide."""
        c, d = np.asarray(c, float), np.asarray(d, float); r = np.array([-d[1], d[0]]); self.plain(shapely.Polygon([c - d * a - r * b, c + d * a - r * b, c + d * a + r * b, c - d * a + r * b]), y0, y1, colour)

    def tube(self, c, r, y0, y1, colour, top=None, sides=16):
        a = np.arange(sides) * 2 * np.pi / sides; P = shapely.Polygon(np.c_[np.cos(a), np.sin(a)] * r + c); self.plain(P, y0, y1, colour) if top is None else self.cone(c, r, top, y0, y1, colour, sides)

    def cone(self, c, r0, r1, y0, y1, colour, sides=16):
        a = np.arange(sides + 1) * 2 * np.pi / sides; o = np.c_[np.cos(a), np.sin(a)]; p, q = c + o * r0, c + o * r1; n = np.c_[o[:, 0], np.full(len(o), (r0 - r1) / (y1 - y0)), o[:, 1]]; n = (n[1:] + n[:-1]) / 2; n /= np.linalg.norm(n, axis=1)[:, None]; t = np.tile(self.colour(colour), (sides, 1))
        self.B.add(("marks", "VIS", 1, 0), at(p[:-1], y0), at(p[1:], y0), at(q[1:], y1), at(q[:-1], y1), [t] * 4, n)

    def dome(self, c, r, y, h, colour):
        a = np.linspace(0, np.pi / 2, 6)
        for s, e in zip(a, a[1:]): self.cone(c, r * np.cos(s), r * np.cos(e), y + h * np.sin(s), y + h * np.sin(e), colour)

    def sign(self, name, c, d, n, y, w, h=None, upright=False):
        """Lettering centred on c, reading left to right for someone looking at it; n points at them."""
        u0, v0, u1, v1 = self.sign_uv[name]; h = h or w * 96 / 768; d = np.array([n[1], -n[0]]); a, b = c - d * w / 2, c + d * w / 2; f = lambda q, z: np.array([[q[0], z, q[1]]]); uv = ((u0, v1), (u1, v1), (u1, v0), (u0, v0)); uv = uv[3:] + uv[:3] if upright else uv
        self.B.add(("mark_signs", "VIS", 1, 0), f(a, y), f(b, y), f(b, y + h), f(a, y + h), [np.array([t]) for t in uv], np.array([[n[0], 0, n[1]]]))

    def fronts(self, P, least=12):
        """Walls ordered by how close a street passes in front of them: (middle, direction, normal, length)."""
        A, D, L, d, n = self.ring(P); mid = (A + D) / 2; n = n[:, [0, 2]]; s = self.reach.query(mid + n * 10)[0] - np.minimum(L, 60) * .5; return [(mid[i], d[i], n[i], L[i]) for i in np.argsort(s) if L[i] >= least]

    def totem(self, c, d, name, y, h=17, w=2.6):
        r = np.array([-d[1], d[0]]); self.bar(c, d, w / 2 + .25, .5, y - .5, y + h, "steel")
        for s in (1, -1): self.sign(name, c + r * s * .52, d, r * s, y + h * .35, w, h * .55, True)


def vale_sul(k, P):
    y0, y = k.base(P); k.plain(P, y0 - .6, y + 5.5, "ochre", False, True); k.plain(P.buffer(.12, join_style="mitre"), y + 5.5, y + 12.5, "cream", "grey"); k.plain(P.buffer(.4, join_style="mitre"), y + 12.5, y + 13.1, "white", "grey")
    A, D, L, d, n = k.ring(P); k.bays(P.buffer(.14, join_style="mitre"), y + 6.6, y + 10.4, "mall_glass", 5.5, 3.8, edges=[24 < v < 90 for v in k.ring(P.buffer(.14, join_style="mitre"))[2]])
    F = k.fronts(P, 40)
    for c, e, o, w in F[:3]: k.sign("vale", c + o * .5, e, o, y + 10.7, 14)
    c, e, o, w = F[0]; k.sign("cinema", c + e * w * .3 + o * .5, e, o, y + 7, 12)
    for s, p in (("renner", (-1597.0, 1800.0)), ("rchlo", (-1589.0, 1818.0)), ("vale", (-1580.0, 1838.0))): p = np.array(p); k.totem(p, np.array([.98, .2]), s, float(k.G(*p[:, None])[0]), 16)
    k.tube(np.array([-1640.0, 1965.0]), 2.6, y, y + 27, "white")  # water tower


def colinas(k, P):
    y0, y = k.base(P); k.plain(P, y0 - .6, y + 11.5, "white", "grey", True); k.plain(P.buffer(.25, join_style="mitre"), y + 11.5, y + 12.2, "grey", "grey"); F = k.fronts(P, 35)
    for c, e, o, w in F[:3]: k.sign("colinas", c + o * .3, e, o, y + 7.2, 16)
    c, e, o, w = F[0]; k.bar(c - o * 9 + e * w * .3, e, 7, 7, y + 11, y + 23, "white"); k.bar(c - o * 9 + e * w * .3, e, 7.6, 2.2, y + 23, y + 29.5, "grey")
    for s in (1, -1): k.sign("colinas", c - o * 9 + e * w * .3 + o * s * 2.25, e * s, o * s, y + 23.6, 15, 5)


def green_tower(k, P):
    y0, y = k.base(P); k.plain(P.buffer(-.1), y0 - .6, y + 6, "glass", "dark", True); storeys = 24; step = lambda i, j, r, n, c: "tower_stripe" if r < 14 + 4 * (1 - abs(2 * (j + .5) / c - 1)) + (j * 7 + i * 5) % 3 else "tower_glass"
    k.bays(P, y + 6, y + 6 + storeys * 3.7, "tower_stripe", 3.2, 3.7, step); k.lid(P, y + 6 + storeys * 3.7, "dark"); c, e, o, w = k.fronts(P)[0]; k.bar(c + o * 5, e, w * .42, 5, y + 5, y + 6, "white"); k.sign("green", c + o * 10.05, e, o, y + 5.05, 7, .9)
    for f in (-.35, .35): k.bar(c + o * 9 + e * w * f, e, .3, .3, y - 1, y + 5, "white")


def tulip(k, P):
    y0, y = k.base(P); k.plain(P.buffer(-.05), y0 - .6, y + 4.5, "stone", None, True); k.bays(P, y + 4.5, y + 4.5 + 10 * 3.3, "hotel", 3.3, 3.3); top = y + 4.5 + 10 * 3.3; k.plain(P.buffer(.3, join_style="mitre"), top, top + 1.6, "cream", "grey"); q = P.representative_point(); c = np.array([q.x, q.y]); _, e, o, w = k.fronts(P)[0]
    k.bar(c, e, 6, 4, top + 1.6, top + 6.5, "cream")
    for s in (1, -1): k.sign("tulip", c + o * s * 4.1, e * s, o * s, top + 3.2, 11, 2.2)


def centervale(k, P):
    y0, y = k.base(P); k.plain(P.buffer(-.1), y0 - .6, y + 1, "grey", False, True); F = k.fronts(P, 40); A, D, L, d, n = k.ring(P); deck = [np.hypot(*(a + (b - a) / 2 - np.array([-540.0, -40.0]))) < 120 for a, b in zip(A, D)]
    k.bays(P, y, y + 13.5, "bands", 13.5, 13.5, edges=[not v for v in deck]); k.bays(P, y, y + 15, "deck", 5, 3.0, edges=deck); k.lid(P, y + 13.5, "grey")
    for c, e, o, w in F[:2]:
        for f in (-9, 9): k.bar(c + e * f + o * .8, e, 2.4, 2, y - .5, y + 17, "steel")
        for h in np.arange(6, 19, 1.3): k.bar(c + o * 2, e, 7, .15, y + h, y + h + .35, "steel")
        k.sign("center", c + o * 2.3, e, o, y + 4.3, 13); k.sign("c", c + o * 2.4, e, o, y + 13.6, 4, 4)


def flor_do_ype(k, P):
    y0, y = k.base(P); inner = P.buffer(-4.5, join_style="mitre"); k.plain(inner.buffer(-.05), y0 - .6, y + 3.6, "peach", False, True); k.bays(inner, y, y + 3.7, "shopfront", 4.5, 3.7); k.plain(P, y + 3.7, y + 5.0, "blue", "grey"); k.lid(P.buffer(.02), y + 3.68, "white")
    k.plain(inner, y + 5, y + 9.4, "peach", "grey"); F = k.fronts(inner, 7)
    for c, e, o, w in F[:3]:
        for j in range(int(w // 4.4)): q = c + e * ((j + .5) * 4.4 - (w // 4.4) * 2.2); k.bar(q, e, 1.25, .06, y + 6.0, y + 7.9, "white"); k.bar(q, e, 1.13, .09, y + 6.12, y + 7.78, "glass")
    k.plain(inner.buffer(.25, join_style="mitre"), y + 9.4, y + 9.9, "white", "grey")
    for c, e, o, w in k.fronts(P, 8)[:3]: k.sign("ype", c + o * .06, e, o, y + 3.78, min(w * .8, 9.2), 1.15)
    A, D, L, d, n = k.ring(P)
    for a, e, w in zip(A, d, L):
        for j in range(int(w // 6) + 1): q = a + e * (j + .3) * 6; p = shapely.Point(q).buffer(.1); k.bar(q + (np.array([P.centroid.x, P.centroid.y]) - q) * .05, e, .15, .15, y0 - .5, y + 3.7, "stone")
    c, e, o, w = F[0]; v = c + e * w * .45 - o * 1.5; k.bar(v, e, 2.2, 1.6, y + 5, y + 13.2, "dark")


def matriz(k, P):
    y0, y = k.base(P); k.bays(P, y, y + 12, "church", 5.5, 6.0); k.plain(P.buffer(-.06), y0 - .6, y + .1, "grey", False, True); k.plain(P.buffer(.35, join_style="mitre"), y + 12, y + 12.8, "white", "clay")
    front, rear = np.array([-1339.0, -2177.5]), np.array([-1305.5, -2186.5]); e = (rear - front) / np.hypot(*(rear - front)); r = np.array([-e[1], e[0]])
    for s in (1, -1):  # clay roof
        n = np.array([r[0] * s * .5, .86, r[1] * s * .5]); a, b = front + e * 6 + r * s * 8.6, rear + r * s * 8.6; t = np.array([[0, 2.4]]), np.array([[8, 2.4]]), np.array([[8, 0.]]), np.array([[0, 0.]]); f = lambda q, h: np.array([[q[0], h, q[1]]]); k.B.add(("clay", "VIS", 1, 0), f(a, y + 12.6), f(b, y + 12.6), f(rear, y + 16.6), f(front + e * 6, y + 16.6), list(t), n[None])
    for q in (front + e * 6, rear): k.bar(q, r, 5, .3, y + 12.6, y + 14.4, "white")
    box = lambda c, a: shapely.Polygon([c - e * a - r * a, c + e * a - r * a, c + e * a + r * a, c - e * a + r * a]); c = front + e * 3.4
    f = shapely.Polygon([front - e * .5 - r * 9, front + e * .4 - r * 9, front + e * .4 + r * 9, front - e * .5 + r * 9]); k.bays(f, y, y + 14, "church", 4.4, 7, lambda i, j, l, n, c_: "door" if l == 0 and j == c_ // 2 else "church"); k.lid(f, y + 14, "white"); k.bar(front, r, 6, .5, y + 14, y + 16, "lightblue"); k.bar(front, r, 6.3, .7, y + 16, y + 16.6, "white")
    k.bays(box(c, 3.2), y + 12, y + 20, "church", 6.4, 8); k.plain(box(c, 3.6), y + 20, y + 20.7, "white"); k.bays(box(c, 2.6), y + 20.7, y + 26.5, "belfry", 5.2, 5.8); k.plain(box(c, 3), y + 26.5, y + 27.2, "white"); k.tube(c, 2.1, y + 27.2, y + 29, "white"); k.dome(c, 2.2, y + 29, 3.2, "slate"); k.tube(c, .5, y + 32, y + 33.6, "slate"); k.bar(c, r, .07, .07, y + 33.4, y + 36, "dark"); k.bar(c, r, .7, .07, y + 34.9, y + 35.05, "dark")


def mercado(k, P):
    y0, y = k.base(P); k.plain(P.buffer(-.05), y0 - .6, y + .2, "ochre", False, True); k.bays(P, y, y + 6.4, "arch", 5.2, 6.4, lambda i, j, r, n, c: "gate" if j == c // 2 and c > 4 else "arch"); k.plain(P.buffer(.25, join_style="mitre"), y + 6.4, y + 7.1, "ochre", "grey")
    for c, e, o, w in k.fronts(P, 20)[:4]: k.bar(c, e, 3.4, .5, y + 7, y + 8.6, "yellow"); k.sign("mercado", c + o * .55, e, o, y + 7.2, 6.4, 1.1)
    A, *_ = k.ring(P); [k.bar(a, (1, 0), .7, .7, y0, y + 8.4, "ochre") for a in A]; k.plain(P.buffer(-9), y + 7, y + 9.4, "grey", "clay")


def city_hall(k, P):
    y0, y = k.base(P); top = y + 4 + 9 * 3.6; L = k.ring(P)[2]; long = [v > 35 for v in L]; k.plain(P.buffer(-.1), y0 - .6, top, "navy", "grey", True); k.bays(P, y + 4, top, "city_hall", 6, 3.6, edges=long)
    for c, e, o, w in k.fronts(P):
        if w < 35: k.bar(c + e * w * .22 + o * .1, e, w * .26, .25, y, top + 1.5, "orange"); k.bar(c - e * w * .25 + o * .1, e, w * .22, .2, y, top + 1.5, "navy")
        else: k.sign("hall", c + o * .3, e, o, y + 1.5, 13)
    q = P.centroid; k.bar((q.x, q.y), k.ring(P)[3][int(np.argmax(L))], 6, 4, top, top + 4, "navy")


def hospital(k, P):
    y0, y = k.base(P); k.plain(P.buffer(-.05), y0 - .6, y + .2, "grey", False, True); k.bays(P, y, y + 9.6, "ward", 4.5, 3.2); k.plain(P.buffer(.2, join_style="mitre"), y + 9.6, y + 10.6, "white", "grey")
    for c, e, o, w in k.fronts(P, 20)[:2]: k.sign("hosp", c + o * .3, e, o, y + 9.0, 12, 1.5); k.bar(c + o * 3, e, 6, 3, y + 3.2, y + 3.7, "red")


def dimas(k, P):
    y0, y = k.base(P); k.plain(P.buffer(-.05), y0 - .6, y + .2, "stone", False, True); k.bays(P, y, y + 10, "round", 4, 5); k.plain(P.buffer(.2), y + 10, y + 10.6, "stone", "steel"); q = P.centroid; c = np.array([q.x, q.y]); k.tube(c, 11, y + 10.6, y + 13, "steel"); k.dome(c, 11, y + 13, 3.2, "steel"); k.bar(c, (1, 0), .1, .1, y + 16, y + 20, "dark"); k.bar(c, (1, 0), .9, .1, y + 18.3, y + 18.5, "dark")
    m, e, o, w = k.fronts(P, 4)[0]; k.sign("dimas", m + o * .35, e, o, y + 5, min(w, 5)); t = m + e * 14; k.bar(t, e, 1.6, .5, y - 1, y + 24, "steel"); k.bar(t + e * 1.2, e, .6, .8, y - 1, y + 28, "white")


def camara(k, P):
    y0, y = k.base(P); k.plain(P.buffer(-.05), y0 - .6, y + .2, "grey", False, True); k.bays(P, y, y + 11, "office", 5, 3.6); k.plain(P.buffer(.2), y + 11, y + 12, "white", "grey"); c, e, o, w = k.fronts(P, 8)[0]; k.sign("camara", c + o * .3, e, o, y + 8, min(w, 9))


def pavilhao(k, P):  # not visible in any free street photo; brick like the rest of the old weaving mill beside it
    y0, y = k.base(P); k.plain(P, y0 - .6, y + 8, "brick", False, True); k.plain(P.buffer(.3, join_style="mitre"), y + 8, y + 8.8, "white", "clay")
    for c, e, o, w in k.fronts(P, 20)[:4]:
        for j in range(int(w // 5)): k.bar(c + e * ((j + .5) * 5 - (w // 5) * 2.5), e, 1.6, .08, y + 3, y + 6, "glass")
        k.sign("pav", c + o * .1, e, o, y + 6.5, min(16, w * .8), 1.4)


def mario_covas(k, P):
    """Old town hall on Praça Afonso Pena: yellow, one tall storey with paired pilasters, and a clock tower with a dome over the door."""
    y0, y = k.base(P); k.plain(P, y0 - .6, y + 1.0, "ochre", False, True); k.plain(P.buffer(-.08, join_style="mitre"), y + 1.0, y + 7.0, "yellow", False, True); k.plain(P.buffer(.35, join_style="mitre"), y + 7.0, y + 7.45, "cream"); k.plain(P.buffer(.02, join_style="mitre"), y + 7.45, y + 8.6, "yellow", "clay")
    F = k.fronts(P, 7)
    for n_, (c, e, o, w) in enumerate(F[:5]):
        bays = max(1, int(w // 4.4))
        for j in range(bays + 1):
            for f in (-.32, .32): k.bar(c + e * ((j - bays / 2) * w / bays * .96 + f) + o * .12, e, .17, .16, y + 1.0, y + 7.0, "cream")
        for j in range(bays):
            q = c + e * ((j + .5 - bays / 2) * w / bays * .96)
            if n_ == 0 and j == bays // 2: continue
            k.bar(q + o * .02, e, .75, .1, y + 2.2, y + 5.4, "cream"); k.bar(q + o * .06, e, .6, .1, y + 2.35, y + 5.2, "dark" if j % 3 else "ochre")
    c, e, o, w = F[0]; bays = max(1, int(w // 4.4)); c = c + e * ((bays // 2 + .5 - bays / 2) * w / bays * .96); k.bar(c + o * .5, e, 2.9, .7, y0 - .5, y + 9.4, "yellow"); k.bar(c + o * .62, e, 3.2, .75, y + 9.4, y + 9.9, "cream"); k.bar(c + o * 1.22, e, .95, .06, y + .9, y + 4.6, "dark")
    for f in (-2.4, -1.7, 1.7, 2.4): k.bar(c + e * f + o * 1.25, e, .2, .18, y + .9, y + 8.6, "cream")
    for s in range(5): k.bar(c + o * (1.5 + .35 * (4 - s)), e, 2.0, .35, y0 - .5, y + .18 * (s + 1), "grey")
    t = c - o * 1.2; k.bar(t, e, 2.1, 2.1, y + 8.6, y + 14.2, "yellow"); k.bar(t, e, 2.45, 2.45, y + 14.2, y + 14.7, "cream"); k.bar(t + o * 2.12, e, .8, .05, y + 11.2, y + 12.8, "white"); k.bar(t + o * 2.16, e, .06, .05, y + 11.9, y + 12.6, "dark")
    for a in (-1, 1):
        for g in (-1, 1): k.cone(t + e * 2.1 * a + o * 2.1 * g, .28, .03, y + 14.7, y + 16.6, "cream", 8)
    k.tube(t, 1.85, y + 14.7, y + 15.5, "cream"); k.dome(t, 1.95, y + 15.5, 2.3, "ochre"); k.tube(t, .4, y + 17.7, y + 18.8, "cream", sides=8); k.cone(t, .45, .03, y + 18.8, y + 20.6, "ochre", 8)


WHAT = {238085157: mario_covas, 217478039: vale_sul, 217479895: colinas, 338552105: green_tower, 338552107: tulip, 218661752: centervale, 642606579: flor_do_ype, 255230496: matriz, 255230494: mercado, 238081362: city_hall, 217497122: hospital, 487981079: dimas, 217889410: camara, 316616326: pavilhao}


def build(info, G, main_pts, B, m):
    """info: (footprint, ground height, height, id) as buildings.buildings returns it. Returns the texture sheets."""
    items = [(t, b, i, "board") for t, b, i in SIGNS.values()]; img, uv = sign_sheet(items, 2, (768, 96)); k = Kit(B, m, G, cKDTree(main_pts), dict(zip(SIGNS, uv))); done = []
    for P, base, h, number, _ in info:
        if number in WHAT: WHAT[number](k, P); done.append(WHAT[number].__name__)
    B.flush(); print(f"landmarks: {', '.join(done)}; missing: {[f.__name__ for n, f in WHAT.items() if f.__name__ not in done]}")
    return {"marks": sheet(), "mark_signs": img}


if __name__ == "__main__":
    import sys
    sheet().save(sys.argv[1])
