"""Street walls modelled one by one from photos: signs with their logos, canopies, shutters, windows and doors at their real places.

survey/AREA/fronts.json holds, per building, the walls that were looked at:
  {"655422063": {"photo": "...", "date": "2023-05", "top": 9, "walls": [{"to": 260, "h": 9, "paint": "#e2571e", "items": [...]}]}}
to     compass direction the wall looks to; the longest wall within 40 degrees of it is taken
len    length of the wall in metres, only needed when a longer wall looks the same way
part   [from, to] metres from the left, for a long wall of which only this piece is seen; its items may only stand out
h      metres of the wall that are drawn here; anything above keeps the plain façade of the building
items  painted in this order, each {"k": kind, "at": [left, bottom, right, top]} in metres, seen from the street. Negative numbers count from the right or top edge, null is that edge itself
out    how far an item stands out of the wall in metres, negative when it is set back

Every wall is one picture. The same picture is cut along the edges of the items and moved in and out, so depth costs few triangles and no extra material.
"""
import hashlib, io, json, os, pickle
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, zoom

import logos
from facades import shade, worn

ROOT = Path(__file__).resolve().parent.parent
PX, SHEET, GAP = 96, 4096, 8  # pixels a metre, size of a sheet, empty pixels kept around each picture
FONTS = {"bold": "arialbd", "black": "ariblk", "plain": "arial", "italic": "arialbi", "slab": "georgiab", "serif": "timesbd", "script": "segoescb", "round": "trebucbd", "heavy": "impact", "wide": "verdanab", "slant": "seguibli", "narrow": "framd"}
KEPT = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")) / "build/kept/fronts"; CODE = "".join((Path(__file__).parent / f"{n}.py").read_text(encoding="utf8") for n in ("shopfront", "facades", "logos"))
_sheets, _shelf = [], [0, 0, 0]  # pictures so far; x, y and height of the row being filled


def rgb(c): return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


@lru_cache(None)
def survey(area="centro"):
    f = ROOT / "survey" / area / "fronts.json"
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else {}


@lru_cache(None)
def logo(name, ink=None):
    """A drawn logo or a file of assets/logos, all in one colour when a sign shows it so."""
    i = logos.DRAWN[name]() if name in logos.DRAWN else Image.open(ROOT / "assets" / "logos" / f"{name}.png").convert("RGBA")
    if ink: a = i.getchannel("A"); i = Image.new("RGBA", i.size, rgb(ink)); i.putalpha(a)
    return i


def place(img):
    """Put a picture on a sheet; returns the sheet number and its corner. The fourth channel marks glass, which reflects."""
    if img.mode == "RGB": img = img.convert("RGBA"); img.putalpha(0)
    w, h = img.width + 2 * GAP, img.height + 2 * GAP; assert w <= SHEET and h <= SHEET, f"wall picture of {img.size} is too large"
    if _shelf[0] + w > SHEET: _shelf[:] = [0, _shelf[1] + _shelf[2], 0]
    if not _sheets or _shelf[1] + h > SHEET: _sheets.append(Image.new("RGBA", (SHEET, SHEET), (150, 150, 148, 0))); _shelf[:] = [0, 0, 0]
    x, y = _shelf[0], _shelf[1]; a = np.pad(np.asarray(img), ((GAP, GAP), (GAP, GAP), (0, 0)), "edge"); _sheets[-1].paste(Image.fromarray(a), (x, y)); _shelf[0] += w; _shelf[2] = max(_shelf[2], h)
    return len(_sheets) - 1, x + GAP, y + GAP


def sheets(): return {f"surveyed_f{n}": s for n, s in enumerate(_sheets)}


