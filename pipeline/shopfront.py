"""Street walls modelled one by one from photos: signs with their logos, canopies, shutters, windows and doors at their real places.

survey/AREA/fronts.json holds, per building, the walls that were looked at:
  {"655422063": {"photo": "...", "date": "2023-05", "top": 9, "walls": [{"to": 260, "h": 9, "paint": "#e2571e", "items": [...]}]}}
to     compass direction the wall looks to; the longest wall within 40 degrees of it is taken
len    length of the wall in metres, only needed when a longer wall looks the same way
part   [from, to] metres from the left, for a long wall of which only this piece is seen; its items may only stand out
h      metres of the wall that are drawn here; anything above keeps the plain façade of the building
items  painted in this order, each {"k": kind, "at": [left, bottom, right, top]} in metres, seen from the street. Negative numbers count from the right or top edge, null is that edge itself
standing (beside items)  letters on a frame over the roof, see build()
out    how far an item stands out of the wall in metres, negative when it is set back

Every wall is one picture. The same picture is cut along the edges of the items and moved in and out, so depth costs few triangles and no extra material.
"""
import hashlib, inspect, io, json, os, pickle, re
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, zoom

import logos
from facades import shade, worn

ROOT = Path(__file__).resolve().parent.parent
PX, SHEET, GAP = 96, 4096, 8  # pixels a metre, size of a sheet, empty pixels kept around each picture
FONTS = {"bold": "arialbd", "black": "ariblk", "plain": "arial", "italic": "arialbi", "slab": "georgiab", "serif": "timesbd", "script": "segoescb", "round": "trebucbd", "heavy": "impact", "wide": "verdanab", "slant": "seguibli", "narrow": "framd"}
KEPT = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")) / "build/kept/fronts"; CODE = "".join((Path(__file__).parent / f"{n}.py").read_text(encoding="utf8") for n in ("facades", "logos"))
ROAD = [None]  # the carriageway of the map being built
_sheets, _shelves, _used = [], [], []  # pictures so far; rows as [sheet, x, y, height]; [height in use, part of town] of every sheet
_last = [None]  # the part of town of the last picture
_block = [None]  # part of town being built, as large as one piece of the model: a sheet used in one piece only is drawn in one go


def rgb(c): return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


REST = "none", "glass", "shutter", "open"  # what the walls nobody drew show at street level


@lru_cache(None)
def survey():
    """The drawn fronts of every area, by building number."""
    F = {k: v for f in sorted(ROOT.glob("survey/*/fronts.json")) for k, v in json.loads(f.read_text(encoding="utf8")).items()}
    bad = {k: v["rest"] for k, v in F.items() if v.get("rest", "none") not in REST}; assert not bad, f"rest must be one of {REST}: {bad}"; return F


@lru_cache(None)
def logo(name, ink=None):
    """A drawn logo or a file of assets/logos, all in one colour when a sign shows it so."""
    i = logos.DRAWN[name]() if name in logos.DRAWN else Image.open(ROOT / "assets" / "logos" / f"{name}.png").convert("RGBA")
    if ink: a = i.getchannel("A"); i = Image.new("RGBA", i.size, rgb(ink)); i.putalpha(a)
    return i


class Packed:
    """A sheet of a part of town that is finished, as a PNG: a tenth of its 64 MB, and there are well over a hundred."""
    def __init__(self, img): b = io.BytesIO(); img.save(b, "png", compress_level=1); self.png, self.height, self.size = b.getvalue(), img.height, img.size
    def open(self): return Image.open(io.BytesIO(self.png)).copy()
    def __array__(self, dtype=None, copy=None): return np.asarray(self.open(), dtype)


def place(img):
    """Put a picture on a sheet; returns the sheet number and its corner. The fourth channel marks glass, which reflects."""
    if img.mode == "RGB": img = img.convert("RGBA"); img.putalpha(0)
    w, h = img.width + 2 * GAP, img.height + 2 * GAP; assert w <= SHEET and h <= SHEET, f"wall picture of {img.size} is too large"
    if _last[0] != _block[0]: _last[0] = _block[0]; _sheets[:] = [Packed(s) if _used[n][1] != _block[0] and not isinstance(s, Packed) else s.open() if _used[n][1] == _block[0] and isinstance(s, Packed) else s for n, s in enumerate(_sheets)]
    fits = [s for s in _shelves if _used[s[0]][1] == _block[0] and s[1] + w <= SHEET and h <= s[3] <= h * 1.35]
    if fits: s = min(fits, key=lambda s: s[3])
    else:
        n = next((n for n, (used, block) in enumerate(_used) if block == _block[0] and used + h <= SHEET), None)
        if n is None: n = len(_sheets); _sheets.append(Image.new("RGBA", (SHEET, 512), (150, 150, 148, 0))); _used.append([0, _block[0]])
        s = [n, 0, _used[n][0], h]; _used[n][0] += h; _shelves.append(s)
        if _used[n][0] > _sheets[n].height: old = _sheets[n]; _sheets[n] = Image.new("RGBA", (SHEET, tall(n)), (150, 150, 148, 0)); _sheets[n].paste(old, (0, 0))
    n, x, y, _ = s; s[1] += w; a = np.pad(np.asarray(img), ((GAP, GAP), (GAP, GAP), (0, 0)), "edge"); _sheets[n].paste(Image.fromarray(a), (x, y))
    return n, x + GAP, y + GAP


