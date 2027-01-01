"""Places of the city centre that are more than a building: the Bar do Coronel with its tables on the pavement, and the cemetery across the street."""
import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont

FONT = "C:/Windows/Fonts/"


def boxes(k, c, d, half, y0, y1, colour, solid=False, lod=0, top=True):
    """Many upright boxes at once: middles c, directions d, half sizes (along, across), from y0 to y1."""
    c, d = np.atleast_2d(c).astype(float), np.broadcast_to(np.atleast_2d(d), (len(np.atleast_2d(c)), 2)); n = len(c); half = np.broadcast_to(np.asarray(half, float), (n, 2)); y0, y1 = (np.broadcast_to(np.asarray(v, float), n) for v in (y0, y1)); r = np.c_[-d[:, 1], d[:, 0]]
    q = [c + d * half[:, :1] * i + r * half[:, 1:] * j for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; p = lambda a, y: np.c_[a[:, 0], y, a[:, 1]]; uv = np.broadcast_to(np.array(k.colour(colour)) if isinstance(colour, str) else np.array([k.colour(v) for v in colour]), (n, 2)); key = ("marks", "1WALL" if solid else "VIS", 1, lod)
    for i, m in enumerate((-r, d, r, -d)): a, b = q[i], q[(i + 1) % 4]; k.B.add(key, p(a, y0), p(b, y0), p(b, y1), p(a, y1), [uv] * 4, np.c_[m[:, 0], np.zeros(n), m[:, 1]])
    if top: k.B.add(("marks", "VIS", 1, lod), *(p(a, y1) for a in q), [uv] * 4, np.tile([0, 1.0, 0], (n, 1)))


# ---------- Bar do Coronel ----------
def coronel_cells(img, d, x, y, name, C):
    """Painted cells for landmarks.sheet: the sign with hat and moustache, the walls under the canopy and the canopy itself."""
    R = lambda a, b, c, e, f: d.rectangle((x + a, y + b, x + c - 1, y + e - 1), fill=f); cream, ox, white, ink = (226, 214, 178), (104, 42, 36), (244, 244, 236), (34, 34, 36)
    if name == "coronel_canopy": [R(i, 0, i + 8, C, (196 - 26 * (i // 8 % 2), 188 - 26 * (i // 8 % 2), 168 - 24 * (i // 8 % 2))) for i in range(0, C, 8)]; return
    if name == "coronel_sign":
        u = 4; im = Image.new("RGB", (C * u, C * u), white); g = ImageDraw.Draw(im); L = lambda p, w=9: g.line([(a * u, b * u) for a, b in p], fill=ink, width=w, joint="curve")
        g.polygon([(a * u, b * u) for a, b in ((92, 62), (104, 58), (110, 38), (124, 32), (136, 38), (142, 33), (152, 42), (154, 58), (176, 52), (168, 66), (140, 72), (112, 70))], fill=white); L([(74, 58), (92, 70), (128, 76), (162, 68), (184, 50), (154, 58), (150, 40), (140, 32), (130, 38), (118, 32), (106, 42), (104, 62), (74, 58)])  # hat
        g.polygon([(a * u, b * u) for a, b in ((128, 84), (140, 82), (152, 90), (162, 104), (146, 101), (128, 94), (110, 101), (94, 104), (104, 90), (116, 82))], fill=ink)  # moustache
        L([(22, 112), (40, 128), (26, 166), (60, 160), (128, 152), (196, 160), (230, 166), (216, 128), (234, 112), (196, 110), (128, 102), (60, 110), (22, 112)], 8); f = lambda n, s: ImageFont.truetype(FONT + n, s)
        g.text((128 * u, 131 * u), "CORONEL", ink, f("georgiab.ttf", 31 * u), anchor="mm"); g.text((128 * u, 181 * u), "BAR E RESTAURANTE", ink, f("georgiab.ttf", 14 * u), anchor="mm"); g.text((128 * u, 204 * u), "1992", ink, f("georgiai.ttf", 22 * u), anchor="mm"); img.paste(im.resize((C, C), Image.LANCZOS), (x, y)); return
    R(0, 0, C, C, cream); R(0, 116, C, C, ox); R(0, 112, C, 117, (70, 28, 24))
    if name == "coronel_door":  # a pair of dark doors with lamps of light behind them
        R(62, 26, 194, C, (30, 26, 26)); R(126, 26, 130, C, (16, 14, 14)); [d.ellipse((x + a, y + 40, x + a + 26, y + 66), fill=(236, 226, 190)) for a in (80, 148)]; [R(a, 76, a + 50, 240, (44, 36, 34)) for a in (70, 136)]
    elif name == "coronel_hatch": R(40, 48, 216, 150, (58, 46, 40)); R(48, 56, 208, 142, (24, 24, 26)); R(36, 150, 220, 160, (126, 92, 54)); [R(a, 66, a + 7, 92, (196, 168, 90)) for a in range(56, 204, 15)]; R(50, 94, 206, 97, (120, 90, 60))
    else: R(100, 60, 128, 82, (190, 178, 146)); R(168, 40, 222, 84, (60, 42, 32)); R(172, 44, 218, 80, (214, 196, 150))


def coronel(k, P):
    """Corner pub since 1992: white parapet with turned half columns and an olive cornice, a corrugated canopy round both streets, cream and oxblood walls, a cut-off corner with the hat and moustache, and folding tables on the pavement. Rua Francisco Rafael 298."""
    P = shapely.geometry.polygon.orient(P.simplify(.3), 1); q = shapely.get_coordinates(P.exterior)[:-1]; i = int(np.argmax(q @ (.55, -1.0))); a, b, c = q[i - 1], q[i], q[(i + 1) % len(q)]; cut = 2.7; to = lambda v: b + (v - b) / np.hypot(*(v - b)) * cut; q = np.vstack([q[:i], to(a), to(c), q[i + 1:]]); P = shapely.Polygon(q)
    y0, y = k.base(P); A, D, L, d, n = k.ring(P); street = (n[:, 0] > .5) | (n[:, 2] < -.5); EAVE, WALL, TOP = 2.95, 3.55, 6.1
    k.plain(P, y0, y, "oxblood", False, True); k.plain(P.buffer(-.02), y, y + TOP, "cream", "grey", True)
    pick = lambda i, j, r, rows, m: "coronel_door" if m == 1 or j % 4 == 1 else "coronel_hatch" if j % 4 == 3 else "coronel_wall"
    k.bays(P, y, y + WALL, "coronel_wall", 3.3, WALL, pick, street, .02)
    k.plain(P.buffer(.05, join_style="mitre").difference(P.buffer(-.3)), y + WALL, y + TOP, "white", "white")
    for g, lo, hi in ((.12, 5.55, 5.7), (.24, 5.7, 5.86), (.36, 5.86, 6.06), (.2, 6.06, 6.2)): k.plain(P.buffer(g, join_style="mitre"), y + lo, y + hi, "olive", "olive")
    # signs on the cut-off corner and along both streets, half columns between the panels
    for i in np.flatnonzero(street & (L > 2.4)):
        m = max(1, int(round(L[i] / 3.1))); s = L[i] / m; o = n[i][[0, 2]]
        for j in range(m):
            mid = A[i] + d[i] * (j + .5) * s
            if m == 1 or j % 3 == 1:
                u, v = (np.array([mid - d[i] * .95 * w + o * .075]) for w in (-1, 1)); cell(k, "coronel_sign", u, v, y + 3.66, y + 5.5, n[i])
        at = A[i] + d[i] * np.arange(m + 1)[:, None] * s + o * .05; at[0] += d[i] * .12; at[-1] -= d[i] * .12
        for h0, h1, r in ((3.6, 3.78, .15), (3.78, 3.9, .09), (3.9, 4.14, .13), (4.14, 4.3, .07), (4.3, 4.56, .12), (4.56, 4.66, .07), (4.66, 4.92, .13), (4.92, 5.06, .07), (5.06, 5.3, .12), (5.3, 5.42, .08), (5.42, 5.56, .15)): boxes(k, at, d[i], (r, r * .8), y + h0, y + h1, "white", lod=250)
    # canopy: its outer edge is the wall line moved out, meeting at the corners
    edge = np.flatnonzero(street); edge = np.roll(edge, -int(np.flatnonzero(~np.isin((edge - 1) % len(L), edge))[0])); pts = np.vstack([A[edge], D[edge[-1:]]]); no = n[edge][:, [0, 2]]; out = 2.3; o = np.vstack([no[:1], [(u + v) / (1 + u @ v) for u, v in zip(no, no[1:])], no[-1:]]); far = pts + o * out; p = lambda a, h: np.c_[a[:, 0], np.full(len(a), y + h), a[:, 1]]
    for s in range(len(edge)):
        a, b, a2, b2 = pts[s:s + 1], pts[s + 1:s + 2], far[s:s + 1], far[s + 1:s + 2]; m = max(1, int(round(L[edge[s]] / 2.56))); f = np.arange(m)[:, None] / m; g = f + 1 / m; lerp = lambda u, v, t: u + (v - u) * t; up = np.array([no[s][0] * .25, 1.0, no[s][1] * .25]); up /= np.linalg.norm(up)
        for h, w, side in ((0, 0, up), (-.05, 1, -up)): cell(k, "coronel_canopy", lerp(a2, b2, f), lerp(a2, b2, g), y + EAVE + h, y + WALL + h, side, lerp(a, b, f), lerp(a, b, g))
        u = np.tile(k.colour("white"), (1, 1)); q_ = no[s]; k.B.add(("marks", "VIS", 1, 0), p(a2, EAVE - .2), p(b2, EAVE - .2), p(b2, EAVE + .03), p(a2, EAVE + .03), [u] * 4, np.array([[q_[0], 0, q_[1]]])); k.B.add(("marks", "VIS", 1, 0), p(a2 - q_ * .03, EAVE - .2), p(b2 - q_ * .03, EAVE - .2), p(b2 - q_ * .03, EAVE), p(a2 - q_ * .03, EAVE), [u] * 4, np.array([[-q_[0], 0, -q_[1]]]))
    # folding tables with four chairs on the pavement under the canopy
    spots = np.vstack([A[i] + d[i] * t + n[i][[0, 2]] * 1.35 for i in np.flatnonzero(street & (L > 8)) for t in np.arange(3.2, L[i] - 2, 2.5)]); turn = np.repeat(d[street & (L > 8)], [len(np.arange(3.2, l - 2, 2.5)) for l in L[street & (L > 8)]], 0); side = np.c_[-turn[:, 1], turn[:, 0]]; g = k.G(*spots.T) + .15
    far = dict(lod=250); boxes(k, spots, turn, (.35, .35), g + .7, g + .74, "timber", **far)
    for s in (1, -1): boxes(k, spots + turn * .28 * s, turn, (.02, .3), g, g + .7, "timber", top=False, **far)
    for e, f in ((turn, side), (-turn, side)):
        seat = spots + e * .62; boxes(k, seat, e, (.19, .2), g + .43, g + .46, "timber", **far); boxes(k, seat + e * .2, e, (.015, .2), g + .46, g + .86, "timber", **far)
        for s in (1, -1): boxes(k, seat + f * .18 * s, e, (.18, .015), g, g + .43, "timber", top=False, **far)


def cell(k, name, a, b, y0, y1, n, a1=None, b1=None):
    """One painted cell on a slanting or upright piece with the lower edge a-b and the upper edge a1-b1, which lies above it when not given."""
    from landmarks import C, CELLS, N
    a1, b1 = a if a1 is None else a1, b if b1 is None else b1; x, v = CELLS[name] % N / N, CELLS[name] // N / N; e = 1.5 / (N * C); t = lambda s, r: np.tile([s, r], (len(a), 1)); p = lambda q, h: np.c_[q[:, 0], np.full(len(q), h), q[:, 1]]
    k.B.add(("marks", "VIS", 1, 0), p(a, y0), p(b, y0), p(b1, y1), p(a1, y1), [t(x + e, v + 1 / N - e), t(x + 1 / N - e, v + 1 / N - e), t(x + 1 / N - e, v + e), t(x + e, v + e)], np.tile(n, (len(a), 1)))


# ---------- cemetery ----------
def cemetery(k, P, gates, keep, road, rng):
    """Cemitério Padre Rodolfo Komórek: cream wall with a coping of clay tiles and a wire fence on it, as photos from the north show; inside, two avenues from its gates and rows of low tombs. The place of each tomb is made up, their number and the avenues follow the satellite picture."""
    P = P.difference(road.buffer(1.5)); P = max(shapely.get_parts(P), key=lambda g: g.area).simplify(.3); ring = P.exterior; c = shapely.get_coordinates(P.minimum_rotated_rectangle.exterior)[:4]; e = c[1] - c[0]; f = c[2] - c[1]; u = e if np.hypot(*e) > np.hypot(*f) else f; u = u / np.hypot(*u); u = u if u[0] > 0 else -u; v = np.array([-u[1], u[0]])
    doors = [ring.interpolate(ring.project(shapely.Point(g))) for g in gates]; line = ring.difference(shapely.union_all([g.buffer(2.3) for g in doors])); pieces = []
    for l in shapely.get_parts(line):
        q = shapely.get_coordinates(l)
        for a, b in zip(q, q[1:]): m = max(1, int(np.ceil(np.hypot(*(b - a)) / 4))); t = np.linspace(0, 1, m + 1)[:, None]; w = a + (b - a) * t; pieces += list(zip(w, w[1:]))
    A, B = (np.array(s) for s in zip(*pieces)); M = (A + B) / 2; L = np.hypot(*(B - A).T); D = (B - A) / L[:, None]; lo = np.minimum(k.G(*A.T), k.G(*B.T)); hi = np.maximum(k.G(*A.T), k.G(*B.T)) + .14
    boxes(k, M, D, np.c_[L / 2 + .04, np.full(len(L), .1)], lo - .4, hi + 2.5, "ivory", True); boxes(k, M, D, np.c_[L / 2 + .04, np.full(len(L), .19)], hi + 2.5, hi + 2.58, "clay"); boxes(k, M, D, np.c_[L / 2 + .04, np.full(len(L), .1)], hi + 2.58, hi + 2.66, "clay")
    boxes(k, A, D, (.025, .025), lo + 2.5, hi + 3.9, "grey", lod=250); [boxes(k, M, D, np.c_[L / 2, np.full(len(L), .006)], hi + h, hi + h + .012, "grey", lod=250) for h in (2.95, 3.25, 3.55, 3.85)]
    for g in doors:  # two pillars and a pair of iron gates
        g = np.array(g.coords[0]); t = D[np.argmin(np.hypot(*(M - g).T))]; h = float(k.G(*g)[0]) + .14; boxes(k, g + np.outer((-2.3, 2.3), t), t, (.3, .3), h - .5, h + 3.1, "ivory", True); boxes(k, g + np.outer((-2.3, 2.3), t), t, (.38, .38), h + 3.1, h + 3.25, "clay")
        boxes(k, g + np.outer(np.arange(-1.95, 2, .14), t), t, (.012, .012), h + .06, h + 2.5, "dark", True, top=False); boxes(k, [g, g], t, (2, .02), h + np.array([.1, 2.35]), h + np.array([.16, 2.42]), "dark")
    q = shapely.get_coordinates(P); o = q.mean(0); U, V = (q - o) @ u, (q - o) @ v; X, Y = np.meshgrid(np.arange(U.min(), U.max(), 1.5), np.arange(V.min(), V.max(), 3.3)); X, Y = X.ravel(), Y.ravel(); X = X + np.floor((X - U.min()) / 12) * 1.3; T = o + np.outer(X, u) + np.outer(Y, v) + rng.normal(0, .06, (len(X), 2))
    lanes = [shapely.LineString([np.array(g.coords[0]) - w * 400, np.array(g.coords[0]) + w * 400]).buffer(2.4, cap_style="flat") for g, w in zip(doors, (u, v))]; free = P.buffer(-2.2).difference(shapely.union_all(lanes + [b.buffer(1.5) for b in keep])); T = T[shapely.contains_xy(free, *T.T) & (rng.random(len(T)) < .88)]
    n = len(T); g = k.G(*T.T) + .1; kind = rng.random(n); tall = np.where(kind < .035, rng.uniform(1.9, 2.7, n), rng.uniform(.35, .75, n)); stone = np.array(["white", "grey", "stone", "slab_dark", "steel", "rose", "ivory"])[rng.choice(7, n, p=[.24, .25, .16, .1, .1, .07, .08])]; lod = dict(lod=250)
    boxes(k, T, v, (1.05, .46), g - .3, g + tall, stone, **lod); low = kind > .035; boxes(k, T[low], v, (1.12, .53), (g + tall)[low], (g + tall)[low] + .07, stone[low], **lod)
    h = low & (kind < .62); s = np.where(rng.random(n) < .5, 1, -1)[:, None]; boxes(k, (T + v * s * .98)[h], v, (.06, .36), (g + tall)[h], (g + tall)[h] + rng.uniform(.35, .8, h.sum()), stone[h], **lod)
    h = kind > .8; w = (T + v * s * .95)[h]; b = (g + tall)[h]; boxes(k, w, v, (.05, .05), b, b + .85, "white", **lod); boxes(k, w, v, (.05, .25), b + .5, b + .6, "white", **lod)
    print(f"cemetery: {L.sum():.0f} m of wall, {len(doors)} gates, {n} tombs")
