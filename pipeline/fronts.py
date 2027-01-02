"""Buildings whose front was looked up in photos: right colour, storeys, kind of façade, shop sign and awning. The facts come from survey/AREA/buildings.json.

facade           panel (flat cladding above the shop), windows (rows of separate windows), bands (long strips of windows), grid (concrete frame), glass, blank
building:levels  storeys, ground floor included        building:colour, facade:trim   #rrggbb of the walls and of frames, slabs or stripes
sign             text on the shop sign                 sign:back, sign:colour         its colours
shop:front       glass, shutter, open or none          awning                         #rrggbb, only where there is one
"""
import re

import numpy as np
import shapely
from PIL import Image, ImageDraw

import shopfront, survey
from facades import shade, window, worn

LOW, UP = 3.7, 3.0          # metres of the ground floor and of each storey above
CELL, WIDE = (1024, 256), 12.0   # pixels of one storey of one façade, and the metres of wall it covers
KINDS = ("panel", "windows", "bands", "grid", "glass", "blank", "plain")
ROWS = 32                   # storeys above each other on one sheet, two side by side
HOLES = {"windows": (57, 201, 59, 178), "bands": (3, 253, 63, 175), "grid": (27, 239, 41, 197)}  # left, right, top and bottom of the opening in each 256 pixels, which are 3 m
_block = [None]             # part of town being built: each keeps to its own sheets, so that few of them are needed at a time
_cells = {}                 # (kind, wall, trim) -> running number; every 64 fill a sheet


def rgb(text, default):
    return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5)) if re.fullmatch("#[0-9a-fA-F]{6}", text or "") else default


def quiet(c):
    """A loud colour belongs to the shop it was seen on: a building that only borrows it gets a pale shade of it."""
    v = [int(c[i:i + 2], 16) for i in (1, 3, 5)]; g = max(v); k = min(1, .22 * g / max(g - min(v), 1)); return "#" + "".join(f"{round((g - (g - x) * k) * (1 if k == 1 else .4) + (0 if k == 1 else .6 * 214)):02x}" for x in v)


def near(c, step, tints):
    """The closest of a few colours. Brightness and tint are rounded apart: red, green and blue rounded one by one turned cream walls pink and green."""
    g = max(c); top = min(int(g / step + .5) * step, 250); return tuple(max(0, int(top - min(tints, key=lambda d: abs(d - (g - v))))) for v in c)


assert near((236, 232, 224), 26, (0, 6, 13, 22)) == (234, 228, 221) and len(set(near((206, 206, 206), 26, (0, 6)))) == 1


def cell(kind, wall, trim=(150, 150, 148)):
    assert kind in KINDS, kind
    if kind in ("blank", "plain"): kind, trim = "plain", (0, 0, 0)
    return _cells.setdefault((_block[0], kind, near(wall, 32, (0, 8, 18, 32, 52, 85, 130, 200)), near(trim, 84, (0, 40, 130))), len(_cells))  # close colours share a place