def tall(n): return max(512, 2 ** int(np.ceil(np.log2(_used[n][0]))))  # a sheet is only as tall as its pictures need: memory here and on the graphics card


def sheets(): return {f"surveyed_f{n}": s for n, s in enumerate(_sheets)}


def settle(parts):
    """Walls are laid out as if every sheet were square; stretch their places to the real height, once all sheets are full."""
    for key, v in parts.items():
        if key[0].startswith("surveyed_f"): k = np.array([1, SHEET / _sheets[int(key[0][10:])].height]); parts[key] = [(a, n, uv * k, t) for a, n, uv, t in v]


def expand(items, L, H):
    """Items with real corners; rows of windows become single windows. A wall that came out a little smaller than it was surveyed gets everything a little narrower or lower."""
    out = []; fit = [min(1, size / max([size, *(v for e in items for v in e["at"][o::2] if v is not None)])) for o, size in enumerate((L, H))]; assert min(fit) > .85, f"made for a wall of {L / fit[0]:.1f} x {H / fit[1]:.1f} m, but it is {L:.1f} x {H:.1f} m"
    for e in items:
        a = list(e["at"]); full = (0, 0, L, H)
        for i, v in enumerate(a): a[i] = full[i] if v is None else v * fit[i % 2] + (full[i % 2 + 2] if v < 0 else 0)
        assert e["at"][2] != 0 and e["at"][3] != 0, f"{e}: an edge that runs to the end of the wall is None, not 0"
        assert -.01 <= a[0] < a[2] <= L + .01 and -.01 <= a[1] < a[3] <= H + .01, f"{e} does not fit a wall of {L:.1f} x {H:.1f} m: {a}"
        if e["k"] == "windows":  # n across, m up, each w x h
            n, m = e["n"]; w, h = e["size"][0] * fit[0], e["size"][1] * fit[1]; sx, sy = (a[2] - a[0]) / n, (a[3] - a[1]) / m; assert w <= sx and h <= sy, e
            for j in range(m):
                for i in range(n): x, y = a[0] + (i + .5) * sx - w / 2, a[1] + (j + .5) * sy - h / 2; out.append({**e, "k": "glass", "at": [x, y, x + w, y + h], "out": e.get("out", -.16), "seed": j * n + i})
        else: out.append({**e, "at": a})
    return out


def lettering(img, box, text, colour, face="bold", back=None, edge=None, pad=.1, stretch=False):
    """Text as large as fits; several lines with a line break."""
    x0, y0, x1, y1 = box; w, h = x1 - x0, y1 - y0; f = ImageFont.truetype(f"C:/Windows/Fonts/{FONTS[face]}.ttf", 160); d = ImageDraw.Draw(img); s = 10 if edge else 0
    b = d.multiline_textbbox((0, 0), text, f, align="center", spacing=20, stroke_width=s); t = Image.new("RGBA", (int(b[2] - b[0]) + 4, int(b[3] - b[1]) + 4), (0, 0, 0, 0)); ImageDraw.Draw(t).multiline_text((2 - b[0], 2 - b[1]), text, colour, f, align="center", spacing=20, stroke_width=s, stroke_fill=edge)
    put(img, t, box, pad, stretch)


def put(img, t, box, pad=.06, stretch=False):
    x0, y0, x1, y1 = box; w, h = (x1 - x0) * (1 - 2 * pad), (y1 - y0) * (1 - 2 * pad); k = min(w / t.width, h / t.height); size = (int(w), int(h)) if stretch else (int(t.width * k), int(t.height * k))
    if min(size) < 2: return
    t = t.resize(size, Image.LANCZOS); img.paste(t, (int((x0 + x1 - t.width) / 2), int((y0 + y1 - t.height) / 2)), t)


INSIDE = dict(  # what stands behind the glass, by words on the signs of that shop
    shelves=r"livraria|\bsebo\b|papelaria|farma|drog|tecido|armarinho|ferrag|presentes|utilidades|perfum|óptica|[oó]tica|joias|jóias|bijut|eletr[oôó]|m[oó]veis p|m[oó]veis store|celular|brinquedo",
    cars=r"estacion|parking|\bpark\b|lava r|pneus|motos|motors|ve[ií]culos|troca de [oó]leo",
    food=r"lanch|past[eé]l|restaurante|\bcaf[eé]|mcdonald|subway|salgad|padaria|doce|chocol|sorvet|a[cç]a[ií]|\bbar\b|adega|pizza|burg|espet|cachorro|culin[aá]ria|parmegiana|cacau|sabor|delícia|petiscaria",
    office=r"banco|bradesco|santander|ita[uú]|caixa|cr[eé]dit|cred|odonto|dent|sorri|cl[ií]nic|advoc|cart[oó]rio|registro|im[oó]veis|imobili|consult|laborat|exame|curso|microcamp|hotel|igreja|assembleia|crefisa|losango|\bbmg\b|mapfre|sa[uú]de|santa casa|despachante|tattoo|cabelei|barbearia|inss|sebrae|sabesp|prefeitura|resolve",
    clothes=r"moda|jeans|confec|lingerie|roupa|boutique|cal[cç]ad|sapat|trajes|noivas|surf|fashion|\bkids\b|beb[eê]|riachuelo|pernambucanas|elegância|malh|morena flor|tennis|modas|outlet s|teddy")


