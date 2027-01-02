"""Well-known buildings modelled one by one on their mapped footprints. Shapes and colours judged from street photos; heights mapped or judged from storeys."""
import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

import aranha, detail, grounds, network, parks, places, solids, stations
from scipy.spatial import Delaunay

from buildings import at, cap, from_box, wall
from facades import font, png, sign_sheet, window, worn, write

N, C = 8, 256  # cells per side of the painted sheet, pixels per cell
COLOURS = dict(white=(238, 238, 234), cream=(240, 226, 190), ochre=(228, 178, 98), peach=(222, 176, 140), blue=(24, 112, 200), navy=(34, 60, 92), dark=(48, 48, 50), red=(200, 34, 40), grey=(176, 178, 180), lightblue=(176, 204, 226), slate=(70, 84, 128), yellow=(238, 204, 110),
               orange=(226, 120, 40), green=(34, 92, 66), steel=(200, 204, 208), brick=(150, 84, 62), stone=(206, 190, 160), glass=(40, 58, 74), clay=(178, 92, 60), gold=(250, 206, 40), apricot=(218, 152, 96), paleblue=(186, 210, 232), teal=(70, 160, 158), lime=(178, 196, 66), mint=(176, 208, 156), timber=(126, 92, 54), olive=(172, 158, 92), oxblood=(104, 42, 36), ivory=(232, 226, 204), rose=(168, 134, 126), slab_dark=(92, 92, 96), blue_deep=(36, 66, 138), moss=(112, 126, 108), moss_dark=(30, 58, 56), leaf=(106, 154, 76))
CELLS = {k: i for i, k in enumerate(("tower_stripe", "tower_glass", "deck", "arch", "gate", "church", "door", "city_hall", "hotel", "bands", "mall_glass", "round", "office", "shopfront", "belfry", "ward", "mural", "facets", "coronel_sign", "coronel_wall", "coronel_door", "coronel_hatch", "coronel_canopy", "prices", "green_glass"))}
ORDER = list(COLOURS)
assert len(CELLS) + len(ORDER) <= N * N, "the painted sheet is full"  # cells fill it from the first corner, colours from the last