def sheets():
    """Texture sheets with one storey of every kind and colour in use."""
    return {f"surveyed_{n}": sheet(n) for n in range(-(-len(_cells) // (2 * ROWS)))}


def sheet(number):
    w, h = CELL; img = Image.new("RGB", (2 * w, ROWS * h), (180, 180, 178)); g = ImageDraw.Draw(img)
    for (_, kind, wall, trim), k in _cells.items():
        if k // (2 * ROWS) != number: continue
        k %= 2 * ROWS
        x, y = k % 2 * w, k // 2 * h; rng = np.random.default_rng(700 + k); g.rectangle((x, y, x + w - 1, y + h - 1), fill=wall)
        if kind == "panel":
            for i in range(0, w, 102): g.line((x + i, y, x + i, y + h), fill=shade(wall, .86), width=2)
            for i in (0, 128): g.line((x, y + i, x + w, y + i), fill=shade(wall, .86), width=2)
        elif kind == "windows":
            for i in range(4): window(g, x + 60 + i * 256, y + 62, 138, 112, rng, frame=trim, panes=int(rng.integers(2, 5)))
            g.rectangle((x, y + h - 14, x + w, y + h - 9), fill=shade(wall, .82))
        elif kind == "bands":
            for i in range(8): window(g, x + 4 + i * 128, y + 66, 120, 106, rng, frame=trim, panes=2, curtain=.25)
            g.rectangle((x, y + 178, x + w, y + 190), fill=trim); g.rectangle((x, y + 50, x + w, y + 58), fill=trim)
        elif kind == "grid":
            for i in range(4): window(g, x + 30 + i * 256, y + 44, 206, 150, rng, frame=shade(trim, .8), panes=3); g.rectangle((x + i * 256 - 8, y, x + i * 256 + 16, y + h), fill=trim)
            g.rectangle((x, y + h - 34, x + w, y + h), fill=trim)
        elif kind == "glass":
            for i in range(10): g.rectangle((x + i * 102 + 3, y + 3, x + i * 102 + 99, y + h - 4), fill=shade((58, 80, 100), rng.uniform(.8, 1.2)))
            for i in range(11): g.line((x + i * 102, y, x + i * 102, y + h), fill=trim, width=5)
    return worn(img, 61, .7)


def front(B, m, t, P, A, C, d, L, n, base, y0, toward, rng, far, pre, hide, tools, number=0):
    """Build one surveyed building. toward: walls that face a street. Returns (height, sign or None)."""
    wall, cap, at, ring_wall, from_box, SHOPS, SHOP_H, tiled = tools; lv = max(1, int(float(t.get("building:levels", 2)))); body, trim = rgb(t.get("building:colour"), (206, 202, 192)), rgb(t.get("facade:trim"), (226, 226, 222)); kind = t["facade"]; shop = t.get("shop:front", "shutter"); rows = ROWS
    d, D = d, d * L[:, None]  # unit direction, and the whole wall
    top = base + (LOW + (lv - 1) * UP if lv > 1 else LOW + 1.0)
    home = lv < 3 and shop == "none" and kind in ("windows", "blank") and not t.get("sign") and str(number) not in shopfront.survey() and P.area < 900
    if home: kind = "windows"  # a house noted as bare wall was hidden behind its front wall, which street.fences builds
    elif kind == "panel" and lv < 3 and shop == "none" and not t.get("sign"): kind = "windows"  # a modern house with a flat roof, not a shop under cladding
    if home: k = cell("plain", body); home = tiled(B, P, base + LOW + (lv - 1) * UP, rng, far, (f"surveyed_{k // (2 * rows)}", np.array([[k % 2 / 2 + .2, (k % (2 * rows) // 2 + .5) / rows]])))
    if home: top = base + LOW + (lv - 1) * UP

    def recess(a, b, lo, hi, u0, u1, v0, v1, nn, name, hole, hide):
        """The same wall with its windows set back 18 cm: a frame of wall, the four sides of the opening, and the glass."""
        l, g, t_, m_ = hole; bays = np.maximum(1, np.round((u1 - u0) * 8)).astype(int); i = np.repeat(np.arange(len(a)), bays); j = np.concatenate([np.arange(q) for q in bays]); K = bays[i]; s, f, q, o = a[i], (b - a)[i], nn[i], nn[i][:, [0, 2]] * -.18; us, ue = u0, u1[i]; key = (name, "VIS", 1, hide)
        P = lambda x, back=False: s + f * ((j + x / 256) / K)[:, None] + (o if back else 0); U = lambda x: us + (ue - us) * (j + x / 256) / K; Y = lambda z: hi - (hi - lo) * z / 256; V = lambda z: v1 + (v0 - v1) * z / 256; uv = lambda x, z: np.c_[U(x), np.full(len(i), V(z))]
        def quad(x0, z0, x1, z1, back=False): B.add(key, at(P(x0, back), Y(z1)), at(P(x1, back), Y(z1)), at(P(x1, back), Y(z0)), at(P(x0, back), Y(z0)), [uv(x0, z1), uv(x1, z1), uv(x1, z0), uv(x0, z0)], q)
        quad(0, 0, 256, t_); quad(0, m_, 256, 256); quad(0, t_, l, m_); quad(g, t_, 256, m_); quad(l, t_, g, m_, True); along_ = np.c_[f[:, 0], np.zeros(len(f)), f[:, 1]]; along_ /= np.linalg.norm(along_, axis=1)[:, None]; e = 2
        for x, sg in ((l, 1), (g, -1)): B.add(key, at(P(x), Y(m_)), at(P(x, True), Y(m_)), at(P(x, True), Y(t_)), at(P(x), Y(t_)), [uv(x - sg * e, m_), uv(x - sg * e, m_), uv(x - sg * e, t_), uv(x - sg * e, t_)], along_ * sg)
        for z, sg in ((t_, -1.0), (m_, 1.0)): B.add(key, at(P(l), Y(z)), at(P(g), Y(z)), at(P(g, True), Y(z)), at(P(l, True), Y(z)), [uv(l, z + sg * e), uv(g, z + sg * e), uv(g, z + sg * e), uv(l, z + sg * e)], np.tile([0, sg, 0], (len(i), 1)))
        pick = (rng.random(len(i)) < .13) & (not t.get("sign") or lo > base + LOW + 1)  # air conditioners under some windows, not where the shop sign hangs
        for c, d_, n_ in zip((P(128) - o * .9)[pick], along_[pick], q[pick]): from_box(B, c, d_[[0, 2]], .38, .26, Y(m_) - .62, Y(m_) - .12, 130, "ac")

    def side(which, k, lo, hi, per, hole=None):
        if not which.any() or hi <= lo: return
        inset = 24 if list(_cells)[k][1] == "plain" else 3  # px; seen from far away, the colour of the next cell creeps in
        name = f"surveyed_{k // (2 * rows)}"; k %= 2 * rows; u0 = k % 2 / 2; e = inset / 2048; v0, v1 = (k // 2 + 1) / rows - inset / (rows * 256), k // 2 / rows + inset / (rows * 256); i = np.flatnonzero(which); c = np.maximum(1, np.round(L[i] / WIDE)).astype(int); r = np.repeat(i, c); j = np.concatenate([np.arange(q) for q in c]); q = np.repeat(c, c); a, b = A[r] + D[r] * (j / q)[:, None], A[r] + D[r] * ((j + 1) / q)[:, None]; part = np.minimum(1, L[r] / q / WIDE) if L.max() < WIDE else np.ones(len(r)); part = np.clip(np.maximum(np.round(L[r] / q / 3), 1) / 4, .25, 1)
        for f in range(max(1, int(round((hi - lo) / per)))): 
            s = (hi - lo) / max(1, int(round((hi - lo) / per))); wall(B, (name, pre, 0 if hole else 1, hide), a, b, lo + f * s, lo + (f + 1) * s, u0 + e, u0 + part / 2 - e, v0, v1, n[r])
            if hole: recess(a, b, lo + f * s, lo + (f + 1) * s, u0, u0 + part / 2, v0, v1, n[r], name, hole, hide)

    spec = shopfront.survey().get(str(number)); drawn = shopfront.faces(spec, d, L, n, number) if spec else {}
    if spec: top = base + spec.get("top", top - base); high = base + max((w["h"] for w in spec["walls"] if not w.get("part")), default=0); top = high if 0 < top - high <= .5 else top; lv = max(lv, int((top - base) / 3)); t = {k: v for k, v in t.items() if k not in ("sign", "awning")}; shop = spec.get("rest", "none"); kind = kind if top - base > 12 else "blank"; toward = toward | np.isin(np.arange(len(L)), list(drawn))
    for i, w in list(drawn.items()):
        if w.get("part") or w["h"] < 2.5 or shop not in ("none", "shutter") or L[i] < 3: continue
        for j in np.flatnonzero(toward & (L > 5) & (L < 40) & (np.abs(n[:, [0, 2]] @ n[i][[0, 2]]) < .5)): drawn.setdefault(int(j), shopfront.around(w, L[i], L[j], shop))  # round the corner
    for i, w in drawn.items():
        one = np.arange(len(L)) == i
        try: shopfront.build(B, {**w, "h": min(w["h"], top - base)}, A[i], C[i], n[i][[0, 2]], base, hide, number + i)
        except AssertionError as e: print(f"missing front of {number}, left plain: {str(e)[:150]}"); side(one, cell("plain", body), base, base + w["h"], UP)
        if w.get("part"): continue
        wall(B, ("slab", pre, 0, hide), A[one], C[one], base, base + w["h"], 0, 1, 1, 0, n[one])
        if top - base > w["h"] + .5: side(one, cell(t["facade"], body, trim), base + w["h"], top, UP, HOLES.get(t["facade"]))
    rear = quiet(max(spec["walls"], key=lambda w: w["h"] * w.get("len", 8))["paint"]) if spec and max(w["h"] for w in spec["walls"]) > .5 * (top - base) else None; rear = tuple(int(rear[i:i + 2], 16) for i in (1, 3, 5)) if rear else body  # walls no photo shows: a calm shade of the front, unless only the shop under a tower was drawn
    back = ~toward; toward = toward & ~np.isin(np.arange(len(L)), [i for i, w in drawn.items() if not w.get("part")]); plain = cell("plain", rear); wall(B, ("slab", pre, 1, hide), A, C, y0, base + .02, 0, L / 4, 1, .8, n)
    look = np.degrees(np.arctan2(n[:, 0], -n[:, 2])); bare = np.zeros(len(L), bool)
    for v in str(t.get("facade:bare", "")).split(): bare |= np.abs((look - float(v) + 180) % 360 - 180) < 25
    bare &= ~np.isin(np.arange(len(L)), list(drawn)); back &= ~bare; toward &= ~bare; side(bare, cell("plain", body), base, top, UP)
    for i in np.flatnonzero(bare & (L > 4)):  # end wall without windows, its edges in the colour of the frames where that is light
        if min(rgb(t.get("facade:trim"), (0, 0, 0))) > 190: [from_box(B, c, D[i] / np.hypot(*D[i]), .28, .07, base, top, far, "ac") for c in (A[i] + D[i] / L[i] * .28, C[i] - D[i] / L[i] * .28)]
    side(back, cell(kind if lv > 3 and kind != "panel" else "windows" if lv > 3 else "blank", rear, trim), base, top, UP)  # tall buildings have windows on every side
    open_ = toward & (L > 2.5) if shop != "none" else np.zeros(len(L), bool)
    if open_.any():
        w = np.flatnonzero(open_); k = np.maximum(1, np.round(L[w] / 6)).astype(int); i = np.repeat(w, k); j = np.concatenate([np.arange(v) for v in k]); K = np.repeat(k, k); c = {"glass": 27, "shutter": 24, "open": 28}[shop] + rng.integers(0, 2, len(i)); u, v = c % SHOPS[0] / SHOPS[0], c // SHOPS[0] / SHOPS[1]; e = 1.5 / 4096;
        wall(B, ("shops", pre, 1, hide), A[i] + D[i] * (j / K)[:, None], A[i] + D[i] * ((j + 1) / K)[:, None], base, base + LOW, u + 1 / SHOPS[0] - e, u + e, v + 1 / SHOPS[1] - e, v + .28 / SHOPS[1], n[i])
    side(toward & ~open_, plain if shop != "none" else cell(kind, body, trim), base, base + LOW, LOW); side(toward, cell(kind if lv > 1 or kind == "panel" else "plain", body, trim), base + LOW, top, UP, HOLES.get(kind) if lv > 1 else None)  # the metre above a single storey is too low for windows
    sign = None
    for i in np.flatnonzero(toward & (L > 2.5)):
        out = n[i][[0, 2]]; mid = (A[i] + C[i]) / 2
        if open_[i] and lv > 1: from_box(B, mid + out * .5, d[i], L[i] / 2, .5, base + LOW - .12, base + LOW + .08, 250, "slab")  # slab over the footway
        a = rgb(t.get("awning"), None)
        if a and open_[i]:
            k = cell("plain", a); name = f"surveyed_{k // (2 * rows)}"; k %= 2 * rows; u = k % 2 / 2 + .2; v = (k // 2 + .5) / rows; p, q = A[i] + out * .03, C[i] + out * .03; nn = np.array([[out[0] * .5, .86, out[1] * .5]]); uv = [np.array([[u + x, v]]) for x in (0, .05, .05, 0)]; y = base + 3.2; f = lambda s, h: np.array([[s[0], h, s[1]]])
            B.add((name, "VIS", 1, 300), f(p + out * 1.5, y - .75), f(q + out * 1.5, y - .75), f(q, y), f(p, y), uv, nn); B.add((name, "VIS", 1, 300), f(q + out * 1.5, y - .78), f(p + out * 1.5, y - .78), f(p, y - .03), f(q, y - .03), uv, -nn)
            B.add((name, "VIS", 1, 300), f(p + out * 1.5, y - 1.0), f(q + out * 1.5, y - 1.0), f(q + out * 1.5, y - .75), f(p + out * 1.5, y - .75), uv, np.array([[out[0], 0, out[1]]]))
        if t.get("sign") and (sign is None or L[i] > sign[1]): sign = (i, L[i])
    if not spec and not home: side(np.ones(len(L), bool), plain, top, top + .7, .7); wall(B, ("slab", "VIS", 1, min(far, 700)), C - n[:, [0, 2]] * .15, A - n[:, [0, 2]] * .15, top, top + .7, 0, L / 4, .2, 0, -n)  # parapet in the colour of the wall; a drawn wall includes its own
    if not home: cap(m, ("slab", "VIS", 1, far), shapely.get_coordinates(P.exterior)[:-1], top + .02)
    if sign:
        i, w = sign; out = n[i][[0, 2]]; w = min(w * .86, 11.0); sign = (t["sign"], rgb(t.get("sign:back"), (60, 60, 64)), rgb(t.get("sign:colour"), (255, 255, 255)), (A[i] + C[i]) / 2, -d[i], out, base + LOW + .12, w, None)
    return top - base, sign
