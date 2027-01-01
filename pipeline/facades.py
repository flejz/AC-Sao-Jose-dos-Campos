"""Painted texture sheets for buildings, shop fronts, front walls, signs and road wear. Everything is drawn here; no photos are used.

Run directly to save the sheets for a look: python pipeline/facades.py OUT_DIR
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from textures import noise, png

FONTS = [Path("C:/Windows/Fonts/arialbd.ttf"), Path("C:/Windows/Fonts/ariblk.ttf"), Path("C:/Windows/Fonts/georgiab.ttf"), Path("C:/Windows/Fonts/impact.ttf")]
_fonts = {}

STOREY = 3.0      # metres of wall in one row of "walls"
WALL_U = 24.0     # metres across the "walls" sheet
WALL_ROWS = 16    # 0-9 homes, 10-15 low commercial buildings
BAY = 4.0         # metres of wall in one column of "towers"
TOWERS = 8        # tower styles; each owns two columns, a window bay and a balcony bay
SHOPS = (8, 4)    # columns and rows of "shops", each 6 m wide and 3.6 m tall
FENCES = (8, 4)   # columns and rows of "fences", each 6 m wide and 2.5 m tall


def font(size, face=0):
    if (size, face) not in _fonts:
        path = FONTS[face] if FONTS[face].exists() else FONTS[0]
        _fonts[size, face] = ImageFont.truetype(str(path), size) if path.exists() else ImageFont.load_default(size)
    return _fonts[size, face]


def shade(c, f):
    return tuple(int(max(0, min(255, v * f))) for v in c)


def write(d, box, text, fill, face=0, pad=.12):
    """Largest text that fits a box, centred."""
    x0, y0, x1, y1 = box; w, h = (x1 - x0) * (1 - pad), (y1 - y0) * (1 - 2 * pad)
    size = max(8, int(h * 1.15)); a = d.textbbox((0, 0), text, font(size, face)); size = max(7, int(size * min(1, w / max(a[2] - a[0], 1), h / max(a[3] - a[1], 1))))
    a = d.textbbox((0, 0), text, font(size, face))
    d.text(((x0 + x1 - a[0] - a[2]) / 2, (y0 + y1 - a[1] - a[3]) / 2), text, fill, font(size, face))


def worn(img, seed, amount=1.0, streaks=True):
    """Uneven paint and dirt running down, so that flat colours do not look like plastic."""
    a = np.asarray(img.convert("RGB"), float); h, w = a.shape[:2]; n = 512
    g = noise(n, [(1.5, 3), (8, 4), (60, 4)], seed) * amount
    if streaks:
        g += np.repeat(noise(n, [(3, 5)], seed + 1)[:1], n, 0) * np.linspace(.2, 1, n)[:, None] * amount
    g = np.tile(g, (h // n + 1, w // n + 1))[:h, :w]
    return Image.fromarray(np.clip(a + g[..., None], 0, 255).astype("u1"))


def window(d, x, y, w, h, rng, glass=(52, 66, 78), frame=(222, 222, 216), panes=2, grille=False, curtain=.35):
    d.rectangle((x - 3, y - 3, x + w + 3, y + h + 4), fill=shade(frame, .82)); d.rectangle((x, y, x + w, y + h), fill=shade(glass, rng.uniform(.75, 1.25)))
    if rng.random() < curtain:
        d.rectangle((x, y, x + w * rng.uniform(.3, 1), y + h), fill=shade((196, 188, 172), rng.uniform(.65, .95)))
    d.polygon([(x, y), (x + w * .35, y), (x, y + h * .6)], fill=shade(glass, 1.6))
    for k in range(panes + 1):
        q = x + w * k / panes; d.line((q, y, q, y + h), fill=frame, width=3)
    d.line((x, y, x + w, y), fill=shade(frame, .5), width=3); d.rectangle((x - 5, y + h + 2, x + w + 5, y + h + 7), fill=shade(frame, .95))
    if grille:
        for q in np.arange(x + 7, x + w, 9): d.line((q, y, q, y + h), fill=(235, 235, 232), width=2)


HOMES = [(232, 226, 210), (222, 196, 142), (198, 212, 206), (226, 172, 126), (240, 238, 232), (204, 188, 164), (214, 158, 138), (182, 200, 214), (236, 214, 150), (190, 184, 174)]
LOWS = [(236, 236, 232), (206, 200, 188), (176, 62, 48), (232, 206, 120), (150, 166, 176), (222, 222, 216)]


def walls():
    img = Image.new("RGB", (2048, WALL_ROWS * 256)); d = ImageDraw.Draw(img); px = 2048 / WALL_U
    for r, c in enumerate(HOMES + LOWS):
        rng = np.random.default_rng(100 + r); y = r * 256
        d.rectangle((0, y, 2048, y + 255), fill=c)
        if r < 10:
            x = rng.uniform(40, 90)
            while x < 1900:
                kind = rng.random(); w = rng.choice([1.2, 1.5, 2.0]) * px
                if kind < .62: window(d, x, y + 74, w, 98, rng, frame=(236, 236, 232) if r % 3 else (120, 84, 58), grille=r % 2 == 0)
                elif kind < .8: window(d, x, y + 62, .7 * px, 52, rng, panes=1)
                x += w + rng.uniform(1.4, 3.0) * px
        else:
            glass = (58, 78, 96)
            if r in (10, 14):
                for x in range(0, 2048, 128): window(d, x + 8, y + 70, 112, 110, rng, glass, (90, 94, 98), 2, curtain=.15)
            else:
                for x in range(20, 2048, 256): window(d, x + 20, y + 76, 170, 100, rng, glass, panes=3, curtain=.2)
        d.rectangle((0, y, 2048, y + 7), fill=shade(c, .72)); d.rectangle((0, y + 8, 2048, y + 12), fill=shade(c, 1.08)); d.rectangle((0, y + 249, 2048, y + 255), fill=shade(c, .88))
    return worn(img, 31)


# wall, trim, glass of each tower style, after the towers along the avenues of the city
STYLES = [((238, 238, 234), (150, 156, 162), (62, 78, 92)), ((228, 218, 192), (196, 168, 120), (70, 80, 84)), ((240, 240, 238), (58, 92, 140), (60, 84, 108)), ((222, 190, 120), (240, 238, 230), (66, 74, 80)),
          ((214, 210, 202), (124, 74, 60), (58, 66, 72)), ((236, 236, 232), (96, 134, 112), (64, 84, 84)), ((176, 192, 204), (240, 240, 240), (60, 88, 112)), ((70, 98, 122), (54, 74, 92), (74, 108, 136))]


def towers():
    n = 256; img = Image.new("RGB", (TOWERS * 2 * n, 4 * n)); d = ImageDraw.Draw(img); s = 256 / STOREY
    for k, (wall, trim, glass) in enumerate(STYLES):
        rng = np.random.default_rng(200 + k)
        for f in range(4):
            y = f * n; a, b = 2 * k * n, (2 * k + 1) * n
            d.rectangle((a, y, b + n - 1, y + n - 1), fill=wall)
            if k == 7:  # curtain wall
                for x in range(a, b + n, 64):
                    d.rectangle((x + 2, y + 3, x + 61, y + 176), fill=shade(glass, rng.uniform(.72, 1.02))); d.rectangle((x + 2, y + 180, x + 61, y + n - 2), fill=shade(trim, rng.uniform(.95, 1.05)))  # skin.facade takes only dark blue for glass
                continue
            window(d, a + 34, y + 66, 1.45 * s * .75, 100, rng, glass, (226, 228, 228)); window(d, a + 176, y + 66, 44, 56, rng, glass, (226, 228, 228), 1)
            d.rectangle((a, y, a + 9, y + n), fill=trim if k in (1, 3, 4) else shade(wall, .93))
            d.rectangle((b + 10, y + 10, b + n - 12, y + n - 1), fill=shade(wall, .5)); window(d, b + 34, y + 44, n - 72, 152, rng, glass, (210, 212, 212), 4)  # deep balcony
            d.rectangle((b + 6, y + 150, b + n - 7, y + 226), fill=shade(trim, .98) if k % 2 else (150, 172, 178)); d.rectangle((b + 6, y + 146, b + n - 7, y + 152), fill=(232, 232, 228)); d.rectangle((b + 2, y + 226, b + n - 3, y + 250), fill=shade(wall, 1.03))
            d.line((b + 10, y + 12, b + n - 12, y + 12), fill=shade(wall, .35), width=6)
            d.rectangle((a, y + 250, b + n - 1, y + 255), fill=shade(wall, .84))
    return worn(img, 41, .7)


SHOP = [("PADARIA", (196, 48, 38), (255, 236, 180)), ("FARMÁCIA", (240, 240, 240), (200, 30, 40)), ("MERCADINHO", (246, 196, 40), (190, 30, 30)), ("AUTO PEÇAS", (28, 60, 130), (255, 255, 255)), ("SALÃO DE BELEZA", (214, 96, 150), (255, 255, 255)), ("PET SHOP", (48, 150, 96), (255, 255, 255)), ("LANCHES", (220, 60, 30), (255, 230, 60)), ("MÓVEIS", (90, 56, 36), (246, 226, 190)),
        ("PIZZARIA", (40, 110, 60), (255, 255, 255)), ("AÇOUGUE", (186, 30, 36), (255, 255, 255)), ("CELULARES", (34, 34, 40), (90, 210, 250)), ("ÓTICA", (240, 240, 240), (30, 80, 160)), ("MATERIAIS", (242, 130, 30), (255, 255, 255)), ("IMOBILIÁRIA", (20, 70, 90), (255, 255, 255)), ("BAR", (246, 206, 50), (30, 30, 30)), ("MODAS", (30, 30, 34), (240, 220, 190)),
        ("PAPELARIA", (40, 100, 180), (255, 240, 90)), ("ACADEMIA", (24, 24, 28), (240, 70, 40)), ("DENTISTA", (230, 244, 248), (30, 130, 160)), ("CAFÉ", (74, 48, 34), (250, 236, 210)), ("PNEUS", (30, 30, 30), (250, 200, 30)), ("SORVETES", (120, 200, 230), (255, 255, 255)), ("CALÇADOS", (170, 36, 60), (255, 255, 255)), ("LAVANDERIA", (70, 170, 210), (255, 255, 255))]


def shops():
    """24 lettered shop fronts, then shutters, garages, glass entrances and plain bays."""
    n = 512; img = Image.new("RGB", (SHOPS[0] * n, SHOPS[1] * n)); d = ImageDraw.Draw(img)
    for k in range(SHOPS[0] * SHOPS[1]):
        rng = np.random.default_rng(300 + k); x, y = k % SHOPS[0] * n, k // SHOPS[0] * n; wall = LOWS[k % 6] if k % 4 else HOMES[k % 10]
        d.rectangle((x, y, x + n - 1, y + n - 1), fill=wall)
        if k < 24:
            name, back, ink = SHOP[k]
            d.rectangle((x + 8, y + 14, x + n - 9, y + 132), fill=back); write(d, (x + 20, y + 20, x + n - 20, y + 126), name, ink, k % 4)
            d.rectangle((x + 8, y + 132, x + n - 9, y + 142), fill=shade(back, .5)); top = y + 146
            for i in range(3):
                a, b = x + 14 + i * 162, x + 168 + i * 162
                if rng.random() < .25:
                    d.rectangle((a, top, b, y + n - 8), fill=(150, 152, 152)); [d.line((a, q, b, q), fill=(116, 118, 118), width=3) for q in range(top, y + n - 8, 12)]
                else:
                    d.rectangle((a, top, b, y + n - 8), fill=shade((46, 52, 56), rng.uniform(.7, 1.2)))
                    for z in range(top + 120, y + n - 40, 74):  # shelves with goods, dim behind the glass
                        q = a + 10; d.rectangle((a + 6, z, b - 6, z + 3), fill=(92, 94, 92))
                        while q < b - 22: g = int(rng.uniform(8, 20)); d.rectangle((q, z - int(rng.uniform(16, 46)), q + g, z - 1), fill=shade(((112, 96, 80), (84, 96, 104), (108, 104, 92))[int(rng.integers(3))], rng.uniform(.6, 1.05))); q += g + int(rng.uniform(2, 9))
                    d.rectangle((a, top, b, top + 26), fill=(214, 212, 190)); d.polygon([(a, top), (a + 60, top), (a, y + n - 60)], fill=(92, 104, 112))
                d.rectangle((a - 5, top, a + 1, y + n), fill=(196, 198, 198))
        elif k < 27:
            for a in (x + 24, x + 268):
                d.rectangle((a, y + 110, a + 220, y + n - 1), fill=(168, 170, 168)); [d.line((a, q, a + 220, q), fill=(126, 128, 128), width=3) for q in range(y + 110, y + n, 13)]
        elif k < 30:
            d.rectangle((x + 10, y + 60, x + n - 10, y + n - 8), fill=(60, 84, 100))
            for q in range(x + 10, x + n, 98): d.line((q, y + 60, q, y + n), fill=(198, 202, 204), width=6)
            d.line((x + 10, y + 180, x + n - 10, y + 180), fill=(198, 202, 204), width=6)
        else:
            window(d, x + 60, y + 170, 150, 130, rng); window(d, x + 300, y + 170, 150, 130, rng)
        d.rectangle((x, y + n - 34, x + n - 1, y + n - 1), fill=shade(wall, .55)) if k > 29 else None
    return worn(img, 51, .8)


PAINT = [(238, 236, 228), (222, 206, 170), (196, 190, 180), (228, 186, 140), (178, 196, 190), (206, 160, 140), (232, 220, 172), (170, 168, 162)]  # front walls


def fences():
    """Front walls, gates, railings and hedges. The railings are cut out, so this sheet has transparency."""
    w, h = 512, 256; img = Image.new("RGBA", (FENCES[0] * w, FENCES[1] * h), (0, 0, 0, 0)); d = ImageDraw.Draw(img); full = Image.new("L", img.size, 0); fd = ImageDraw.Draw(full)
    for k in range(FENCES[0] * FENCES[1]):
        rng = np.random.default_rng(400 + k); x, y = k % FENCES[0] * w, k // FENCES[0] * h; c = PAINT[k % 8]; row = k // FENCES[0]
        if row == 0:  # rendered wall, some with tiles on top
            top = 26 if k % 2 else 10; d.rectangle((x, y + top, x + w - 1, y + h - 1), fill=c)
            d.rectangle((x, y + top, x + w - 1, y + top + 12), fill=(170, 92, 62) if k % 2 else shade(c, .75)); d.rectangle((x, y + h - 30, x + w - 1, y + h - 1), fill=shade(c, .7))
        elif row == 1:  # low wall with railing
            bar = [(240, 240, 238), (46, 62, 50), (40, 40, 42), (226, 228, 228)][k % 4]; low = 70 + 30 * (k % 2)
            for q in range(x + 5, x + w, 14): d.rectangle((q, y + 18, q + 4, y + h - low), fill=bar)
            for z in (30, h - low - 14): d.rectangle((x, y + z, x + w - 1, y + z + 7), fill=bar)
            d.rectangle((x, y + h - low, x + w - 1, y + h - 1), fill=c); d.rectangle((x, y + 8, x + 26, y + h - 1), fill=c); d.rectangle((x, y + h - low, x + w - 1, y + h - low + 8), fill=shade(c, .8))
        elif row == 2:  # car gate and small door, eight kinds seen in the streets of the city
            kind = ("ribs", "ribs", "slats", "bars", "bars", "slats", "panels", "ribs")[k % 8]; g = [(232, 233, 230), (120, 124, 126), (112, 72, 46), (44, 46, 50), (230, 231, 230), (74, 78, 84), (224, 222, 214), (122, 40, 36)][k % 8]
            gates = [(x + 34, x + 372), (x + 412, x + 482)]; top = y + 22
            for q0, q1 in ((x, gates[0][0]), (gates[0][1], gates[1][0]), (gates[1][1], x + w)): d.rectangle((q0, y + 8, q1 - 1, y + h - 1), fill=c); d.rectangle((q0 - 2, y + 4, q1 + 1, y + 14), fill=shade(c, .78)); d.line((q1 - 2, y + 14, q1 - 2, y + h), fill=shade(c, .7), width=3)
            for q0, q1 in gates:
                if kind == "bars":
                    for q in range(q0, q1, 11): d.rectangle((q, top - (6 if q // 11 % 2 else 0), q + 4, y + h - 8), fill=g)
                    for z in (top + 10, y + h // 2, y + h // 2 + 16, y + h - 16): d.rectangle((q0, z, q1, z + 6), fill=g)
                    continue
                d.rectangle((q0, top, q1, y + h - 5), fill=g)
                if kind == "ribs":
                    for q in range(q0, q1, 13): d.line((q, top, q, y + h - 5), fill=shade(g, .74), width=3); d.line((q + 4, top, q + 4, y + h - 5), fill=shade(g, 1.1), width=2)
                elif kind == "slats":
                    for z in range(top, y + h - 8, 17): d.rectangle((q0, z, q1, z + 3), fill=shade(g, .45)); d.line((q0, z + 5, q1, z + 5), fill=shade(g, 1.18), width=2)
                else:
                    n_ = max(1, round((q1 - q0) / 84)); m_ = (q1 - q0) / n_
                    for a_ in range(n_):
                        for b_ in range(3): r = (q0 + a_ * m_ + 9, top + 8 + b_ * 72, q0 + (a_ + 1) * m_ - 9, top + 68 + b_ * 72); d.rectangle(r, fill=shade(g, .93), outline=shade(g, .7), width=3); d.line((r[0], r[3], r[2], r[3]), fill=shade(g, 1.08), width=3)
                for r in ((q0, top, q1, top + 6), (q0, y + h - 12, q1, y + h - 5), (q0, top, q0 + 6, y + h - 5), (q1 - 6, top, q1, y + h - 5)): d.rectangle(r, fill=shade(g, .84))
                d.line((q0, top - 1, q1, top - 1), fill=(40, 40, 40), width=2)
            d.rectangle((x + 380, y + 84, x + 402, y + 98), fill=(58, 84, 140)); d.rectangle((x + 386, y + 122, x + 397, y + 142), fill=(40, 42, 44)); d.rectangle((gates[1][0] + 10, y + 136, gates[1][0] + 15, y + 158), fill=(200, 198, 190))  # number plate, bell and handle
        elif k % 8 == 1:  # dark steel mesh that stands on the divider of the motorway
            for z in range(y, y + h, 7): d.rectangle((x, z, x + w - 1, z + 4), fill=(52, 56, 58))
            for q in range(x, x + w, 256): d.rectangle((q, y, q + 9, y + h - 1), fill=(74, 78, 80))
        elif k % 8 == 0:  # hedge
            for _ in range(2600):
                q, z, s = rng.uniform(x, x + w - 12), y + 12 + rng.uniform(0, h - 22), rng.uniform(5, 12); d.ellipse((q, z, q + s, z + s), fill=shade((66, 98, 40), rng.uniform(.5, 1.3)))
            d.rectangle((x, y + 40, x + 3, y + h - 1), fill=(50, 76, 32))
        elif k % 8 < 4:  # brick
            d.rectangle((x, y + 12, x + w - 1, y + h - 1), fill=(160, 90, 62))
            for r, z in enumerate(range(y + 12, y + h, 9)):
                d.line((x, z, x + w, z), fill=(190, 172, 150), width=2); [d.line((q, z, q, z + 9), fill=(190, 172, 150), width=2) for q in range(x + r % 2 * 13, x + w, 26)]
        elif k % 8 < 6:  # condominium: tall railing on a kerb
            bar = (232, 234, 234) if k % 2 else (44, 74, 56)
            for q in range(x + 4, x + w, 12): d.rectangle((q, y + 6, q + 3, y + h - 28), fill=bar)
            for z in (22, h - 50): d.rectangle((x, y + z, x + w - 1, y + z + 6), fill=bar)
            d.rectangle((x, y + h - 28, x + w - 1, y + h - 1), fill=(186, 184, 178)); d.rectangle((x, y, x + 12, y + h - 1), fill=bar)
        else:  # bare blocks and a grey hoarding
            d.rectangle((x, y + 14, x + w - 1, y + h - 1), fill=(158, 154, 148) if k % 2 else (186, 190, 192))
            for r, z in enumerate(range(y + 14, y + h, 20)): d.line((x, z, x + w, z), fill=(136, 132, 126), width=2) if k % 2 else None
            for q in range(x, x + w, 40): d.line((q, y + 14, q, y + h), fill=(140, 138, 134), width=2)
    a = np.asarray(img).copy(); rgb = np.asarray(worn(img, 61, 1.3)).copy()
    # colour under the holes, so that the cut edges do not turn black
    hole = a[..., 3] == 0; rgb[hole] = (150, 150, 146)
    return np.dstack([rgb, a[..., 3]])


def sign_sheet(items, cols, cell):
    """Lettering sheet. items: (text, background, ink, style), style 'plate', 'green' or 'board'. Returns the image and each item's uv box."""
    w, h = cell; rows = int(np.ceil(max(1, len(items)) / cols)); H = 2 ** int(np.ceil(np.log2(rows * h))); W = cols * w
    img = Image.new("RGB", (W, H), (200, 200, 200)); d = ImageDraw.Draw(img); uv = []
    for k, (text, back, ink, style) in enumerate(items):
        x, y = k % cols * w, k // cols * h
        d.rectangle((x, y, x + w - 1, y + h - 1), fill=back)
        if style != "board": d.rounded_rectangle((x + 3, y + 3, x + w - 4, y + h - 4), 8, outline=ink, width=2)
        lines = text.split("\n")
        for i, t in enumerate(lines): write(d, (x + 8, y + 5 + i * (h - 10) / len(lines), x + w - 8, y + 5 + (i + 1) * (h - 10) / len(lines)), t, ink, 0, .08)
        uv.append(((x + 1) / W, (y + 1) / H, (x + w - 1) / W, (y + h - 1) / H))
    return img, uv