def expand(items, L, H):
    """Items with real corners; rows of windows become single windows."""
    out = []
    for e in items:
        a = list(e["at"]); full = (0, 0, L, H)
        for i, v in enumerate(a): a[i] = full[i] if v is None else v + (L if i % 2 == 0 else H) if v < 0 else v
        assert -.01 <= a[0] < a[2] <= L + .01 and -.01 <= a[1] < a[3] <= H + .01, f"{e} does not fit a wall of {L:.1f} x {H:.1f} m: {a}"
        if e["k"] == "windows":  # n across, m up, each w x h
            n, m = e["n"]; w, h = e["size"]; sx, sy = (a[2] - a[0]) / n, (a[3] - a[1]) / m; assert w <= sx and h <= sy, e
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
    elif k == "shop":  # open or behind glass: lit ceiling, shelves with goods, dark floor
        rng = np.random.default_rng(int(x0) + int(w)); d.rectangle(r, fill=(58, 56, 54)); d.rectangle((x0, y0, x1, y0 + h * .2), fill=(92, 90, 86)); d.rectangle((x0, y1 - h * .16, x1, y1), fill=(84, 80, 74))
        for i in np.arange(.4 * m, w, 1.3 * m): d.rectangle((x0 + i, y0 + h * .08, x0 + min(i + .8 * m, w), y0 + h * .12), fill=(250, 248, 236))
        goods = [rgb(v) for v in e.get("goods", ["#c8b490", "#a04038", "#48688c", "#d8d4c8", "#6c8850", "#e0b040"])]
        for s in range(4):
            y = y0 + h * (.36 + s * .15); x = x0
            while x < x1: u = rng.uniform(.12, .4) * m; v = h * rng.uniform(.07, .125); d.rectangle((x, y - v, min(x + u, x1), y), fill=shade(goods[int(rng.integers(len(goods)))], rng.uniform(.5, .95))); x += u + rng.uniform(0, .08) * m
            d.rectangle((x0, y, x1, y + 5), fill=(120, 116, 108))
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
    items = expand(spec["items"], L, H); s = PX * 2; W, T = max(2, round(L * PX)), max(2, round(H * PX)); img = Image.new("RGB", (2 * W, 2 * T), rgb(spec["paint"])); rng = np.random.default_rng(seed)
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


def kept(*job):
    """picture(), kept on disk under a hash of the wall and of the code that draws it: a build only draws the walls that changed."""
    f = KEPT / f"{hashlib.sha256((CODE + json.dumps(job, sort_keys=True)).encode()).hexdigest()[:32]}.pkl"
    if f.exists(): os.utime(f); png, *rest = pickle.loads(f.read_bytes()); return Image.open(io.BytesIO(png)), *rest
    img, *rest = picture(*job); b = io.BytesIO(); img.save(b, "png", compress_level=1); KEPT.mkdir(parents=True, exist_ok=True); part = f.with_suffix(f".{os.getpid()}"); part.write_bytes(pickle.dumps((b.getvalue(), *rest))); part.replace(f)
    for old in sorted(KEPT.glob("*.pkl"), key=lambda f: -f.stat().st_mtime)[2000:]: old.unlink(missing_ok=True)
    return img, *rest