def sheet():
    img = Image.new("RGB", (N * C, N * C), (200, 200, 200)); d = ImageDraw.Draw(img); rng = np.random.default_rng(3)
    for name, k in CELLS.items():
        x, y = k % N * C, k // N * C; R = lambda a, b, c, e, f: d.rectangle((x + a, y + b, x + c - 1, y + e - 1), fill=f); K = COLOURS; W = lambda a, b, w, h, **o: window(d, x + a, y + b, w, h, rng, **o)
        arch = lambda a, b, c, e, f: (d.pieslice((x + a, y + b, x + c, y + b + (c - a)), 180, 360, fill=f), R(a, b + (c - a) // 2, c, e, f))
        if name.startswith("coronel"): places.coronel_cells(img, d, x, y, name, C)
        elif name == "prices": stations.prices(d, x, y, C)
        elif name == "green_glass": R(0, 0, C, C, (30, 62, 60)); R(26, 0, 136, C, (112, 158, 160)); R(78, 0, 84, C, (52, 84, 82)); R(168, 0, 222, C, (92, 92, 82)); R(0, 0, C, 14, (30, 62, 60)); R(26, 14, 136, 60, (84, 124, 130))
        elif name == "tower_stripe": R(0, 0, C, C, (44, 62, 80)); [R(i, 0, i + 2, C, (66, 84, 100)) for i in range(0, C, 32)]; R(0, 140, C, C, (232, 234, 234))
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
        elif name == "mural":  # graffiti: coloured triangles with black outlines, full of white eyes, and a column of windows
            u = 4; big = Image.new("RGB", (C * u, C * u)); g = ImageDraw.Draw(big); pal = [(186, 84, 124), (84, 164, 150), (212, 180, 92), (122, 92, 146), (206, 118, 92), (92, 128, 168), (206, 150, 172), (112, 164, 108)]
            q = rng.uniform(0, C * u, (75, 2)); q = np.vstack([q + (a * C * u, b * C * u) for a in (-1, 0, 1) for b in (-1, 0, 1)])  # repeats without a seam
            for s in Delaunay(q).simplices:
                r = np.round(q[s] % (C * u)).astype(int); g.polygon([tuple(v) for v in q[s]], fill=pal[int(r.sum()) % 8], outline=(24, 22, 30), width=9)
            for a, b, r in zip(*rng.uniform(0, C * u, (2, 110)), rng.uniform(20, 46, 110)):
                for da in (-C * u, 0, C * u):
                    for db in (-C * u, 0, C * u): g.ellipse((a + da - r, b + db - r, a + da + r, b + db + r), fill=(240, 240, 236), outline=(24, 22, 30), width=7); g.ellipse((a + da - 5, b + db - 5, a + da + 6, b + db + 6), fill=(24, 22, 30))
            for b in (.12, .62):
                x0, y0 = int(.56 * C * u), int(b * C * u); w, h = int(.22 * C * u), int(.23 * C * u); g.rectangle((x0, y0, x0 + w, y0 + h), fill=(232, 230, 222))
                for a in range(3):
                    for c in range(2): g.rectangle((x0 + 12 + a * w // 3, y0 + 12 + c * h // 2, x0 + (a + 1) * w // 3 - 4, y0 + (c + 1) * h // 2 - 4), fill=(62, 78, 92))
            img.paste(big.resize((C, C), Image.LANCZOS), (x, y))
        elif name == "facets":  # orange and yellow triangles
            for i in range(4):
                for j in range(4):
                    a, b = i * 64, j * 64; up = (i + j) % 2; tone = lambda: tuple(int(v) for v in np.array([(240, 170, 60), (232, 140, 50), (246, 200, 96), (226, 118, 48), (250, 214, 130)][int(rng.integers(5))])); T = ([(a, b), (a + 64, b), (a, b + 64)], [(a + 64, b), (a + 64, b + 64), (a, b + 64)]) if up else ([(a, b), (a + 64, b), (a + 64, b + 64)], [(a, b), (a + 64, b + 64), (a, b + 64)])
                    for t in T: d.polygon([(x + p, y + q) for p, q in t], fill=tone(), outline=(206, 130, 60))
    img = worn(img, 5, .5, False)
    img = img if isinstance(img, Image.Image) else Image.fromarray(np.asarray(img).astype("u1")); d = ImageDraw.Draw(img)
    for i, k in enumerate(ORDER): x, y = (N - 1 - i % N) * C, (N - 1 - i // N) * C; d.rectangle((x, y, x + C - 1, y + C - 1), fill=COLOURS[k])
    return img


SIGNS = {"ues": ("UNIDADE DE ESPECIALIDADES DE SAÚDE", (240, 170, 60), (255, 250, 235)), "terminal": ("TERMINAL CENTRAL", (30, 104, 78), (236, 240, 236)), "library": ("BIBLIOTECA PÚBLICA CASSIANO RICARDO", (240, 226, 190), (90, 60, 30)), "crista": ("IGREJA CRISTÃ EVANGÉLICA", (150, 84, 62), (250, 246, 240)), "carol": ("ÓTICAS CAROL", (39, 64, 143), (255, 255, 255)), "vale": ("VALE SUL SHOPPING", (238, 238, 234), (200, 34, 40)), "renner": ("RENNER", (200, 34, 40), (255, 255, 255)), "rchlo": ("RCHLO", (40, 40, 42), (255, 255, 255)), "cinema": ("CINÉPOLIS", (30, 60, 140), (255, 255, 255)), "colinas": ("COLINAS SHOPPING", (238, 238, 234), (60, 66, 70)), "green": ("GREEN TOWER", (40, 58, 74), (240, 240, 240)),
         "tulip": ("GOLDEN TULIP", (40, 48, 90), (250, 220, 120)), "center": ("CENTERVALE SHOPPING", (190, 194, 198), (60, 60, 64)), "ype": ("PADARIA FLOR DO YPÊ", (24, 112, 200), (255, 255, 255)), "posto": ("AUTO POSTO FLOR DE YPÊ", (24, 84, 170), (250, 206, 40)), "mercado": ("MERCADO MUNICIPAL", (218, 152, 96), (80, 44, 20)), "hosp": ("HOSPITAL MUNICIPAL", (236, 234, 226), (30, 90, 120)),
         "hall": ("PREFEITURA MUNICIPAL", (240, 236, 224), (40, 60, 90)), "camara": ("CÂMARA MUNICIPAL", (220, 218, 210), (40, 50, 60)), "dimas": ("CATEDRAL SÃO DIMAS", (232, 214, 172), (90, 70, 40)), "pav": ("PAVILHÃO DE EXPOSIÇÕES", (150, 84, 62), (245, 240, 230)), "objetivo": ("OBJETIVO", (238, 238, 234), (40, 76, 170)), "c": ("C", (190, 194, 198), (200, 34, 40))}

SIGNS.update(stations.SIGNS)


class Kit:
    """Boxes, painted walls and lettering on one shared sheet, so all landmarks together cost two materials."""

    def __init__(self, B, m, G, reach, uv):
        self.B, self.m, self.G, self.reach, self.sign_uv = B, m, G, reach, uv

    def ring(self, P):
        r = shapely.get_coordinates(shapely.geometry.polygon.orient(P, 1).exterior); A, D = r[:-1], r[1:]; L = np.hypot(*(D - A).T); ok = L > .2; A, D, L = A[ok], D[ok], L[ok]; d = (D - A) / L[:, None]
        return A, D, L, d, np.c_[d[:, 1], np.zeros(len(d)), -d[:, 0]]

    def base(self, P):
        r = shapely.get_coordinates(P.exterior); y = self.G(*r.T); return float(self.G(*shapely.get_coordinates(shapely.segmentize(P.exterior, 3)).T).min()) - .4, float(y[np.argmin(self.reach.query(r)[0])])

    def colour(self, k):
        i = ORDER.index(k); return (N - 1 - i % N + .5) / N, (N - 1 - i // N + .5) / N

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
        """Box centred on c: a half long along d, b half wide. At least .11 each, or ring() drops its sides."""
        c, d = np.asarray(c, float), np.asarray(d, float); r = np.array([-d[1], d[0]]); self.plain(shapely.Polygon([c - d * a - r * b, c + d * a - r * b, c + d * a + r * b, c - d * a + r * b]), y0, y1, colour)

    def gable(self, P, y, rise, colour, over=.5):
        """Clay roof with two slopes along the longer side of the footprint, and gable ends in the wall colour."""
        c = shapely.get_coordinates(P.minimum_rotated_rectangle.exterior)[:4]; c = np.roll(c, -1, 0) if np.hypot(*(c[1] - c[0])) < np.hypot(*(c[2] - c[1])) else c; L, W = np.hypot(*(c[1] - c[0])), np.hypot(*(c[2] - c[1])); d, r = (c[1] - c[0]) / L, (c[2] - c[1]) / W; m = c.mean(0); a, b = L / 2 + over, W / 2 + over; f = lambda i, j, h: np.array([[*(m + d * i + r * j)[:1], h, (m + d * i + r * j)[1]]])
        for s in (1, -1):
            n = np.array([[r[0] * s * rise, b, r[1] * s * rise]]) / np.hypot(b, rise); w = np.hypot(b, rise) / 4; e, g = (-a, a) if s > 0 else (a, -a); self.B.add(("clay", "VIS", 1, 0), f(g, b * s, y), f(e, b * s, y), f(e, 0, y + rise), f(g, 0, y + rise), [np.array([v]) for v in ((0, w), (L / 4, w), (L / 4, 0), (0, 0))], n)
            u = np.array([self.colour(colour)]); t = (a - over) * s; self.B.add(("marks", "VIS", 1, 0), f(t, -b * s, y), f(t, b * s, y), f(t, 0, y + rise - .15), f(t, 0, y + rise - .15), [u] * 4, np.array([[d[0] * s, 0, d[1] * s]])); self.B.add(("marks", "VIS", 1, 0), f(t, b * s, y), f(t, -b * s, y), f(t, 0, y + rise - .15), f(t, 0, y + rise - .15), [u] * 4, np.array([[-d[0] * s, 0, -d[1] * s]]))
        return m, d, r, L, W

    def place(self, script, c, e, o, y, lod=0):
        """Put a Sculta part on the map: its x runs to the right along the wall for someone facing it, y into the building, z up. Materials are colour names."""
        x = -np.asarray(e)
        for name, (v, n, t) in solids.solid(script).items():
            w = lambda q: np.c_[q[:, 0] * x[0] - q[:, 1] * o[0], q[:, 2], q[:, 0] * x[1] - q[:, 1] * o[1]]
            self.m.add(("marks", "VIS", 1, lod), w(v) + [c[0], y, c[1]], w(n), np.tile(self.colour(name), (len(v), 1)), t)

    def outline(self, P, c, e, o, grow=0.0):
        """Footprint in the coordinates of place(), as text for a script."""
        q = shapely.get_coordinates(shapely.geometry.polygon.orient(P.buffer(grow, join_style="mitre"), 1).exterior)[:-1] - c; q = np.c_[q @ -np.asarray(e), q @ -np.asarray(o)]; a = np.roll(q, -1, 0); q = q if (q[:, 0] * a[:, 1] - a[:, 0] * q[:, 1]).sum() > 0 else q[::-1]; return "[" + ",".join(f"({i:.3f},{j:.3f})" for i, j in q) + "]"

    def walls(self, P, c, e, o, least=5):
        """Walls in the coordinates of place(): a function per wall that writes a box a wide, b deep, h high, at u metres along the wall from its middle, dep inside it and up high; and the wall's length."""
        A, D, L, d, n = self.ring(P); out = []
        for a, b, l, q in zip(A, D, L, d):
            if l < least: continue
            v = (a + b) / 2 - c; m = np.array([v @ -e, v @ -o]); g = np.array([-q @ -e, -q @ -o]); inn = np.array([-g[1], g[0]]); turn = np.degrees(np.arctan2(g[1], g[0]))
            def spot(u, dep, m=m, g=g, inn=inn): return m + g * u + inn * dep
            def box_(w, b_, h, u, dep, up, turn=turn, spot=spot): x, z = spot(u, dep); return f"box({w:.3f},{b_:.3f},{h:.3f},rot=(0,0,{turn:.2f}),at=({x:.3f},{z:.3f},{up:.3f}))"
            def arch(w, b_, h, u, dep, low, turn=turn, spot=spot): x, z = spot(u, dep); return f"(box({w:.3f},{b_:.3f},{h:.3f},at=(0,0,{h / 2:.3f})) | add(cyl({w / 2:.3f},{b_:.3f},segs=20,axis=y),at=(0,0,{h:.3f})) | rot(0,0,{turn:.2f}) | move({x:.3f},{z:.3f},{low:.3f}))"
            out.append((box_, arch, l, spot))
        return out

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
    """Igreja Matriz: pale blue with white trim. The front looks east, under a square bell tower with an eight-sided clock storey and a blue dome."""
    P = shapely.Polygon([(-1336.69, -2168.54), (-1297.34, -2180.39), (-1302.36, -2198.22), (-1341.33, -2186.44)])  # nave and front block, which are mapped apart
    y0, y = k.base(P); c, o = np.array([-1298.96, -2188.16]), np.array([.964, -.265]); e = np.array([.265, .964]); line = lambda g=0.0: k.outline(P, c, e, o, g); cut, glass, white = [], [], []
    for box_, arch, l, spot in k.walls(P, c, e, o, 12):
        n = max(3, int(l // 4.6)); st = l / n
        for i in range(n):
            u = (i + .5 - n / 2) * st
            for low, h in ((2.6, 1.7), (7.4, 1.7)):
                if low < 3 and i % 2: x, z = spot(u, 0); cut.append(box_(.95, .9, .95, u, 0, 4.0)); glass.append(box_(1.1, .06, 1.1, u, .3, 4.0)); white.append(box_(1.35, .2, .16, u, 0, 4.62)); white.append(box_(1.35, .2, .16, u, 0, 3.38)); white += [box_(.16, .2, 1.35, u + f, 0, 4.0) for f in (-.6, .6)]; continue
                cut.append(arch(1.15, .9, h, u, 0, low)); glass.append(box_(1.3, .06, h + .8, u, .3, low + h / 2 + .3)); white += [box_(1.7, .3, .18, u, 0, low - .1), box_(1.75, .34, .2, u, 0, low + h + .85)] + [box_(.2, .22, h + .7, u + f, 0, low + h / 2 + .35) for f in (-.72, .72)] + [box_(.06, .08, h + .5, u, .26, low + h / 2 + .25)]
        white += [box_(.7, .3, 12, np.clip(f * l / 2, -l / 2 + .35, l / 2 - .35), 0, 6) for f in (-1, 1)] + [box_(.45, .2, 11.4, (i - n / 2) * st, 0, 5.9) for i in range(2, n, 2)]
    for x in (-6.2, 6.2):  # the front is mapped in short pieces, so its windows are set by hand
        for low in (2.6, 7.4): cut.append(f"(box(1.15,1.4,1.7,at=(0,0,.85)) | add(cyl(.575,1.4,segs=20,axis=y),at=(0,0,1.7)) | move({x},.2,{low}))"); glass.append(f"box(1.3,.06,2.5,at=({x},.62,{low + 1.15}))"); white += [f"box(1.7,.7,.18,at=({x},.1,{low - .1}))", f"box(1.75,.7,.2,at=({x},.1,{low + 2.55}))"] + [f"box(.2,.6,2.4,at=({x + g},.1,{low + 1.2}))" for g in (-.72, .72)]
    script = f"""
body = extrude2d({line()}, {y0 - y - .6:.2f}, 12) | cut([{",".join(cut)}]) | mat("paleblue")
foot = extrude2d({line(.12)}, {y0 - y - .6:.2f}, 1.5) | mat("grey")
glass = union([{",".join(glass)}]) | mat("glass")
trim = union([{",".join(white)}]) | mat("white")
band = extrude2d({line(.14)}, 6.2, 6.5) | mat("white")
c1 = extrude2d({line(.25)}, 11.3, 11.7) | mat("white")
c2 = extrude2d({line(.5)}, 11.7, 12.2) | mat("white")
gable = extrude2d([(-9.2, 0), (9.2, 0), (9.0, .9), (7.4, 1.2), (6.0, 2.2), (4.8, 3.8), (3.2, 4.6), (-3.2, 4.6), (-4.8, 3.8), (-6.0, 2.2), (-7.4, 1.2), (-9.0, .9)], -.35, .35) | rot(90, 0, 0) | move(0, .35, 12.2) | mat("paleblue")
curl = tube([(-9.2, .3, 13.1), (-7.4, .3, 13.45), (-6.0, .3, 14.45), (-4.8, .3, 16.05), (-3.2, .3, 16.85)], r=.2) | add(tube([(9.2, .3, 13.1), (7.4, .3, 13.45), (6.0, .3, 14.45), (4.8, .3, 16.05), (3.2, .3, 16.85)], r=.2)) | mat("white")
porch = box(6.6, 1.0, 12, at=(0, 0, 6)) | cut(box(2.2, 1.2, 3.6, at=(0, -.3, 1.7))) | cut(cyl(1.1, 1.2, segs=24, axis=y), at=(0, -.3, 3.5)) | cut(box(1.5, 1.2, 2.2, at=(0, -.3, 8.2))) | cut(cyl(.75, 1.2, segs=20, axis=y), at=(0, -.3, 9.3)) | mat("paleblue")
door = box(2.4, .1, 4.8, at=(0, .1, 2.3)) | add(box(1.7, .1, 3.2, at=(0, .1, 8.6))) | mat("dark")
balcony = box(3.0, 1.0, .2, at=(0, -.9, 7.0)) | add([box(.09, .09, .85, at=(-1.35 + .27 * i, -1.33, 7.5)) for i in range(11)]) | add(box(3.0, .14, .12, at=(0, -1.33, 7.98))) | mat("white")
ribs = [box(.6, .3, 12, at=(x, -.55, 6)) for x in [-3.1, 3.1]] | add([box(.6, .3, 4.6, at=(x, -.35, 14.5)) for x in [-3.0, 3.0]]) | mat("white")
tower = box(6.0, 5.6, 6.0, at=(0, 2.6, 15.2)) | cut(cyl(.6, 1, segs=4, axis=y), at=(0, -.1, 15.4)) | mat("paleblue")
eye = box(1.2, .06, 1.2, at=(0, .1, 15.4)) | mat("glass")
t1 = box(6.6, 6.2, .35, at=(0, 2.6, 18.35)) | add(box(7.0, 6.6, .3, at=(0, 2.6, 18.65))) | add(box(5.9, 5.5, .3, at=(0, 2.6, 23.9))) | add(box(6.3, 5.9, .3, at=(0, 2.6, 24.2))) | mat("white")
belfry = box(5.0, 4.8, 5.0, at=(0, 2.6, 21.3)) | cut(box(1.5, 9, 2.3, at=(0, 2.6, 21.0))) | cut(cyl(.75, 9, segs=20, axis=y), at=(0, 2.6, 22.15)) | cut(box(9, 1.5, 2.3, at=(0, 2.6, 21.0))) | cut(cyl(.75, 9, segs=20, axis=x), at=(0, 2.6, 22.15)) | mat("paleblue")
posts = [box(.5, .5, 5.0, at=(x, z, 21.3)) for (x, z) in [(-2.35, .3), (2.35, .3), (-2.35, 4.9), (2.35, 4.9)]] | mat("white")
bell = revolve([(0, 0), (.62, 0), (.5, .3), (.36, .8), (.12, 1.05), (0, 1.05)], segs=16) | move(0, 2.6, 21.2) | mat("dark")
drum = cyl(2.55, 3.0, segs=8) | rot(0, 0, 22.5) | move(0, 2.6, 25.8) | mat("paleblue")
ring = cyl(2.8, .3, segs=8) | rot(0, 0, 22.5) | move(0, 2.6, 27.4) | add(cyl(2.7, .25, segs=8) | rot(0, 0, 22.5) | move(0, 2.6, 24.5)) | mat("white")
dial = cyl(.85, .14, segs=28, axis=y) | move(0, .2, 26.0) | mat("white")
hand = box(.07, .2, .6, at=(0, .18, 26.25)) | add(box(.4, .2, .07, at=(.18, .18, 26.0))) | mat("dark")
dome = revolve([(0, 0), (2.7, 0), (2.62, .7), (2.25, 1.6), (1.6, 2.4), (.8, 2.95), (0, 3.05)], segs=16) | move(0, 2.6, 27.55) | mat("slate")
top = cyl(.5, 1.0, segs=10) | move(0, 2.6, 30.9) | mat("white")
cap = revolve([(0, 0), (.65, 0), (.4, .5), (.08, 1.0), (0, 1.0)], segs=12) | move(0, 2.6, 31.4) | add(box(.09, .09, 1.9, at=(0, 2.6, 33.2))) | add(box(.8, .09, .09, at=(0, 2.6, 33.5))) | mat("slate")
"""
    k.place(script, c, e, o, y); k.gable(P.buffer(-.2), y + 12.2, 4.2, "paleblue", .7)


def mercado(k, P):
    """Mercado Municipal: one tall storey of cream walls with blind arches between apricot pilasters, wide arched gates, and raised corners."""
    y0, y = k.base(P); c, e, o, w = max(k.fronts(P, 20), key=lambda f: f[3]); line = lambda g=0.0: k.outline(P, c, e, o, g); cut, dark, trim = [], [], []
    for box_, arch, l, spot in k.walls(P, c, e, o, 20):
        n = int(l // 4.4) // 2 * 2 + 1; st = (l - 1.6) / n; gates = {n // 2} | ({n // 5, n - 1 - n // 5} if n > 12 else set())
        for i in range(n):
            u = (i + .5 - n / 2) * st
            if i in gates: cut.append(arch(2.7, 1.4, 3.3, u, 0, -.05)); dark.append(box_(2.9, .06, 5.0, u, .6, 2.4)); trim += [box_(.3, .3, 3.4, u + f, -.02, 1.7) for f in (-1.5, 1.5)] + [box_(.07, .07, 4.6, u + f, .5, 2.3) for f in np.arange(-1.2, 1.3, .3)] + [box_(3.4, .5, .3, u, 0, 5.05)]
            else: cut.append(arch(2.5, .34, 2.3, u, 0, 2.0)); trim += [box_(2.7, .26, .16, u, -.02, 1.95), box_(.3, .3, .5, u, -.02, 5.6)]
        for i in range(n + 1): u = np.clip((i - n / 2) * st, -l / 2 + .4, l / 2 - .4); trim += [box_(.75, .36, 5.0, u, -.03, 3.6), box_(1.0, .56, .3, u, -.03, 4.4), box_(.95, .5, .26, u, -.03, 6.1)]
        trim += [box_(1.5, 1.5, 8.6, f * (l / 2 - .7), .7, 4.2) for f in (-1,)]
        trim += [box_(st * 1.15, .5, .9, 0, .1, 7.9), box_(st * .7, .45, .7, 0, .1, 8.6)]
    script = f"""
body = extrude2d({line()}, {y0 - y - .6:.2f}, 7.3) | cut([{",".join(cut)}]) | mat("cream")
foot = extrude2d({line(.1)}, {y0 - y - .6:.2f}, 1.3) | cut([{",".join(v for v in cut if v.startswith("(box(2.700"))}]) | mat("apricot")
dark = union([{",".join(dark)}]) | mat("dark")
trim = union([{",".join(trim)}]) | mat("apricot")
c1 = extrude2d({line(.28)}, 6.5, 6.75) | mat("apricot")
c2 = extrude2d({line(.45)}, 6.75, 7.0) | mat("apricot")
c3 = extrude2d({line(.16)}, 7.3, 7.5) | mat("apricot")
"""
    k.place(script, c, e, o, y); k.gable(P.buffer(-2.5), y + 7.0, 4.0, "grey", 0)
    for c, e, o, w in k.fronts(P, 20)[:4]: k.sign("mercado", c + o * .2, e, o, y + 7.55, 4.4, .75)


def biblioteca(k, P):
    """Biblioteca Cassiano Ricardo: two cream storeys on the corner, tall shutters, a long stone balcony and a parapet with a round pediment and finials."""
    y0, y = k.base(P); c, e, o, w = k.fronts(P, 6)[0]; line = lambda g=0.0: k.outline(P, c, e, o, g); cut, glass, trim = [], [], []; streets = [f for f in k.fronts(P, 6)[:2]]
    for box_, arch, l, spot in k.walls(P, c, e, o, 5):
        n = max(2, int(round(l / 2.6))); st = (l - .8) / n
        for i in range(n):
            u = (i + .5 - n / 2) * st
            for low, h in ((.5, 3.0), (5.0, 2.7)): cut.append(box_(1.15, .8, h, u, 0, low + h / 2)); glass.append(box_(1.2, .06, h, u, .22, low + h / 2)); trim += [box_(1.6, .3, .2, u, -.02, low + h + .2), box_(1.75, .42, .14, u, -.02, low + h + .37), box_(.16, .2, h + .2, u - .68, 0, low + h / 2), box_(.16, .2, h + .2, u + .68, 0, low + h / 2), box_(.06, .08, h, u, .18, low + h / 2)]
        trim += [box_(.6, .28, 8.4, f * (l / 2 - .3), 0, 4.4) for f in (-1, 1)] + [box_(l * .62, .9, .2, 0, -.4, 4.55), box_(l * .62, .14, .12, 0, -.78, 5.45)] + [box_(.13, .13, .8, u, -.78, 5.0) for u in np.arange(-l * .3, l * .3, .34)] + [box_(l * .3, .3, .7, 0, .05, 10.0)]
    pins = ",".join(f"({x:.2f},{z:.2f})" for *_, l, spot in k.walls(P, c, e, o, 5) for x, z in (spot(-l / 2 + .4, .3), spot(-l * .16, .3), spot(l * .16, .3)))
    script = f"""
body = extrude2d({line()}, {y0 - y - .6:.2f}, 9.6) | cut([{",".join(cut)}]) | mat("cream")
foot = extrude2d({line(.08)}, {y0 - y - .6:.2f}, .45) | mat("grey")
glass = union([{",".join(glass)}]) | mat("steel")
trim = union([{",".join(trim)}]) | mat("ochre")
c1 = extrude2d({line(.2)}, 4.2, 4.4) | mat("ochre")
c2 = extrude2d({line(.35)}, 8.5, 8.8) | mat("ochre")
c3 = extrude2d({line(.55)}, 8.8, 9.05) | mat("ochre")
c4 = extrude2d({line(.12)}, 9.6, 9.8) | mat("ochre")
crown = cyl(1.5, .35, segs=28, axis=y) | move(0, .1, 10.2) | mat("ochre")
pins = [revolve([(0, 0), (.24, 0), (.16, .3), (.24, .55), (.1, .9), (.03, 1.5), (0, 1.5)], segs=8) | move(x, z, 9.8) for (x, z) in [{pins}]] | mat("ochre")
"""
    k.place(script, c, e, o, y); k.sign("library", c + o * .25, e, o, y + 3.95, min(w * .5, 5), .35)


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
    """Catedral de São Dimas: a ring of cream lobes of unequal height under a broad steel crown, tall slit windows between them, a low glass dome with a cross, and apart from it a bell tower of two white shafts."""
    y0, y = k.base(P); q = P.centroid; c = np.array([q.x, q.y]); k.plain(P.buffer(-.05), y0 - .6, y + 9.4, "cream"); k.plain(P.buffer(.12), y0 - .6, y + .9, "stone"); k.plain(P.buffer(.18), y + 9.4, y + 11, "steel", "steel", True)
    A, D, L, d, n = k.ring(P)
    for a, b, l, t, m in zip(A, D, L, d, n[:, [0, 2]]):
        if l > 3.2: k.bar((a + b) / 2 + m * .03, t, .55, .05, y + 2.2, y + 8.2, "slate"); k.bar((a + b) / 2 + m * .1, t, .75, .12, y + 8.2, y + 8.45, "stone")
    core = P.buffer(-7)
    if core.geom_type == "Polygon" and not core.is_empty: k.plain(core, y + 9.4, y + 12.2, "cream", "steel")
    k.dome(c, 6.5, y + 12.2, 3.4, "steel"); k.bar(c, (1, 0), .11, .11, y + 15.4, y + 18, "white"); k.bar(c, (1, 0), .8, .11, y + 17, y + 17.15, "white")
    m, e, o, w = k.fronts(P, 4)[0]; k.sign("dimas", m + o * .35, e, o, y + 5, min(w, 5))
    t = np.array([-1321.0, -186.0]); g = k.base(shapely.Point(t).buffer(2))[1]; k.tube(t, 1.5, g - .5, g + 24, "white"); k.tube(t + np.array([1.9, .9]), 1.3, g - .5, g + 20.5, "white"); k.bar(t, (1, 0), .12, .12, g + 24, g + 27.2, "dark"); k.bar(t, (1, 0), .9, .12, g + 26, g + 26.16, "dark")


def camara(k, P):
    y0, y = k.base(P); k.plain(P.buffer(-.05), y0 - .6, y + .2, "grey", False, True); k.bays(P, y, y + 11, "office", 5, 3.6); k.plain(P.buffer(.2), y + 11, y + 12, "white", "grey"); c, e, o, w = k.fronts(P, 8)[0]; k.sign("camara", c + o * .3, e, o, y + 8, min(w, 9))


def pavilhao(k, P):  # not visible in any free street photo; brick like the rest of the old weaving mill beside it
    y0, y = k.base(P); k.plain(P, y0 - .6, y + 8, "brick", False, True); k.plain(P.buffer(.3, join_style="mitre"), y + 8, y + 8.8, "white", "clay")
    for c, e, o, w in k.fronts(P, 20)[:4]:
        for j in range(int(w // 5)): k.bar(c + e * ((j + .5) * 5 - (w // 5) * 2.5), e, 1.6, .08, y + 3, y + 6, "glass")
        k.sign("pav", c + o * .1, e, o, y + 6.5, min(16, w * .8), 1.4)


def mario_covas(k, P):
    """Old town hall on Praça Afonso Pena: yellow, one tall storey with tall windows between paired pilasters, and a clock tower with a dome over the door."""
    y0, y = k.base(P); k.plain(P.buffer(-1.2), y0 - .6, y + .1, "ochre", False, True); c, e, o, w = max(k.fronts(P, 20), key=lambda f: f[3]); line = lambda g=0.0: k.outline(P, c, e, o, g); n = 7; step = (w - 1.2) / n
    walls = []  # every wall long enough for windows: middle, turn and number of bays, in the coordinates of the main front
    A, D, L, d, nn = k.ring(P)
    for a, b, l, q, m in zip(A, D, L, d, nn[:, [0, 2]]):
        if l > 5: v = (a + b) / 2 - c; walls.append((v @ -e, v @ -o, np.degrees(np.arctan2(-q @ -o, -q @ -e)), l, m @ o > .99))
    cut, glass, trim = [], [], []
    for x, z, turn, l, main in walls:
        t = np.radians(turn); u, inn = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)]); bays = n if main else max(1, int((l - 1) // 4.4)); s = (l - 1.2) / bays
        for j in range(bays):
            if main and j == n // 2: continue
            q = np.array([x, z]) + u * (j + .5 - bays / 2) * s; g = lambda a, b, h, dep, up: f"box({a},{b},{h},rot=(0,0,{turn:.2f}),at=({(q + inn * dep)[0]:.3f},{(q + inn * dep)[1]:.3f},{up}))"
            cut.append(g(1.3, .9, 3.2, 0, 3.75)); glass.append(g(1.4, .06, 3.3, .32, 3.75)); trim += [g(1.75, .34, .22, .02, 5.5), g(1.7, .4, .16, .02, 2.05), g(.07, .1, 3.2, .27, 3.75), g(1.3, .1, .07, .27, 4.5)]
        for j in range(bays + 1):
            for f in (-.36, .36):
                q = np.array([x, z]) + u * np.clip((j - bays / 2) * s + f, -l / 2 + .25, l / 2 - .25); trim += [g(.36, .36, 5.3, -.02, 3.95), g(.5, .5, .3, -.02, 1.35), g(.52, .5, .28, -.02, 6.7)]
    script = f"""
body = extrude2d({line()}, {y0 - y - .6:.2f}, 8.7) | cut([{",".join(cut)}]) | mat("yellow")
foot = extrude2d({line(.14)}, {y0 - y - .6:.2f}, 1.1) | mat("ochre")
glass = union([{",".join(glass)}]) | mat("glass")
trim = union([{",".join(trim)}]) | mat("cream")
c1 = extrude2d({line(.3)}, 6.9, 7.15) | mat("cream")
c2 = extrude2d({line(.55)}, 7.15, 7.45) | mat("cream")
c3 = extrude2d({line(.18)}, 8.6, 8.85) | mat("cream")
porch = box(6.4, 1.6, 9.2, at=(0, -0.2, 4.0)) | cut(box(1.9, 1.4, 3.7, at=(0, -0.7, 2.75))) | cut(cyl(0.95, 1.4, segs=24, axis=y), at=(0, -0.7, 4.6)) | mat("yellow")
door = box(2, .1, 4.7, at=(0, -.25, 3.2)) | mat("dark")
cols = [cyl(0.24, 5.6, segs=16) | move(x, -1.25, 3.9) for x in [-2.7, -1.75, 1.75, 2.7]] | add([box(.68, .68, .35, at=(x, -1.25, 1.1)) for x in [-2.7, -1.75, 1.75, 2.7]]) | add([box(.66, .66, .3, at=(x, -1.25, 6.8)) for x in [-2.7, -1.75, 1.75, 2.7]]) | mat("cream")
beam = box(6.9, 1.9, .55, at=(0, -.55, 7.2)) | mat("cream")
pediment = extrude2d([(-3.6, 0), (3.6, 0), (0, 1.75)], -0.9, 0.9) | rot(90, 0, 0) | move(0, -.6, 7.45) | mat("cream")
steps = [box(4.6 - .1 * i, .4 * (5 - i), .19, at=(0, -1 - .2 * (5 - i), .1 + .19 * i)) for i in range(5)] | mat("grey")
tower = box(4.4, 4.4, 6.6, at=(0, 2.0, 11.4)) | cut(box(1.1, .6, 1.9, at=(-1.05, -.2, 9.9))) | cut(box(1.1, .6, 1.9, at=(1.05, -.2, 9.9))) | bevel(vertical, .18) | mat("yellow")
slits = box(3.4, .06, 2.0, at=(0, .02, 9.9)) | mat("glass")
belt = box(4.9, 4.9, .3, at=(0, 2, 11.3)) | add(box(5.2, 5.2, .35, at=(0, 2, 14.75))) | add(box(4.8, 4.8, .2, at=(0, 2, 15.0))) | mat("cream")
dial = cyl(.92, .16, segs=32, axis=y) | move(0, -.24, 13.0) | mat("cream")
face = cyl(.78, .2, segs=32, axis=y) | move(0, -.25, 13.0) | mat("white")
hands = box(.07, .24, .62, at=(0, -.26, 13.28)) | add(box(.45, .24, .07, at=(.2, -.26, 13.0))) | mat("dark")
drum = cyl(1.85, 1.1, segs=16) | move(0, 2, 15.6) | mat("yellow")
dome = revolve([(0, 0), (2.05, 0), (2.0, .55), (1.72, 1.25), (1.2, 1.85), (.5, 2.2), (0, 2.25)], segs=24) | move(0, 2, 16.15) | mat("ochre")
top = cyl(.45, 1.0, segs=12) | move(0, 2, 18.8) | add(revolve([(0, 0), (.55, 0), (.3, .45), (.08, .8), (.05, 1.9), (0, 1.95)], segs=12) | move(0, 2, 19.3)) | mat("cream")
pins = [revolve([(0, 0), (.3, 0), (.2, .35), (.28, .6), (.1, 1.0), (.04, 1.7), (0, 1.75)], segs=10) | move(x, z, 15.1) for (x, z) in [(-2.05, -.05), (2.05, -.05), (-2.05, 4.05), (2.05, 4.05)]] | mat("cream")
"""
    k.place(script, c, e, o, y)


def igreja_crista(k, P):
    """Igreja Cristã Evangélica: red walls with white-framed pointed windows, a gable to the street and a small spire."""
    y0, y = k.base(P); k.plain(P, y0 - .6, y + 1.1, "grey", False, True); k.plain(P.buffer(-.04, join_style="mitre"), y + 1.1, y + 7.2, "brick", False); m, d, r, L, W = k.gable(P, y + 7.2, 3.6, "brick")
    for c, e, o, w in k.fronts(P, 6)[:3]:
        n = max(2, int(w // 2.6))
        for j in range(n):
            q = c + e * ((j + .5 - n / 2) * w / n); k.bar(q + o * .02, e, .55, .1, y + 1.8, y + 4.6, "white"); k.bar(q + o * .05, e, .38, .1, y + 1.95, y + 4.5, "dark"); k.cone(q + o * .02, .55, .02, y + 4.6, y + 5.6, "white", 4)
        k.bar(c + o * .06, e, w / 2, .08, y + 6.6, y + 7.2, "white")
    c, e, o, w = k.fronts(P, 6)[0]; k.sign("crista", c + o * .2, e, o, y + 5.75, min(w * .8, 9), .7); k.bar(c - o * 1.5, e, .7, .7, y + 9.5, y + 11.4, "white"); k.cone(c - o * 1.5, .9, .03, y + 11.4, y + 15, "white", 4)


def sao_benedito(k, P):
    """Igreja de São Benedito: plain white colonial church, two rows of shuttered windows in stone frames, clay roof, and a square tower at the corner towards Praça Afonso Pena."""
    y0, y = k.base(P); c, e, o, w = max(k.fronts(P, 20), key=lambda f: f[3]); line = lambda g=0.0: k.outline(P, c, e, o, g); cut, glass, trim = [], [], []
    for box_, arch, l, spot in k.walls(P, c, e, o, 9):
        n = max(3, int(l // 4.0)); st = (l - 2) / n
        for i in range(n):
            u = (i + .5 - n / 2) * st
            for low, h in ((1.5, 2.1), (5.1, 2.0)): cut.append(box_(1.1, .9, h, u, 0, low + h / 2)); glass.append(box_(1.2, .06, h + .1, u, .24, low + h / 2)); trim += [box_(1.6, .24, .2, u, 0, low + h + .1), box_(1.6, .3, .16, u, 0, low - .08), box_(.2, .2, h + .2, u - .65, 0, low + h / 2), box_(.2, .2, h + .2, u + .65, 0, low + h / 2), box_(.06, .08, h, u, .2, low + h / 2)]
        trim += [box_(.6, .24, 8.6, f * (l / 2 - .3), 0, 4.2) for f in (-1, 1)]
    t = np.array([-1213.5, -1541.0]) - c; x, z = t @ -np.asarray(e), t @ -np.asarray(o)
    script = f"""
body = extrude2d({line()}, {y0 - y - .6:.2f}, 8.6) | cut([{",".join(cut)}]) | mat("white")
foot = extrude2d({line(.08)}, {y0 - y - .6:.2f}, .7) | mat("grey")
glass = union([{",".join(glass)}]) | mat("slate")
trim = union([{",".join(trim)}]) | mat("stone")
eaves = extrude2d({line(.4)}, 8.45, 8.75) | mat("cream")
tower = box(5.8, 5.8, 13.4, at=({x:.2f}, {z:.2f}, 6.3)) | cut(box(1.2, 9, 2.0, at=({x:.2f}, {z:.2f}, 10.6))) | cut(cyl(.6, 9, segs=16, axis=y), at=({x:.2f}, {z:.2f}, 11.6)) | cut(box(9, 1.2, 2.0, at=({x:.2f}, {z:.2f}, 10.6))) | cut(cyl(.6, 9, segs=16, axis=x), at=({x:.2f}, {z:.2f}, 11.6)) | mat("white")
ring = box(6.3, 6.3, .3, at=({x:.2f}, {z:.2f}, 8.9)) | add(box(6.5, 6.5, .35, at=({x:.2f}, {z:.2f}, 13.1))) | mat("stone")
bell = revolve([(0, 0), (.55, 0), (.42, .35), (.3, .8), (0, .95)], segs=14) | move({x:.2f}, {z:.2f}, 10.6) | mat("dark")
cap = cone(4.7, .05, 2.4, segs=4) | rot(0, 0, 45) | move({x:.2f}, {z:.2f}, 14.5) | mat("clay")
cross = box(.1, .1, 1.7, at=({x:.2f}, {z:.2f}, 16.4)) | add(box(.8, .1, .1, at=({x:.2f}, {z:.2f}, 16.7))) | mat("dark")
"""
    k.place(script, c, e, o, y); k.gable(P, y + 8.75, 3.4, "white")


def mural(k, P):
    """Seventeen-storey cream block over Óticas Carol; both narrow sides carry the big mural."""
    y0, y = k.base(P); top = y + 4.2 + 16 * 3; L = k.ring(P)[2]; k.plain(P.buffer(-.05), y0 - .6, top, "cream", "grey", True); k.bays(P, y + 4.2, top, "office", 6, 3, edges=[v > 12 for v in L]); Q = P.buffer(.03, join_style="mitre"); _, _, L, _, n = k.ring(Q); k.bays(Q, y + 4.2, top, "mural", 6, 6, edges=(np.abs(n[:, 0]) > .9) & (L > 3))
    for c, e, o, w in k.fronts(P, 5)[:3]: k.bar(c + o * .1, e, w / 2, .12, y + 2.9, y + 4.2, "navy"); k.sign("carol", c + o * .25, e, o, y + 3.0, min(w * .8, 7), 1.0)


def terminal(k, P):
    """Terminal Central: teal canopy on posts under rows of green vaults, the sign on the edge, and the light green water tower.
    Kiosks, benches, line boards and queue rails stand on the platform; the buses in the bays come from buses.py."""
    y0, y = k.base(P); r = shapely.get_coordinates(P.minimum_rotated_rectangle.exterior)[:4]; r = np.roll(r, -1, 0) if np.hypot(*(r[1] - r[0])) < np.hypot(*(r[2] - r[1])) else r; w = np.hypot(*(r[1] - r[0])); o = (r[0] - r[3]) / np.hypot(*(r[0] - r[3])); o = o if o[0] < 0 else -o; e = np.array([-o[1], o[0]]); c = r.mean(0) + o * np.hypot(*(r[2] - r[1])) / 2  # the long side towards Avenida São José
    line = lambda g=0.0: k.outline(P, c, e, o, g); q = shapely.get_coordinates(P.exterior) - c; X, Y = q @ -np.asarray(e), q @ -np.asarray(o); x0, x1, z0, z1 = X.min(), X.max(), Y.min(), Y.max()
    n = max(2, int(round((x1 - x0) / 6.4))); step = (x1 - x0) / n; inside = P.buffer(-1.2); posts = [(a, b) for a in np.arange(x0 + step / 2, x1, step) for b in np.arange(z0 + 2, z1, 7.5) if inside.contains(shapely.Point(c + -np.asarray(e) * a - np.asarray(o) * b))]
    a_ = np.arange(x0, x1, 2.0); rise = np.polyfit(a_, k.G(*(np.asarray(c)[:, None] - np.asarray(e)[:, None] * a_ - np.asarray(o)[:, None] * (z0 + z1) / 2)) - y, 1); mids = [x0 + step * (i + .5) for i in range(n)]; levels = [float(np.polyval(rise, a)) for a in mids]; top = max(levels)  # the ground falls 1.6 m along the platform: the floor steps down with it under a level roof
    script = f"""
deck = extrude2d({line()}, {top + 4.1:.2f}, {top + 4.75:.2f}) | mat("teal")
vaults = [cyl({step / 2 - .12:.2f}, {z1 - z0:.2f}, segs=20, axis=y) | scale(1, 1, .62) | move(x, {(z0 + z1) / 2:.2f}, {top + 4.7:.2f}) for x in [{",".join(f"{x0 + step * (i + .5):.2f}" for i in range(n))}]] | intersect(extrude2d({line(-.3)}, {top + 4.72:.2f}, {top + 8:.2f})) | mat("green")
posts = [cyl(.16, {top - min(levels) + 4.6:.2f}, segs=8) | move(p, q, {(top + min(levels) + 3.8) / 2:.2f}) for (p, q) in [{",".join(f"({a:.2f},{b:.2f})" for a, b in posts)}]] | mat("steel")
floor = [box({step:.2f}, {z1 - z0 + 4:.2f}, 1.2, at=(x, {(z0 + z1) / 2:.2f}, h - .4)) for (x, h) in [{",".join(f"({a:.2f},{h:.2f})" for a, h in zip(mids, levels))}]] | intersect(extrude2d({line(-.4)}, {min(levels) - 2:.2f}, {top + 2:.2f})) | mat("grey")
"""
    k.place(script, c, e, o, y); xs = lambda z, g, m=0: [(a, z) for a in np.arange(x0 + g / 2 + m, x1 - g / 2, g) if inside.contains(shapely.Point(c + -np.asarray(e) * a - np.asarray(o) * z).buffer(1.0))]; mid = (z0 + z1) / 2; floor_ = lambda a: levels[int(np.clip((a - x0) // step, 0, n - 1))]; L = lambda q: "[" + ",".join(f"({a:.2f},{b:.2f},{floor_(a):.2f})" for a, b in q) + "]"
    seat, line_ = xs(mid - 4.2, 6.4) + xs(mid + 4.2, 6.4), xs(z0 + 3.0, 6.0) + xs(z1 - 3.0, 6.0)
    k.place(f"""
kiosks = [box(4.2, 2.8, 2.7, at=(a, b, g + 1.55)) for (a, b, g) in {L(xs(mid, 14.0))}] | mat("cream")
shutters = [box(3.4, 2.86, 1.2, at=(a, b, g + 1.75)) for (a, b, g) in {L(xs(mid, 14.0))}] | mat("glass")
bands = [box(4.4, 3.0, .45, at=(a, b, g + 3.1)) for (a, b, g) in {L(xs(mid, 14.0))}] | mat("teal")
seats = [box(2.2, .42, .07, at=(a, b, g + .65)) | add(box(2.2, .06, .4, at=(a, b, g + .95))) for (a, b, g) in {L(seat)}] | mat("brick")
legs = [box(.08, .36, .44, at=(a, b, g + .42)) for (a, b, g) in {L([(a + f, b) for a, b in seat for f in (-.9, .9)])}] | mat("steel")
boards = [box(1.5, .08, .5, at=(a, b, g + 3.2)) for (a, b, g) in {L(line_)}] | mat("navy")
hangers = [box(.04, .04, .7, at=(a, b, g + 3.75)) for (a, b, g) in {L([(a + f, b) for a, b in line_ for f in (-.6, .6)])}] | mat("steel")
rails = [box(.05, 2.4, .05, at=(a, b, h)) for (a, b, h) in [{",".join(f"({a + 1.9:.2f},{b:.2f},{h + floor_(a + 1.9):.2f})" for a, b in line_ for h in (.75, 1.15))}]] | mat("yellow")
stands = [box(.06, .06, 1.0, at=(a, b, g + .68)) for (a, b, g) in {L([(a + 1.9, b + f) for a, b in line_ for f in (-1.17, 1.17)])}] | mat("yellow")
""", c, e, o, y)
    for c_, e_, o_, w_ in k.fronts(P, 9)[:3]: k.sign("terminal", c_ + o_ * .06, e_, o_, y + top + 4.12, min(w_ * .8, 9), .6)
    t = np.array([-1358.0, -2281.5]); g = float(k.G(*t[:, None])[0]); k.tube(t, 2.3, g, g + 9.5, "mint")


def presbiteriana(k, P):
    """Igreja Presbiteriana: cream nave with pointed windows and a tall corner tower under a slim grey spire."""
    y0, y = k.base(P); c, e, o, w = k.fronts(P, 8)[0]; line = lambda g=0.0: k.outline(P, c, e, o, g); cut, glass, trim = [], [], []
    for box_, arch, l, spot in k.walls(P, c, e, o, 8):
        n = max(2, int(l // 4)); st = (l - 2) / n
        for i in range(n): u = (i + .5 - n / 2) * st; cut.append(arch(1.0, .9, 3.0, u, 0, 2.0)); glass.append(box_(1.1, .06, 3.7, u, .25, 3.7)); trim += [box_(1.4, .3, .18, u, 0, 1.9)] + [box_(.18, .22, 3.6, u + g, 0, 3.6) for g in (-.6, .6)]
        trim += [box_(.5, .4, 6.6, (i - n / 2) * st, -.1, 3.2) for i in range(n + 1)]
    x = w / 2 - 2.4
    k.place(f"""
body = extrude2d({line()}, {y0 - y - .6:.2f}, 7.4) | cut([{",".join(cut)}]) | mat("cream")
foot = extrude2d({line(.08)}, {y0 - y - .6:.2f}, .8) | mat("grey")
glass = union([{",".join(glass)}]) | mat("slate")
trim = union([{",".join(trim)}]) | mat("stone")
tower = box(4.2, 4.2, 15.6, at=({x:.2f}, 1.6, 7.2)) | cut(box(1.0, 9, 2.0, at=({x:.2f}, 1.6, 12.0))) | cut(cyl(.5, 9, segs=14, axis=y), at=({x:.2f}, 1.6, 13.0)) | cut(box(9, 1.0, 2.0, at=({x:.2f}, 1.6, 12.0))) | cut(cyl(.5, 9, segs=14, axis=x), at=({x:.2f}, 1.6, 13.0)) | mat("cream")
belts = box(4.7, 4.7, .3, at=({x:.2f}, 1.6, 9.8)) | add(box(4.8, 4.8, .35, at=({x:.2f}, 1.6, 15.0))) | mat("stone")
spire = cone(2.9, .06, 7.5, segs=4) | rot(0, 0, 45) | move({x:.2f}, 1.6, 18.9) | mat("grey")
cross = box(.1, .1, 1.5, at=({x:.2f}, 1.6, 23.2)) | add(box(.7, .1, .1, at=({x:.2f}, 1.6, 23.4))) | mat("dark")
""", c, e, o, y); k.gable(P.buffer(-.1), y + 7.4, 3.6, "cream")


def familia(k, P):
    """Paróquia Sagrada Família: yellow brick under one wide, low roof on thin columns; the edge over the porch is a row of concrete shells. Round window over the door, tall arched windows with white rims all around."""
    y0, y = k.base(P); c, e, o, w = min(k.fronts(P, 20), key=lambda f: f[0][0] + f[0][1]); W, D = w / 2 + .3, P.area / w; low, top = 6.4, 10.2; z = lambda x, h=0: top - (top - low) * abs(x) / W + h
    band = lambda x, a, b: f"[(-{x:.2f}, {z(x, a):.2f}), (0, {z(0, a):.2f}), ({x:.2f}, {z(x, a):.2f}), ({x:.2f}, {z(x, b):.2f}), (0, {z(0, b):.2f}), (-{x:.2f}, {z(x, b):.2f})]"; flat = lambda q, a, b: f"extrude2d({q}, {-(b - a) / 2:.2f}, {(b - a) / 2:.2f}) | rot(90, 0, 0) | move(0, {(a + b) / 2:.2f}, 0)"
    n = 20; step = 2 * W / n; xs = [round(-W + (i + .5) * step, 2) for i in range(n)]; shell = ", ".join(f"({x}, {z(abs(x) + step / 2, -.95):.2f})" for x in xs); B = W - 2.2; arch = lambda r, h, d: f"box({2 * r}, {d}, {h}, at=(0, 0, {h / 2})) | add(cyl({r}, {d}, segs=20, axis=y) | move(0, 0, {h}))"
    front = [(-9.6, .5), (-5.4, .5), (5.4, .5), (9.6, .5)]; sides = [round(8 + 5.2 * i, 1) for i in range(int((D - 11) // 5.2) + 1)]
    spots = lambda g, side: "[" + ", ".join(f"win{side} | move({x}, {5 - g:.2f}, {h})" for x, h in front) + "]"; along = lambda a, g: "[" + ", ".join(f"{a} | rot(0, 0, 90) | move({s * (B + g):.2f}, {v}, .5)" for v in sides for s in (1, -1)) + "]"
    k.place(f"""
roof = {flat(band(W, -.35, 0), .3, D)} | mat("grey")
edge = {flat(band(W, -1.75, .05), 0, 1.3)} | cut([cyl({step * .43:.2f}, 3, segs=18, axis=y) | move(x, .6, h) for x, h in [{shell}]]) | cut([box({step * .86:.2f}, 3, 2.4, at=(x, .6, h - 1.2)) for x, h in [{shell}]]) | mat("ivory")
body = extrude2d([(-{B:.2f}, -1.2), ({B:.2f}, -1.2), ({B:.2f}, {z(B, -.3):.2f}), (0, {z(0, -.3):.2f}), (-{B:.2f}, {z(B, -.3):.2f})], {-(D - 5.6) / 2:.2f}, {(D - 5.6) / 2:.2f}) | rot(90, 0, 0) | move(0, {(D + 4.6) / 2:.2f}, 0) | mat("ochre")
trim = {flat(band(B, -.75, -.5), 4.93, 5.2)} | mat("white")
beams = [box(.25, {D - 1.6:.2f}, .5, at=(x, {D / 2:.2f}, {top} - {(top - low) / W:.4f} * abs(x) - .55)) for x in [-12, -8.2, -4.1, 4.1, 8.2, 12]] | mat("ivory")
posts = [box(.38, .5, h + 1, at=(x, 1.5, h / 2 - .5)) for x, h in [(-12, {z(12, -.4):.2f}), (-8.2, {z(8.2, -.4):.2f}), (-4.1, {z(4.1, -.4):.2f}), (4.1, {z(4.1, -.4):.2f}), (8.2, {z(8.2, -.4):.2f}), (12, {z(12, -.4):.2f})]] | mat("ivory")
_rimf = {arch(.95, 3.6, .14)}
_winf = {arch(.72, 3.6, .2)}
rims = {spots(.02, "").replace("win", "_rimf")} | add({along("_rimf", .02)}) | mat("white")
panes = {spots(.03, "").replace("win", "_winf")} | add({along("_winf", .03)}) | mat("blue_deep")
rose = cyl(1.5, .14, segs=28, axis=y) | move(0, 4.98, 6.4) | mat("white")
light = cyl(1.22, .2, segs=28, axis=y) | move(0, 4.97, 6.4) | mat("slate")
door = box(2.4, .2, 2.9, at=(0, 4.97, 1.25)) | mat("timber")
cross = box(.24, .24, 3.2, at=(1.6, 4, {top + 1.3:.2f})) | add(box(1.6, .24, .24, at=(1.6, 4, {top + 2.1:.2f}))) | mat("white")
""", c, e, o, y)


def igreja_listrada(k, P):
    """Cream church with red stripes on its curved parapet, an arched red gate and a stepped tower."""
    y0, y = k.base(P); c, e, o, w = max(k.fronts(P, 6), key=lambda f: f[3]); line = lambda g=0.0: k.outline(P, c, e, o, g); x = -w / 2 + 1.9
    k.place(f"""
body = extrude2d({line()}, {y0 - y - .6:.2f}, 6.2) | cut(box(2.6, 1.0, 2.6, at=(1.2, 0, 1.25))) | cut(cyl(1.3, 1.0, segs=24, axis=y), at=(1.2, 0, 2.55)) | cut(box(1.2, 1.0, 1.0, at=(-2.2, 0, 3.4))) | mat("cream")
foot = extrude2d({line(.07)}, {y0 - y - .6:.2f}, 1.1) | cut(box(2.6, 2, 3, at=(1.2, 0, .8))) | mat("red")
gate = box(2.7, .1, 4.0, at=(1.2, .3, 1.9)) | mat("red")
glass = box(1.3, .06, 1.1, at=(-2.2, .3, 3.4)) | mat("glass")
stripes = [box({w - 4.4:.2f}, .2, .16, at=(1.9, -.02, 4.9 + .35 * i)) for i in range(4)] | mat("red")
tower = box(3.2, 3.2, 11, at=({x:.2f}, 1.6, 5)) | add(box(2.4, 2.4, 2.6, at=({x:.2f}, 1.6, 11.6))) | cut(box(.8, .6, 1.6, at=({x:.2f}, 0, 8.4))) | mat("cream")
caps = box(3.6, 3.6, .3, at=({x:.2f}, 1.6, 10.5)) | add(box(2.8, 2.8, .3, at=({x:.2f}, 1.6, 12.9))) | mat("red")
slit = box(.9, .06, 1.7, at=({x:.2f}, .25, 8.4)) | mat("dark")
""", c, e, o, y); k.gable(P.buffer(-.3), y + 6.0, 2.2, "cream", .1)


def fatima(k, P):
    """Nossa Senhora de Fátima on its square in São Dimas: a plain cream gable with a blue cross, a low porch on white posts round it, a curved clear canopy over the door and a round chapel at the back corner."""
    y0, y = k.base(P); c, e, o, w = max(k.fronts(P, 8), key=lambda f: f[2][1]); deep = float(P.area / w); h = round(float(w) / 2, 2); low = y0 - y - .6  # the front looks south
    posts = [(x, -1.75) for x in (-h - 1.75, -2.6, 2.6, h + 1.75)] + [(s_ * (h + 1.75), v) for s_ in (-1, 1) for v in np.arange(3.4, deep - 1, 4.6)]
    wins = [(s_ * h, v) for s_ in (-1, 1) for v in (5.2, 10.4, 15.6)]; arc = [(-7.35 + 5.6 * (1 - np.cos(t)), 2.7 + 1.9 * np.sin(t)) for t in np.linspace(0, np.pi / 2, 9)]
    k.place(f"""
body = extrude2d([({-h:.2f}, {low:.2f}), ({h:.2f}, {low:.2f}), ({h:.2f}, 6.7), (0, 8.5), ({-h:.2f}, 6.7)], {-deep:.2f}, 0) | rot(90, 0, 0) | cut([box(.5, 2.3, 1.05, at=(x, v, 4.35)) for (x, v) in {wins}]) | cut(box(2.2, .5, 2.5, at=(0, 0, 1.25))) | mat("ivory")
foot = box({w + .1:.2f}, {deep + .1:.2f}, {1.0 - low:.2f}, at=(0, {deep / 2:.2f}, {(1.0 + low) / 2:.2f})) | cut(box(2.2, .6, 2.5, at=(0, 0, 1.25))) | mat("slab_dark")
glass = union([box(.06, 2.3, 1.05, at=(x * .972, v, 4.35)) for (x, v) in {wins}] + [box(.16, 1.5, 2.3, at=(x, v, 1.2)) for (x, v) in {wins}] + [box(2.2, .06, 2.5, at=(0, .2, 1.25))]) | mat("glass")
bars = union([box(.05, .05, 1.05, at=(x * .985, v, 4.35)) for (x, v) in {[(x, v + d) for x, v in wins for d in (-.6, 0, .6)]}] + [box(.05, 2.3, .05, at=(x * .985, v, 4.35)) for (x, v) in {wins}] + [box(.2, .07, 2.3, at=(x, v, 1.2)) for (x, v) in {wins}]) | mat("white")
roof = extrude2d([({-h:.2f}, 6.72), (0, 8.52), ({h:.2f}, 6.72), ({h:.2f}, 6.8), (0, 8.6), ({-h:.2f}, 6.8)], {-deep:.2f}, -.15) | rot(90, 0, 0) | mat("grey")
porch = box({w + 4:.2f}, {deep + 2:.2f}, .22, at=(0, {deep / 2 - 1:.2f}, 3.0)) | cut(box({w - .2:.2f}, {deep + 2:.2f}, 1, at=(0, {deep / 2 + 1.1:.2f}, 3.0))) | mat("white")
posts = [box(.2, .2, {2.9 - low:.2f}, at=(x, v, {(2.9 + low) / 2:.2f})) for (x, v) in {[(round(float(a), 2), round(float(b), 2)) for a, b in posts]}] + [box(.1, .1, 2.7, at=(x, v, 1.35)) for (x, v) in [(-2.3, -7.2), (2.3, -7.2), (-2.3, -4.4), (2.3, -4.4)]] | mat("white")
cover = extrude2d({[(round(float(a), 3), round(float(b), 3)) for a, b in arc] + [(round(float(a), 3), round(float(b) - .05, 3)) for a, b in arc[::-1]]}, -2.5, 2.5) | rot(90, 0, 90) | mat("steel")
ribs = union([extrude2d({[(round(float(a), 3), round(float(b) + .03, 3)) for a, b in arc] + [(round(float(a), 3), round(float(b) - .1, 3)) for a, b in arc[::-1]]}, v, v + .07) for v in [-2.53, -1.27, -.03, 1.2, 2.46]]) | rot(90, 0, 90) | mat("white")
chapel = cyl(3.1, {4.6 - low:.2f}, segs=32) | move({h - 2.2:.2f}, {deep + .6:.2f}, {(4.6 + low) / 2:.2f}) | mat("ivory")
ring = cyl(3.3, .3, segs=32) | move({h - 2.2:.2f}, {deep + .6:.2f}, 4.1) | mat("white")
cross = box(.16, .12, 2.1, at=(0, -.05, 5.9)) | add(box(1.1, .12, .16, at=(0, -.05, 6.35))) | mat("blue")
""", c, e, o, y)


def ues(k, P):
    """Unidade de Especialidades de Saúde: glass and pale green below, a floating skin of orange and yellow triangles above, cut by dark slits."""
    y0, y = k.base(P); k.plain(P.buffer(-.7), y0 - .6, y + 4.2, "mint", False, True); k.bays(P.buffer(-.65), y + .3, y + 3.9, "office", 5, 3.6); k.plain(P, y + 4.0, y + 11.2, "orange", "grey"); k.lid(P.buffer(-.01), y + 4.02, "grey"); skin_ = P.buffer(.06, join_style="mitre"); k.bays(skin_, y + 4.0, y + 11.2, "facets", 7.2, 7.2)
    for c, e, o, w in k.fronts(P, 14)[:3]:
        for f, h in ((.18, 6.3), (-.12, 7.6), (.3, 9.0)): k.bar(c + e * w * f + o * .02, e, min(4, w * .12), .1, y + h, y + h + .5, "dark")
        k.sign("ues", c - e * w * .22 + o * .14, e, o, y + 8.2, min(w * .4, 14), 1.3)


def caixa_dagua(k, P):
    """Bare concrete water tower of Rua Euclides Miragaia: a thick round stem that opens into a wide bowl. The bowl is as wide as mapped, the height is judged from photos."""
    y0, y = k.base(P); q = P.centroid; c = np.array([q.x, q.y]); r = float(np.sqrt(P.area / np.pi))
    k.cone(c, 3.6, 3.1, y0 - .6, y + 20, "grey", 24); k.cone(c, 3.1, r * .72, y + 20, y + 24, "grey", 32); k.cone(c, r * .72, r, y + 24, y + 27, "grey", 32); k.tube(c, r, y + 27, y + 28.2, "grey", sides=32); k.dome(c, r, y + 28.2, 1.6, "grey")


def quiosque(k, P):
    """Kiosk on the edge of the Banhado: white counter under grey shutters, a crown of dark timber with cut corners, and a tall tower of white stone at the end next to its neighbour."""
    y0, y = k.base(P); r = shapely.get_coordinates(P.minimum_rotated_rectangle.exterior)[:4]; r = np.roll(r, -1, 0) if np.hypot(*(r[1] - r[0])) < np.hypot(*(r[2] - r[1])) else r; c = r.mean(0); d = (r[1] - r[0]) / 2; near = np.array([-1359.5, -2050.3]); d = d if np.hypot(*(c + d - near)) < np.hypot(*(c - d - near)) else -d; l = np.hypot(*d); d /= l
    s = np.array([-d[1], d[0]]); w = np.hypot(*(r[2] - r[1])) / 2; box_ = lambda a, b, h: shapely.Polygon([c + d * i + s * j for i, j in ((a, -h), (b, -h), (b, h), (a, h))]); crown = box_(-l, l - 1.6, w).buffer(-.9, join_style="mitre").buffer(.9, join_style="bevel"); body = crown.buffer(-.55)
    k.plain(body, y0, y + 1.1, "white", False, True); k.lid(body.buffer(.12), y + 1.12, "grey"); k.plain(body.buffer(-.15), y + 1.1, y + 2.5, "steel", False)
    for h in np.arange(1.2, 2.45, .14): k.plain(body.buffer(-.12), y + h, y + h + .05, "grey", False)
    k.plain(crown, y + 2.5, y + 3.5, "timber", "grey"); k.plain(box_(l - 1.7, l, w * .8), y0, y + 4.5, "white", "grey", True)


def quiosque_fundos(k, P):
    """The plain white block behind a kiosk."""
    y0, y = k.base(P); k.plain(P, y0, y + 3.9, "white", "grey", True)


def torre_verde(floors):
    """Stepped hotel tower beside the Dutra: dark green glass in upright strips, a light concrete shaft in the corner that rises above the roofs."""
    def f(k, P):
        y0 = k.base(P)[0]; g = float(k.G(np.array([-838.0]), np.array([336.0]))[0]); top = g + floors * 3.35 + 1.5; wall_ = P.buffer(-.02)
        k.bays(wall_, g, top - 1.5, "green_glass", 4.2, 3.35); k.plain(P, top - 1.5, top, "moss_dark", "slab_dark"); k.plain(P, y0 - .6, g + .02, "moss_dark", False, True)
        if floors == 13 and P.area > 200: k.tube(np.array([-838.8, 332.0]), 3.3, y0 - .6, top + 5, "stone", sides=24)
    f.__name__ = "torre_verde"; return f


WHAT = {16012152: places.coronel, 255240979: fatima, **{492177052 + i: torre_verde(n) for i, n in enumerate((13, 13, 11, 9, 13, 11, 9))}, 303894211: familia, 1226916882: quiosque, 1623534405: quiosque, 2562217254: quiosque, 4191765401: quiosque_fundos, 658818434: caixa_dagua, 923857193: presbiteriana, 660796997: igreja_listrada, 658959864: ues, 754032847: terminal, 478141203: biblioteca, 217690611: igreja_crista, 265355733: sao_benedito, 217481072: mural, 238085157: mario_covas, 217478039: vale_sul, 217479895: colinas, 338552105: green_tower, 338552107: tulip, 218661752: centervale, 642606579: flor_do_ype, 255230496: matriz, 255230494: mercado, 238081362: city_hall, 217497122: hospital, 487981079: dimas, 217889410: camara, 316616326: pavilhao, **aranha.WHAT}


def build(info, G, main_pts, B, m, data=None, region=None, road=None, box=None):
    """info: (footprint, ground height, height, id) as buildings.buildings returns it. Returns the texture sheets."""
    items = [(t, b, i, "board") for t, b, i in SIGNS.values()]; img, uv = sign_sheet(items, 2, (768, 96)); k = Kit(B, m, G, cKDTree(main_pts), dict(zip(SIGNS, uv))); done = []
    for P, base, h, number, _ in info:
        if number in WHAT: WHAT[number](k, P); done.append(WHAT[number].__name__)
    D = (detail.load(data, region) or {"osm": []})["osm"] if data else []
    if D: print("petrol stations:", stations.build(k, D, road, info, box))
    for _, kind, t, p in D:
        if kind != "way" or t.get("landuse") != "cemetery": continue
        P = detail.polygon(p); mid = P.centroid
        if box and not (box[0] < mid.x < box[2] and box[1] < mid.y < box[3]): continue
        places.cemetery(k, P, [q[0] for _, n, s, q in D if n == "node" and s.get("barrier") == "gate" and P.distance(shapely.Point(q[0])) < 4], [b for b, *_ in info if b.intersects(P)], road, np.random.default_rng(7))
    k.barriers = grounds.build(k, D, road, info, box) if D else []
    if D: parks.build(k, data, [e for e in D if not box or box[0] < np.mean(e[3], 0)[0] < box[2] and box[1] < np.mean(e[3], 0)[1] < box[3]], road, info)
    B.flush(); print(f"landmarks: {', '.join(done)}; missing: {[f.__name__ for n, f in WHAT.items() if f.__name__ not in done]}")
    return {"marks": sheet(), "mark_signs": img}, k.barriers


if __name__ == "__main__":
    import sys
    sheet().save(sys.argv[1])