def wear():
    """Tyre tracks, oil, cracks and repair patches: one lane wide (3.5 m) and 28 m long."""
    w, h = 256, 2048; rng = np.random.default_rng(71); x = np.linspace(0, 1, w)[None]; g = noise(512, [(1.5, 1), (5, 1)], 72); g = np.tile(g, (4, 1))[:h, :w]
    a = 40 * np.exp(-((x - .5) / .09) ** 2) + 26 * (np.exp(-((x - .23) / .07) ** 2) + np.exp(-((x - .77) / .07) ** 2)) + g * 7
    img = Image.fromarray(np.clip(a, 0, 90).astype("u1")); d = ImageDraw.Draw(img)
    for _ in range(4):
        q, z = rng.uniform(0, w * .5), rng.uniform(0, h - 420); d.rectangle((q, z, q + rng.uniform(70, 150), z + rng.uniform(90, 400)), fill=int(rng.uniform(70, 112)))
    for _ in range(16):
        q, z = rng.uniform(0, w), rng.uniform(0, h); path = [(q, z)]
        for _ in range(int(rng.uniform(8, 40))): q += rng.normal(0, 6); z += rng.uniform(4, 18); path.append((q, z))
        d.line(path, fill=int(rng.uniform(110, 170)), width=2)
    fade = np.clip(np.minimum(x, 1 - x) / .06, 0, 1); a = np.asarray(img, float) * fade
    return np.dstack([np.full((h, w), 34.0)] * 2 + [np.full((h, w), 36.0), a])