def inside(e, items):
    """The kind of room behind a shop window: decided by the lowest sign over it that says something, else by all signs of the wall together."""
    said = lambda i: str(i.get("t") or i.get("name") or "").lower().replace("_", " ").replace("\n", " "); a = e["at"]; over = sorted((i for i in items if said(i) and min(i["at"][2], a[2]) - max(i["at"][0], a[0]) > .3), key=lambda i: i["at"][1])
    for text in [*map(said, over), "".join(said(i) for i in sorted(over, key=lambda i: i["at"][0])), *([] if over else [" ".join(map(said, items))])]:
        for kind, words in INSIDE.items():
            if re.search(words, text): return kind
    return "shelves"


def interior(d, r, e, m, rng):
    x0, y0, x1, y1 = r; w, h = x1 - x0, y1 - y0; kind = e.get("inside", "shelves"); B = lambda a, b, c, q, f: max(0, a) <= min(w, c) and d.rectangle((max(x0, x0 + a), y0 + b * h, min(x1, x0 + c), y0 + q * h), fill=f)
    goods = [rgb(v) for v in e.get("goods", ["#c8b490", "#a04038", "#48688c", "#d8d4c8", "#6c8850", "#e0b040"])]; some = lambda: goods[int(rng.integers(len(goods)))]
    wall = dict(shelves=(58, 56, 54), cars=(40, 40, 42), food=(96, 78, 62), office=(150, 148, 142), clothes=(104, 98, 92))[kind]; d.rectangle(r, fill=wall); B(0, 0, w, .2, shade(wall, .8) if kind == "office" else (92, 90, 86) if kind != "cars" else (52, 52, 54)); B(0, .84, w, 1, (84, 80, 74) if kind != "office" else (128, 124, 116))
    for i in np.arange(.4 * m, w, (1.3 if kind != "cars" else 3) * m): B(i, .08, i + .8 * m, .12, (250, 248, 236))
    if kind == "shelves":
        for s in range(4):
            y = .36 + s * .15; x = 0
            while x < w: u = rng.uniform(.12, .4) * m; B(x, y - rng.uniform(.07, .125), x + u, y, shade(some(), rng.uniform(.5, .95))); x += u + rng.uniform(0, .08) * m
            B(0, y, w, y + 5 / h, (120, 116, 108))
    elif kind == "food":  # menu boards over a counter with a glass case, tables in front
        for x in np.arange(.2 * m, w - .5 * m, 1.25 * m):
            B(x, .25, x + 1.1 * m, .4, (28, 28, 30)); B(x + .06 * m, .265, x + .45 * m, .385, shade(some(), .95)); [B(x + .52 * m, .275 + q * .035, x + rng.uniform(.8, 1.02) * m, .288 + q * .035, (214, 208, 190)) for q in range(3)]
        B(0, .56, w, .84, (88, 58, 40)); B(0, .5, w, .57, (196, 206, 206)); B(0, .55, w, .565, (222, 218, 208)); [B(x, .515, x + .16 * m, .55, shade((214, 150, 70), rng.uniform(.6, 1.1))) for x in np.arange(.1 * m, w, .24 * m)]
        for x in np.arange(.5 * m, w - .6 * m, 1.7 * m): B(x, .72, x + .75 * m, .735, (206, 200, 186)); B(x + .34 * m, .735, x + .4 * m, .97, (60, 58, 56)); [B(x + q * m, .66, x + (q + .05) * m, .97, (120, 44, 36)) for q in (-.2, .92)]; [B(x + (q - .3 * (q > 0) + .0) * m, .8, x + (q + .3 * (q < 0) + .05) * m, .82, (120, 44, 36)) for q in (-.2, .92)]
    elif kind == "clothes":  # two rails of clothes, one above the other, and dummies in front
        for top, long in ((.27, .22), (.57, .22)):
            B(0, top, w, top + 6 / h, (190, 190, 188)); x = .1 * m
            while x < w - .1 * m: u = rng.uniform(.07, .15) * m; B(x, top + .02, x + u, top + long * rng.uniform(.7, 1.05), shade(some(), rng.uniform(.6, 1.05))); x += u + .02 * m
        for x in np.arange(.55 * m, w - .3 * m, 1.9 * m):
            c, c2 = shade(some(), 1), shade(some(), .7); s = .1 * m; cy = y0 + .43 * h; d.ellipse((x0 + x - s, cy - s, x0 + x + s, cy + s * 1.3), fill=(216, 196, 176)); d.polygon([(x0 + x - .22 * m, y0 + .5 * h), (x0 + x + .22 * m, y0 + .5 * h), (x0 + x + .17 * m, y0 + .7 * h), (x0 + x - .17 * m, y0 + .7 * h)], fill=c); B(x - .15 * m, .7, x - .02 * m, .95, c2); B(x + .02 * m, .7, x + .15 * m, .95, c2)
    elif kind == "office":  # a counter with screens, a row of chairs, posters
        for x in np.arange(.3 * m, w - .7 * m, 1.8 * m): B(x, .29, x + .62 * m, .47, (232, 230, 224)); B(x + .05 * m, .3, x + .57 * m, .4, shade(some(), 1))
        B(0, .62, w * .55, .84, (206, 202, 194)); B(0, .6, w * .55, .625, (96, 92, 88)); [B(x, .52, x + .42 * m, .6, (36, 38, 42)) for x in np.arange(.35 * m, w * .55 - .5 * m, 1.2 * m)]
        for x in np.arange(w * .6, w - .5 * m, .62 * m): B(x, .6, x + .48 * m, .74, (52, 74, 108)); B(x, .75, x + .48 * m, .78, (44, 62, 92)); B(x + .2 * m, .78, x + .27 * m, .9, (70, 70, 72))
    elif kind == "cars":  # a dark hall with the backs of parked cars
        for x in np.arange(.4 * m, w - 1.9 * m, 2.5 * m):
            c = shade([(176, 178, 180), (60, 62, 66), (206, 206, 202), (120, 34, 32), (52, 66, 92)][int(rng.integers(5))], .62); d.polygon([(x0 + x + .3 * m, y0 + .56 * h), (x0 + x + 1.4 * m, y0 + .56 * h), (x0 + x + 1.6 * m, y0 + .7 * h), (x0 + x + .1 * m, y0 + .7 * h)], fill=(24, 26, 30)); B(x, .69, x + 1.7 * m, .87, c); [B(x + q * m, .72, x + (q + .24) * m, .77, (150, 30, 28)) for q in (.05, 1.41)]; [B(x + q * m, .87, x + (q + .22) * m, .93, (16, 16, 18)) for q in (.12, 1.36)]