def build(B, spec, A, C, n, base, hide, seed=0):
    """Add one wall that runs from A to C, A being on the right for someone in front of it. n: (x, z) pointing to the street."""
    if spec.get("part"): a, b = spec["part"]; u = (A - C) / np.hypot(*(A - C)); A, C = C + u * b + n * .04, C + u * a + n * .04
    L = float(np.hypot(*(C - A))); H = spec["h"]; img, X, Y, D, items = kept(spec, round(L, 3), H, seed); fit = min(1, (SHEET - 2 * GAP) / img.width); img = img if fit == 1 else img.resize((SHEET - 2 * GAP, img.height), Image.LANCZOS)  # a wall over 42 m gets fewer pixels along it
    number, px, py = place(img); key = (f"surveyed_f{number}", "VIS", 1, hide); along = (A - C) / L
    P = lambda x, y, o: np.stack([C[0] + along[0] * x + n[0] * o, base + y, C[1] + along[1] * x + n[1] * o], -1).reshape(-1, 3); uv = lambda x, y: np.stack([(px + np.clip(x * PX * fit, .5, img.width - .5)) / SHEET, (py + np.clip((H - y) * PX, .5, img.height - .5)) / SHEET], -1).reshape(-1, 2)
    face = lambda v: np.array([[v[0], v[1], v[2]]], float); a1 = lambda *v: tuple(np.array([float(k)]) for k in v)

    def quad(c, t, nn): B.add(key, *(P(*a1(*k)) for k in c), [uv(*a1(*k)) for k in t], face(nn))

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
            x = X[i]; s = 1 if a > b else -1; u = np.clip(x - s * e, 0, L); quad([(x, Y[j], min(a, b)), (x, Y[j], max(a, b)), (x, Y[j + 1], max(a, b)), (x, Y[j + 1], min(a, b))], [(u, Y[j]), (u, Y[j]), (u, Y[j + 1]), (u, Y[j + 1])], (along[0] * s, 0, along[1] * s))
    for i in range(D.shape[1]):
        for j in range(D.shape[0] + 1):
            a, b = E[j, i + 1], E[j + 1, i + 1]
            if a == b or j == 0 and b < 0: continue
            y = Y[j]; s = 1 if a > b else -1; v = np.clip(y - s * e, 0, H); quad([(X[i], y, min(a, b)), (X[i + 1], y, min(a, b)), (X[i + 1], y, max(a, b)), (X[i], y, max(a, b))], [(X[i], v), (X[i + 1], v), (X[i + 1], v), (X[i], v)], (0, s, 0))
    for k in items:
        if k["k"] == "awning":  # cloth from the wall down to a front edge
            x0, y0, x1, y1 = k["at"]; o = k.get("out", 1.3); lip = y0 + .24 * (y1 - y0); up = np.array([n[0] * .5, .86, n[1] * .5])
            for s in (1, -1): quad([(x0, lip, o), (x1, lip, o), (x1, y1, .03), (x0, y1, .03)], [(x0, lip), (x1, lip), (x1, y1), (x0, y1)], up * s); quad([(x0, y0, o), (x1, y0, o), (x1, lip, o), (x0, lip, o)], [(x0, y0), (x1, y0), (x1, lip), (x0, lip)], (n[0] * s, 0, n[1] * s))
    for k in spec.get("blades", []):  # signs that stick out over the footway, read from both sides: {"x", "y": [bottom, top], "out": [from, to], and one item that fills it}
        x, (y0, y1), (o0, o1) = k["x"], k["y"], k["out"]; w, h = o1 - o0, y1 - y0; t = Image.new("RGB", (max(2, round(w * PX * 2)), max(2, round(h * PX * 2))), (240, 240, 238)); [paint(t, i, (int(i["at"][0] * PX * 2), t.height - int(i["at"][3] * PX * 2), int(i["at"][2] * PX * 2), t.height - int(i["at"][1] * PX * 2)), None) for i in expand(k["items"], w, h)]
        t = t.resize((t.width // 2, t.height // 2), Image.LANCZOS); m, qx, qy = place(t); key2 = (f"surveyed_f{m}", "VIS", 1, hide); q = lambda u, v: np.array([[(qx + .5 + u * (t.width - 1)) / SHEET, (qy + .5 + (1 - v) * (t.height - 1)) / SHEET]])
        for s in (1, -1):  # the letters run away from the wall on one side and towards it on the other
            z = x + s * .09; c = [P(*a1(z, y, o)) for y, o in ((y0, o0), (y0, o1), (y1, o1), (y1, o0))]; f = [1, 0, 0, 1] if s > 0 else [0, 1, 1, 0]
            B.add(key2, *c, [q(f[0], 0), q(f[1], 0), q(f[2], 1), q(f[3], 1)], face((along[0] * s, 0, along[1] * s)))
        for c, nn in (([(x - .09, y0, o1), (x + .09, y0, o1), (x + .09, y1, o1), (x - .09, y1, o1)], (n[0], 0, n[1])), ([(x - .09, y0, o0), (x + .09, y0, o0), (x + .09, y0, o1), (x - .09, y0, o1)], (0, -1, 0)), ([(x - .09, y1, o0), (x + .09, y1, o0), (x + .09, y1, o1), (x - .09, y1, o1)], (0, 1, 0))): B.add(key2, *(P(*a1(*v)) for v in c), [q(.01, .5)] * 4, face(nn))


def faces(spec, d, L, n):
    """Which wall each part of the survey is about: {index of the wall: part}."""
    out = {}
    for w in spec["walls"]:
        a = np.radians(w["to"]); look = n[:, 0] * np.sin(a) - n[:, 2] * np.cos(a); fit = np.where(look > np.cos(np.radians(40)), 1 / (.1 + abs(L - w["len"])) if "len" in w else L, 0)
        for i in out: fit[i] = 0
        i = int(np.argmax(fit)); assert fit[i] > 0, f"no wall looks to {w['to']}"; out[i] = w
    return out


if __name__ == "__main__":  # draw the walls of one building flat: shopfront.py ID LENGTH OUT.png
    import sys
    for i, w in enumerate(survey()[sys.argv[1]]["walls"]): picture(w, float(sys.argv[2]), w["h"])[0].save(sys.argv[3].replace(".png", f"_{i}.png"))