def arrows():
    """Lane arrows: ahead, left, right, ahead or left, ahead or right. Each cell is 1.6 m by 5 m."""
    w, h = 128, 512; img = Image.new("L", (8 * w, h), 0); d = ImageDraw.Draw(img)
    for k in range(5):
        x = k * w; c = x + 64; d.rectangle((c - 8, 170, c + 8, h - 10), fill=255)
        if k in (0, 3, 4): d.rectangle((c - 8, 100, c + 8, 200), fill=255); d.polygon([(c, 8), (c - 34, 140), (c + 34, 140)], fill=255)
        for s in ((-1,) if k in (1, 3) else (1,) if k in (2, 4) else ()):
            d.polygon([(c, 300), (c, 260), (c + s * 30, 205), (c + s * 30, 245)], fill=255); d.polygon([(c + s * 60, 185), (c + s * 24, 160), (c + s * 24, 290)], fill=255)
    a = np.asarray(img, float); return np.dstack([np.full(a.shape, 228.0)] * 3 + [a])


def wires():
    """Side view of the cables between two poles: three thin ones above, a thick telephone bundle below. 3 m tall."""
    a = np.zeros((256, 64)); a[[6, 7, 26, 27, 46, 47]] = 170; a[128:131] = 210; a[196:206] = 235; a[214:219] = 220; a[228:231] = 190
    return np.dstack([np.full(a.shape, 26.0)] * 3 + [a])