def paint(img, e, box, rng):
    d = ImageDraw.Draw(img); x0, y0, x1, y1 = box; w, h = x1 - x0, y1 - y0; k = e["k"]; c = rgb(e.get("c", "#c8c6c0")); m = PX * 2; r = (x0, y0, x1 - 1, y1 - 1)
    if k in ("panel", "canopy", "text", "logo"):
        if "c" in e or k in ("panel", "canopy"): d.rectangle(r, fill=c)
        if e.get("joints"):
            for i in np.arange(0, w, e["joints"][0] * m)[1:]: d.line((x0 + i, y0, x0 + i, y1), fill=shade(c, .82), width=3)
            for i in np.arange(0, h, e["joints"][1] * m)[1:]: d.line((x0, y1 - i, x1, y1 - i), fill=shade(c, .82), width=3)
        if e.get("rim"): d.rectangle(r, outline=rgb(e["rim"]), width=max(4, int(.05 * m)))
        if k == "text": lettering(img, box, e["t"], rgb(e.get("ink", "#ffffff")), e.get("font", "bold"), edge=rgb(e["edge"]) if e.get("edge") else None, pad=e.get("pad", .1), stretch=e.get("stretch", False))
        if k == "logo": put(img, logo(e["name"], e.get("ink")), box, e.get("pad", .06), e.get("stretch", False))
    elif k == "shutter":
        d.rectangle(r, fill=c)
        for i in np.arange(0, h, .085 * m): d.line((x0, y0 + i, x1, y0 + i), fill=shade(c, .72), width=3); d.line((x0, y0 + i + 5, x1, y0 + i + 5), fill=shade(c, 1.12), width=2)
        d.rectangle((x0, y0, x1, y0 + .18 * m), fill=shade(c, .8)); d.rectangle((x0, y1 - .1 * m, x1, y1), fill=shade(c, .65))
    elif k == "glass":
        rng = np.random.default_rng(e.get("seed", 0) + int(x0)); g = rgb(e.get("tint", "#3c4c58")); f = rgb(e.get("frame", "#d8d8d4")); n, o = e.get("panes", [2, 1]); t = max(4, int(e.get("bar", .05) * m)); d.rectangle(r, fill=f)
        for i in range(n):
            for j in range(o):
                q = (x0 + t + i * (w - t) / n, y0 + t + j * (h - t) / o, x0 + (i + 1) * (w - t) / n, y0 + (j + 1) * (h - t) / o); b = shade(g, rng.uniform(.75, 1.2)); d.rectangle(q, fill=b)
                if rng.random() < e.get("curtain", .3): d.rectangle((q[0], q[1], q[2], q[1] + (q[3] - q[1]) * rng.uniform(.3, 1)), fill=shade((186, 180, 166), rng.uniform(.55, .9)))
                else: a = (q[2] - q[0]) * .5; d.polygon([(q[0], q[1]), (q[0] + a, q[1]), (q[0], min(q[3], q[1] + a * 2))], fill=shade(b, 1.35))
    elif k == "shop":  # open or behind glass
        interior(d, r, e, m, np.random.default_rng(int(x0) + int(w)))
        if e.get("glazed"):
            n = max(1, round(w / m / 1.4)); f = rgb(e["glazed"]); [d.rectangle((x0 + i * w / n - 5, y0, x0 + i * w / n + 5, y1), fill=f) for i in range(n + 1)]; d.rectangle((x0, y0 + h * .2, x1, y0 + h * .2 + 9), fill=f)
    elif k == "louvre":
        d.rectangle(r, fill=shade(c, .35)); s = e.get("pitch", .22) * m
        for i in np.arange(0, h, s): d.rectangle((x0, y0 + i, x1, y0 + i + s * .6), fill=c)
    elif k == "door": d.rectangle(r, fill=shade(c, .7)); d.rectangle((x0 + 7, y0 + 7, x1 - 7, y1), fill=c); d.rectangle((x1 - .2 * m, y0 + h * .5, x1 - .14 * m, y0 + h * .56), fill=(214, 210, 200))
    elif k == "gate": d.rectangle(r, fill=(34, 34, 36)); [d.rectangle((x0 + i, y0, x0 + i + 7, y1), fill=c) for i in np.arange(0, w, .13 * m)]; [d.rectangle((x0, y0 + h * f, x1, y0 + h * f + 12), fill=c) for f in (.02, .5, .94)]
    elif k == "awning":
        d.rectangle(r, fill=c); n = max(1, round(w / m / .5)); two = rgb(e["stripes"]) if e.get("stripes") else shade(c, .93); [d.rectangle((x0 + i * w / n, y0, x0 + (i + 1) * w / n, y1), fill=two) for i in range(0, n, 2)]; d.rectangle((x0, y1 - .2 * h, x1, y1), fill=shade(c, .85))
        if e.get("t"): lettering(img, (x0, y1 - .24 * h, x1, y1), e["t"], rgb(e.get("ink", "#ffffff")), e.get("font", "bold"), pad=.12)
    elif k == "poly": d.polygon([(x0 + a * w, y1 - b * h) for a, b in e["pts"]], fill=c)
    elif k == "disc": d.ellipse(r, fill=c)
    else: raise ValueError(f"unknown item {k}")