def palm(n=512):
    img = Image.new("RGBA", (n, n), (70, 92, 44, 0)); d = ImageDraw.Draw(img); rng = np.random.default_rng(81); cx, cy = n // 2, int(n * .3)
    d.polygon([(cx - 9, n), (cx + 9, n), (cx + 5, cy), (cx - 5, cy)], fill=(150, 140, 124, 255))
    for z in range(cy, n, 12): d.line((cx - 9, z, cx + 9, z), fill=(118, 108, 94, 255), width=2)
    for a in np.linspace(-.35, np.pi + .35, 17):
        L = rng.uniform(.33, .44) * n; px, py = cx, cy; c = shade((78, 108, 46), rng.uniform(.6, 1.25)) + (255,)
        for s in np.linspace(0, 1, 34):
            q, z = cx + np.cos(a) * L * s, cy - np.sin(a) * L * s * .85 + 150 * s ** 2.4; d.line((px, py, q, z), fill=c, width=4); px, py = q, z
            leaf = 44 * np.sin(np.pi * min(1, s + .12)) + 4
            for t in (-1, 1): d.line((q, z, q + np.cos(a) * 14 + t * 5, z + leaf), fill=shade(c[:3], rng.uniform(.75, 1.15)) + (255,), width=3)
    return np.asarray(img)


def lens(c):
    y, x = np.mgrid[-1:1:32j, -1:1:32j]; r = np.hypot(x, y); return np.array(c, float)[None, None] * np.where(r < .92, 1 - .35 * r ** 2, .12)[..., None]


def make():
    from textures import tree
    f, w, a, i, p = fences(), wear(), arrows(), wires(), palm()
    return {"walls.png": png(np.asarray(walls(), float)), "towers.png": png(np.asarray(towers(), float)), "shops.png": png(np.asarray(shops(), float)), "fences.png": png(f[..., :3].astype(float), f[..., 3]), "wear.png": png(w[..., :3], w[..., 3]), "arrows.png": png(a[..., :3], a[..., 3]),
            "wires.png": png(i[..., :3], i[..., 3]), "palm.png": png(p[..., :3].astype(float), p[..., 3]), "ipe.png": tree(23, tint=(196, 92, 142)), "railing.png": png(np.full((16, 16, 3), (30., 74, 58))), "black.png": png(np.full((16, 16, 3), 26.0)), "pole.png": png(np.array([168, 164, 154.])[None, None] + noise(128, [(1, 6), (12, 5)], 91)[..., None]),
            "red.png": png(np.array([150, 62, 50.])[None, None] + noise(128, [(1, 7), (14, 9)], 92)[..., None]), "sig_r.png": png(lens((235, 40, 30))), "sig_y.png": png(lens((245, 180, 30))), "sig_g.png": png(lens((40, 225, 140))), "paint.png": png(np.full((16, 16, 3), 238.0))}


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    for name, data in make().items(): (out / name).write_bytes(data)