def picture(spec, L, H, seed=0):
    """The painted wall, its items and the cells of equal depth: (image, x edges, y edges, depth of each cell)."""
    items = expand(spec["items"], L, H); items = [{"inside": inside(e, items), **e} if e["k"] == "shop" else e for e in items]; s = PX * 2; W, T = max(2, round(L * PX)), max(2, round(H * PX)); img = Image.new("RGB", (2 * W, 2 * T), rgb(spec["paint"])); rng = np.random.default_rng(seed)
    if spec.get("joints"): paint(img, {"k": "panel", "c": spec["paint"], "joints": spec["joints"]}, (0, 0, 2 * W, 2 * T), rng)
    img = worn(img, 7 + seed % 97, .3)
    for e in items: a = e["at"]; paint(img, e, tuple(int(round(v)) for v in (a[0] * s, 2 * T - a[3] * s, a[2] * s, 2 * T - a[1] * s)), rng)
    img = worn(img.resize((W, T), Image.LANCZOS), 11 + seed % 89, .2); solid = [e for e in items if "out" in e and e["k"] not in ("awning", "blade")]
    X = np.unique(np.round([0, L] + [v for e in solid for v in (e["at"][0], e["at"][2])], 3)); Y = np.unique(np.round([0, H] + [v for e in solid for v in (e["at"][1], e["at"][3])], 3)); D = np.zeros((len(Y) - 1, len(X) - 1)); mx, my = (X[1:] + X[:-1]) / 2, (Y[1:] + Y[:-1]) / 2
    for e in solid: a = e["at"]; D[np.ix_((my > a[1]) & (my < a[3]), (mx > a[0]) & (mx < a[2]))] = e["out"]
    px = lambda v, E: np.clip(np.searchsorted(E, v, side="right") - 1, 0, len(E) - 2); q = 8; depth = D[np.ix_(px(H - (np.arange(T // q + 1) + .5) * q / PX, Y), px((np.arange(W // q + 1) + .5) * q / PX, X))]  # soft shade in corners, more of it under things that stand out
    for e in items:
        if e["k"] == "awning": a = e["at"]; r = slice(int((H - a[3]) * PX / q), int((H - a[1]) * PX / q)), slice(int(a[0] * PX / q), int(a[2] * PX / q)); depth[r] = np.maximum(depth[r], .5)
    up = np.roll(depth, int(.35 * PX / q), 0); up[:int(.35 * PX / q)] = depth[:1]; dark = 1 - .5 * np.clip(np.maximum(gaussian_filter(up, .4 * PX / q), gaussian_filter(depth, .15 * PX / q)) - depth - .01, 0, .9) ** .7; a_ = np.asarray(img, float)
    mask = Image.new("L", (W, T), 0); g = ImageDraw.Draw(mask)
    for e in items: a = e["at"]; g.rectangle((a[0] * PX, (H - a[3]) * PX, a[2] * PX - 1, (H - a[1]) * PX - 1), fill=255 if e["k"] == "glass" else 90 if e["k"] == "shop" and e.get("glazed") else 0)
    img = Image.fromarray(np.clip(a_ * np.asarray(Image.fromarray(dark.astype("f4")).resize((dark.shape[1] * q, dark.shape[0] * q), Image.BILINEAR))[:T, :W, None], 0, 255).astype("u1")); img.putalpha(mask); return img, X, Y, D, items


_jobs = []  # walls of this build


def kept(*job):
    """picture(), kept on disk under a hash of the wall and of the code that draws it: a build only draws the walls that changed."""
    code = CODE + str((PX, FONTS, INSIDE)) + "".join(map(inspect.getsource, (picture, paint, inside, interior, expand, lettering, put, logo))); f = KEPT / (hashlib.sha256((code + json.dumps(job, sort_keys=True)).encode()).hexdigest()[:32] + ".pkl")
    _jobs.append(job)
    if f.exists(): os.utime(f); png, *rest = pickle.loads(f.read_bytes()); return Image.open(io.BytesIO(png)), *rest
    img, *rest = picture(*job); b = io.BytesIO(); img.save(b, "png", compress_level=1); KEPT.mkdir(parents=True, exist_ok=True); part = f.with_suffix(f".{os.getpid()}"); part.write_bytes(pickle.dumps((b.getvalue(), *rest))); part.replace(f)
    return img, *rest


def warm(workers=4):
    """Draw the walls of the last whole build side by side before they are needed: after a change to the painter all of them are new, and one by one they take a quarter of an hour."""
    f = KEPT / "walls.json"; J = json.loads(f.read_text(encoding="utf8")) if f.exists() else []
    if J:
        with ProcessPoolExecutor(workers) as x: list(x.map(_draw, J, chunksize=8))


def _draw(job):
    try: kept(*job)
    except Exception: pass  # the build itself reports walls that do not fit


def tidy(most=15000):
    """Forget the wall pictures not used for longest. Once per build: looking through all of them for every new wall took minutes."""
    if len(_jobs) > 500: (KEPT / "walls.json").write_text(json.dumps(_jobs), encoding="utf8")  # a whole build, not a test of a few blocks
    try:
        for old in sorted(KEPT.glob("*.pkl"), key=lambda f: -f.stat().st_mtime)[most:]: old.unlink(missing_ok=True)
    except FileNotFoundError: pass  # another process is tidying up at the same moment


def shrunk(img, w, h):
    """Smaller picture. Each channel alone: the fourth holds gloss, not transparency, and a plain resize would blacken all that is dull."""
    return Image.merge(img.mode, [c.resize((w, h), Image.LANCZOS) for c in img.split()])


DEEP = .5  # m; steps deeper than this get one colour on their sides


def blade(k):
    """Picture of a sign that sticks out over the footway."""
    w, h = k["out"][1] - k["out"][0], k["y"][1] - k["y"][0]; t = Image.new("RGB", (max(2, round(w * PX * 2)), max(2, round(h * PX * 2))), (240, 240, 238)); [paint(t, i, (int(i["at"][0] * PX * 2), t.height - int(i["at"][3] * PX * 2), int(i["at"][2] * PX * 2), t.height - int(i["at"][1] * PX * 2)), None) for i in expand(k["items"], w, h)]
    return t.resize((t.width // 2, t.height // 2), Image.LANCZOS)


def behind(spec, A, C, n):
    """The same wall with nothing low hanging over the carriageway: signs, awnings and boxes end 15 cm before the kerb of the map, which can be nearer than the real one."""
    road = ROAD[0]; L = float(np.hypot(*(A - C))); u = (A - C) / L; steps = np.arange(.3, 7, .1)
    def free(*xs):
        hit = [s for x in xs for s in steps[shapely.contains_xy(road, *(C[:, None] + u[:, None] * x + n[:, None] * steps))][:1]]; return float(max(.05, min(hit) - .15)) if hit else 99
    def item(e):
        x0, y0, x1, _ = (f if v is None else v + (s if v < 0 else 0) for v, f, s in zip(e["at"], (0, 0, L, spec["h"]), (L, spec["h"]) * 2)); o = e.get("out", 1.3 if e["k"] == "awning" else 0)
        return e if o <= .3 or y0 >= 4.5 or o <= (f := free(x0, (x0 + x1) / 2, x1)) else {**e, "out": round(float(f), 2)}
    def sign(k):
        (a, b), f = k["out"], free(k["x"]); return k if k["y"][0] >= 4.5 or b <= f else {**k, "out": [round(max(.05, a - b + f), 2), round(max(.05, a - b + f) + b - a, 2)]}
    return {**spec, **{k: [f(e) for e in spec[k]] for k, f in (("items", item), ("blades", sign)) if spec.get(k)}} if road is not None else spec


def build(B, spec, A, C, n, base, hide, seed=0):
    """Add one wall that runs from A to C, A being on the right for someone in front of it. n: (x, z) pointing to the street."""
    if spec.get("part"): a, b = spec["part"]; u = (A - C) / np.hypot(*(A - C)); A, C = C + u * b + n * .04, C + u * a + n * .04
    spec = behind(spec, A, C, n); L = float(np.hypot(*(C - A))); H = spec["h"]; img, X, Y, D, items = kept(spec, round(L, 3), H, seed); fine = .25 if not items else .5 if H > 14 or not any(k["k"] in ("text", "logo", "shop") for k in items) else 1; fit = min(fine, (SHEET - 2 * GAP) / img.width); img = img if fit == 1 else shrunk(img, max(2, int(img.width * fit)), max(2, int(img.height * fine)))  # towers, houses and side walls have little to read: half the pixels; a wall over 42 m gets fewer along it
    number, px, py = place(img); key = (f"surveyed_f{number}", "VIS", 1, hide); along = (A - C) / L
    P = lambda x, y, o: np.stack([C[0] + along[0] * x + n[0] * o, base + y, C[1] + along[1] * x + n[1] * o], -1).reshape(-1, 3); uv = lambda x, y: np.stack([(px + np.clip(x * PX * fit, .5, img.width - .5)) / SHEET, (py + np.clip((H - y) * PX * fine, .5, img.height - .5)) / SHEET], -1).reshape(-1, 2)
    face = lambda v: np.array([[v[0], v[1], v[2]]], float); a1 = lambda *v: tuple(np.array([float(k)]) for k in v)

    def quad(c, t, nn): B.add(key, *(P(*a1(*k)) for k in c), [uv(*a1(*k)) for k in t], face(nn))

    pixels = np.asarray(img.convert("RGB")).astype(int)

    def typical(xs, ys):
        """The place among these with the most ordinary colour: a deep side painted from one line of the picture would be all streaks."""
        c = pixels[np.clip((H - ys) * PX * fine, 0, img.height - 1).astype(int), np.clip(xs * PX * fit, 0, img.width - 1).astype(int)]; k = int(np.argmin(np.abs(c - np.median(c, 0)).sum(1))); return float(xs[k]), float(ys[k])

    done = np.zeros(D.shape, bool); g = .7 / PX
    for j in range(D.shape[0]):
        for i in range(D.shape[1]):
            if done[j, i]: continue
            i1 = i + 1; j1 = j + 1
            while i1 < D.shape[1] and D[j, i1] == D[j, i] and not done[j, i1]: i1 += 1
            while j1 < D.shape[0] and (D[j1, i:i1] == D[j, i]).all() and not done[j1, i:i1].any(): j1 += 1
            done[j:j1, i:i1] = True; x0, x1, y0, y1, o = X[i], X[i1], Y[j], Y[j1], D[j, i]; quad([(x0, y0, o), (x1, y0, o), (x1, y1, o), (x0, y1, o)], [(x0 + g, y0 + g), (x1 - g, y0 + g), (x1 - g, y1 - g), (x0 + g, y1 - g)], (n[0], 0, n[1]))  # a hair inside, or the neighbour's colour shows at the edge
    E = np.pad(D, 1); e = 1.5 / PX  # beside the wall itself the depth is zero
    for j in range(D.shape[0]):  # upright steps: they take the colour of whatever stands out more
        for i in range(D.shape[1] + 1):
            a, b = E[j + 1, i], E[j + 1, i + 1]
            if a == b: continue
            x = X[i]; s = 1 if a > b else -1; u = np.clip(x - s * e, 0, L); quad([(x, Y[j], min(a, b)), (x, Y[j], max(a, b)), (x, Y[j + 1], max(a, b)), (x, Y[j + 1], min(a, b))], [typical(np.full(40, u), np.linspace(Y[j], Y[j + 1], 40))] * 4 if abs(a - b) > DEEP else [(u, Y[j]), (u, Y[j]), (u, Y[j + 1]), (u, Y[j + 1])], (along[0] * s, 0, along[1] * s))
    for i in range(D.shape[1]):
        for j in range(D.shape[0] + 1):
            a, b = E[j, i + 1], E[j + 1, i + 1]
            if a == b or j == 0 and b < 0: continue
            y = Y[j]; s = 1 if a > b else -1; v = np.clip(y - s * e, 0, H); quad([(X[i], y, min(a, b)), (X[i + 1], y, min(a, b)), (X[i + 1], y, max(a, b)), (X[i], y, max(a, b))], [typical(np.linspace(X[i], X[i + 1], 40), np.full(40, v))] * 4 if abs(a - b) > DEEP else [(X[i], v), (X[i + 1], v), (X[i + 1], v), (X[i], v)], (0, s, 0))
    for k in items:
        if k["k"] == "awning":  # cloth from the wall down to a front edge
            x0, y0, x1, y1 = k["at"]; o = k.get("out", 1.3); lip = y0 + .24 * (y1 - y0); up = np.array([n[0] * .5, .86, n[1] * .5])
            for s in (1, -1): quad([(x0, lip, o), (x1, lip, o), (x1, y1, .03), (x0, y1, .03)], [(x0, lip), (x1, lip), (x1, y1), (x0, y1)], up * s); quad([(x0, y0, o), (x1, y0, o), (x1, lip, o), (x0, lip, o)], [(x0, y0), (x1, y0), (x1, lip), (x0, lip)], (n[0] * s, 0, n[1] * s))
    for k in spec.get("blades", []):  # signs that stick out over the footway, read from both sides: {"x", "y": [bottom, top], "out": [from, to], and one item that fills it}
        x, (y0, y1), (o0, o1) = k["x"], k["y"], k["out"]; t = blade(k); m, qx, qy = place(t); key2 = (f"surveyed_f{m}", "VIS", 1, hide); q = lambda u, v: np.array([[(qx + .5 + u * (t.width - 1)) / SHEET, (qy + .5 + (1 - v) * (t.height - 1)) / SHEET]])
        for s in (1, -1):  # the letters run away from the wall on one side and towards it on the other
            z = x + s * .09; c = [P(*a1(z, y, o)) for y, o in ((y0, o0), (y0, o1), (y1, o1), (y1, o0))]; f = [1, 0, 0, 1] if s > 0 else [0, 1, 1, 0]
            B.add(key2, *c, [q(f[0], 0), q(f[1], 0), q(f[2], 1), q(f[3], 1)], face((along[0] * s, 0, along[1] * s)))
        for c, nn in (([(x - .09, y0, o1), (x + .09, y0, o1), (x + .09, y1, o1), (x - .09, y1, o1)], (n[0], 0, n[1])), ([(x - .09, y0, o0), (x + .09, y0, o0), (x + .09, y0, o1), (x - .09, y0, o1)], (0, -1, 0)), ([(x - .09, y1, o0), (x + .09, y1, o0), (x + .09, y1, o1), (x - .09, y1, o1)], (0, 1, 0))): B.add(key2, *(P(*a1(*v)) for v in c), [q(.01, .5)] * 4, face(nn))

    for k in spec.get("standing", []):  # letters on a frame over the roof: {"t", "x": [left, right], "y": [bottom, top], "ink", "font"}; y counts from the ground
        (x0, x1), (y0, y1) = k["x"], k["y"]; foot = min(H, y0); m, qx, qy = place(Image.new("RGB", (8, 8), rgb(k.get("ink", "#223a5c")))); key2 = (f"surveyed_f{m}", "VIS", 1, hide); spot = [np.array([[(qx + 4) / SHEET, (qy + 4) / SHEET]])] * 4
        flat = letters(k["t"], k.get("font", "bold"), x0, x1, y0, y1); bar = lambda u0, v0, u1, v1: [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        flat += [bar(x0, y0 + f * (y1 - y0) - .03, x1, y0 + f * (y1 - y0) + .03) for f in (.1, .9)] + [bar(x - .04, foot, x + .04, y1) for x in np.linspace(x0, x1, max(2, round((x1 - x0) / 2.6)))]
        for c in flat:
            for s in (1, -1): B.add(key2, *(P(*a1(x, y, -.25 + .03 * s)) for x, y in c[::s]), spot, face((n[0] * s, 0, n[1] * s)))


@lru_cache(None)
def letters(text, font, x0, x1, y0, y1):
    """A text as flat pieces with four corners, counter-clockwise, stretched to fill the box."""
    import shapely
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    rings = [shapely.Polygon(r).buffer(0) for r in TextPath((0, 0), text, size=100, prop=FontProperties(fname=f"C:/Windows/Fonts/{FONTS[font]}.ttf")).to_polygons() if len(r) > 3]; shape = shapely.Polygon()
    for r in rings: shape = shape.symmetric_difference(r)  # the hole of an O is a ring inside a ring
    a, b, c, d = shape.bounds; shape = shape.simplify(.8); out = []
    for q in shapely.constrained_delaunay_triangles(shape).geoms:
        q = shapely.get_coordinates(shapely.geometry.polygon.orient(q).exterior)[:3]; q = (q - (a, b)) / (c - a, d - b) * (x1 - x0, y1 - y0) + (x0, y0); out.append([*map(tuple, q), tuple(q[2])])
    return out

def faces(spec, d, L, n, number=None):
    """Which wall each part of the survey is about: {index of the wall: part}. A build gives the number of the building and goes on without a part that has no wall; the drawing tools stop."""
    out = {}; assert spec.get("rest", "none") in REST, f"rest must be one of {REST}"
    for w in spec["walls"]:
        a = np.radians(w["to"]); look = n[:, 0] * np.sin(a) - n[:, 2] * np.cos(a); fit = np.where(look > np.cos(np.radians(40)), 1 / (.1 + abs(L - w["len"])) if "len" in w else L, 0)
        for i in out: fit[i] = 0
        i = int(np.argmax(fit)); why = f"no free wall looks to {w['to']}; the building has " + ", ".join(f"{np.degrees(np.arctan2(a[0], -a[2])) % 360:.0f} ({b:.1f} m)" for a, b in zip(n, L) if b > 1)
        if fit[i] <= 0:
            if number is None: raise AssertionError(why)
            print(f"  front of {number} left out: {why}"); continue  # a street that was widened later can cut a small wall away
        out[i] = w
    return out


def around(w, long, L, rest):
    """A guess for the other street wall of a corner building, L metres long, from its drawn wall w, `long` metres: the same paint and ledges, windows like those upstairs, shutters if the survey says so. Never a sign."""
    full = lambda i: i["at"][0] == 0 and (i["at"][2] is None or i["at"][2] >= long - .15); items = [{**i, "at": [0, i["at"][1], None, i["at"][3]]} for i in w["items"] if i["k"] in ("panel", "canopy") and full(i)]
    see = [i for i in w["items"] if i["k"] in ("glass", "windows") and i["at"][1] is not None and i["at"][1] > 3.3]; roll = next((i for i in w["items"] if i["k"] == "shutter"), None)
    for y0, y1, frame in sorted({(round(i["at"][1], 1), i["at"][3], i.get("frame", "#8a8c8c")) for i in see if i["k"] == "glass" and i["at"][3] and .5 < i["at"][3] - i["at"][1] < 2})[:1]:
        k = max(1, int(L / 4)); items += [{"k": "glass", "at": [round((j + .5) * L / k - .8, 2), y0, round((j + .5) * L / k + .8, 2), y1], "panes": [2, 1], "frame": frame, "out": -.14} for j in range(k)]
    if rest == "shutter":
        k = max(1, int(L / 5)); items += [{"k": "shutter", "at": [round((j + .5) * L / k - 1.4, 2), 0, round((j + .5) * L / k + 1.4, 2), 2.8], "c": (roll or {}).get("c", "#a8aaac"), "out": -.18} for j in range(k)]
    return {"to": None, "h": w["h"], "paint": w["paint"], "items": items}


if __name__ == "__main__":  # draw the walls of one building flat: shopfront.py ID LENGTH OUT.png
    import sys
    for i, w in enumerate(survey()[sys.argv[1]]["walls"]): picture(w, float(sys.argv[2]), w["h"])[0].save(sys.argv[3].replace(".png", f"_{i}.png"))
