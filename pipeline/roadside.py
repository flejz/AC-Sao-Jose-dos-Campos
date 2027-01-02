"""Small things at their real places in the areas of full detail: traffic signs by type, painted arrows and words, manholes, drains, boxes, cameras, and the furniture of the squares.

Positions and types come from objects recognised in street photos (detail.points) and from OpenStreetMap.
"""
import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

import detail, parks, props, survey
from buildings import Batch, from_box
from facades import font
from lanes import length
from street import along, edge, face, flat, pipe

RED, WHITE, BLACK, BLUE, YELLOW = (196, 24, 32), (244, 244, 240), (20, 20, 22), (24, 72, 160), (246, 196, 30)
# what the recognition calls a sign: (shape, content)
SIGNS = {"regulatory--no-parking--g5": ("ring", "E/"), "regulatory--no-stopping--g2": ("ring", "EX"), "information--parking--g3": ("ring", "E"), "regulatory--stop--g1": ("stop", "PARE"), "regulatory--yield--g1": ("yield", ""),
         **{f"regulatory--maximum-speed-limit-{v}--g1": ("ring", f"{v}") for v in (30, 40, 50, 60, 70, 80)}, "regulatory--turn-right--g2": ("ring", ">"), "regulatory--turn-left--g3": ("ring", "<"), "regulatory--turn-right-ahead--g2": ("ring", ">"), "regulatory--turn-left-ahead--g2": ("ring", "<"),
         "regulatory--no-left-turn--g1": ("ring", "</"), "regulatory--no-right-turn--g1": ("ring", ">/"), "regulatory--no-u-turn--g1": ("ring", "U/"), "regulatory--no-straight-through--g1": ("ring", "^/"), "regulatory--no-straight-through--g2": ("ring", "^/"), "regulatory--keep-right--g2": ("ring", "\\"), "regulatory--keep-left--g4": ("ring", "%"),
         "warning--pedestrians-crossing--g9": ("diamond", "P"), "warning--pedestrians-crossing--g4": ("diamond", "P"), "warning--traffic-signals--g3": ("diamond", "S"), "warning--curve-right--g2": ("diamond", ">"), "warning--curve-left--g2": ("diamond", "<"), "warning--road-bump--g2": ("diamond", "~")}
FACES = sorted(set(SIGNS.values())); COLS, CELL = 8, 128
ARROWS = {"straight": 0, "left": 1, "right": 2, "split-left-or-straight": 3, "split-right-or-straight": 4}


def arrow(d, c, r, way, ink):
    x, y = c; w = r * .16
    if way in "<>": s = 1 if way == ">" else -1; d.line([(x - s * r * .35, y + r * .55), (x - s * r * .35, y - r * .1), (x + s * r * .2, y - r * .1)], fill=ink, width=int(w * 1.6)); d.polygon([(x + s * r * .6, y - r * .1), (x + s * r * .12, y - r * .45), (x + s * r * .12, y + r * .25)], fill=ink)
    elif way == "^": d.line([(x, y + r * .55), (x, y - r * .2)], fill=ink, width=int(w * 1.6)); d.polygon([(x, y - r * .62), (x - r * .34, y - r * .12), (x + r * .34, y - r * .12)], fill=ink)
    elif way == "U": d.arc((x - r * .35, y - r * .5, x + r * .35, y + r * .2), 180, 360, fill=ink, width=int(w * 1.5)); d.line([(x + r * .3, y - r * .15), (x + r * .3, y + r * .55)], fill=ink, width=int(w * 1.5)); d.polygon([(x - r * .3, y + r * .5), (x - r * .58, y - r * .02), (x - r * .02, y - r * .02)], fill=ink)
    elif way in "\\%": s = 1 if way == "\\" else -1; d.line([(x - s * r * .4, y - r * .4), (x + s * r * .15, y + r * .15)], fill=ink, width=int(w * 1.6)); d.polygon([(x + s * r * .5, y + r * .5), (x + s * r * .4, y - r * .12), (x - s * r * .12, y + r * .4)], fill=ink)


def sign_sheet():
    img = Image.new("RGBA", (COLS * CELL, 4 * CELL), (0, 0, 0, 0)); d = ImageDraw.Draw(img); assert len(FACES) <= COLS * 4
    for k, (shape, text) in enumerate(FACES):
        x, y = k % COLS * CELL, k // COLS * CELL; c = (x + 64, y + 64); r = 61
        if shape == "ring": d.ellipse((c[0] - r, c[1] - r, c[0] + r, c[1] + r), fill=RED); d.ellipse((c[0] - r * .8, c[1] - r * .8, c[0] + r * .8, c[1] + r * .8), fill=WHITE)
        elif shape == "stop": a = np.arange(8) * np.pi / 4 + np.pi / 8; d.polygon([(c[0] + np.cos(t) * r, c[1] + np.sin(t) * r) for t in a], fill=WHITE); d.polygon([(c[0] + np.cos(t) * r * .93, c[1] + np.sin(t) * r * .93) for t in a], fill=RED)
        elif shape == "yield": d.polygon([(x + 3, y + 10), (x + 125, y + 10), (x + 64, y + 120)], fill=RED); d.polygon([(x + 25, y + 23), (x + 103, y + 23), (x + 64, y + 95)], fill=WHITE)
        elif shape == "diamond": d.polygon([(c[0], c[1] - r), (c[0] + r, c[1]), (c[0], c[1] + r), (c[0] - r, c[1])], fill=BLACK); d.polygon([(c[0], c[1] - r * .92), (c[0] + r * .92, c[1]), (c[0], c[1] + r * .92), (c[0] - r * .92, c[1])], fill=YELLOW)
        core = text.rstrip("/X") if text not in ("X",) else text; ink = WHITE if shape == "stop" else BLACK
        if core and core in "<>^U\\%": arrow(d, c, r * .8, core, ink)
        elif core == "P": d.ellipse((c[0] - 7, c[1] - 38, c[0] + 7, c[1] - 24), fill=BLACK); d.line([(c[0], c[1] - 22), (c[0], c[1] + 6)], fill=BLACK, width=9); d.line([(c[0] - 14, c[1] + 34), (c[0], c[1] + 4), (c[0] + 14, c[1] + 34)], fill=BLACK, width=7); d.line([(c[0] - 15, c[1] - 6), (c[0], c[1] - 16), (c[0] + 15, c[1] - 4)], fill=BLACK, width=6)
        elif core == "S": [d.ellipse((c[0] - 9, c[1] - 32 + i * 22, c[0] + 9, c[1] - 14 + i * 22), fill=q) for i, q in enumerate((RED, (240, 150, 20), (30, 150, 70)))]
        elif core == "~": d.pieslice((c[0] - 34, c[1] - 14, c[0] + 34, c[1] + 44), 180, 360, fill=BLACK)
        elif core: f = font(76 if len(core) == 1 else 62 if len(core) == 2 else 38); b = d.textbbox((0, 0), core, f); d.text((c[0] - (b[0] + b[2]) / 2, c[1] - (b[1] + b[3]) / 2), core, ink, f)
        if text.endswith(("/", "X")): d.line([(c[0] - r * .6, c[1] - r * .6), (c[0] + r * .6, c[1] + r * .6)], fill=RED, width=11)
        if text.endswith("X"): d.line([(c[0] + r * .6, c[1] - r * .6), (c[0] - r * .6, c[1] + r * .6)], fill=RED, width=11)
    return img


def decal_sheet():
    """Manhole, drain, PARE and patch, side by side."""
    img = Image.new("RGBA", (1024, 256), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.ellipse((6, 6, 250, 250), fill=(74, 74, 76, 255)); d.ellipse((22, 22, 234, 234), fill=(48, 48, 50, 255)); [d.line((34, y, 222, y), fill=(82, 82, 84, 255), width=5) for y in range(48, 216, 22) if abs(y - 128) < 90]
    d.rectangle((262, 40, 506, 216), fill=(92, 92, 92, 255)); [d.rectangle((x, 56, x + 12, 200), fill=(14, 14, 16, 255)) for x in range(276, 494, 26)]
    f = font(150); b = d.textbbox((0, 0), "PARE", f); t = Image.new("RGBA", (b[2], b[3] + 10), (0, 0, 0, 0)); ImageDraw.Draw(t).text((0, 0), "PARE", (228, 228, 222, 255), f); img.paste(t.crop((b[0], b[1], b[2], b[3])).resize((500, 250)), (518, 3))
    return img


def boards():
    """Every board there is a picture of: those over the street and the names of viaducts."""
    return survey.things("boards") + [{"rows": [{"back": "#1d4f9c", "lines": b["lines"]}]} for o in survey.things("bridges") for b in o.get("boards", [])]


def board_place(lines):
    """Where the picture with these words is on the sheet of boards."""
    Q = boards(); k = next(i for i, q in enumerate(Q) if q["rows"][0]["lines"] == lines); rows = (len(Q) + 1) // 2; u, v = k % 2 / 2, k // 2 / rows; return u + .002, v + .002 / rows, u + .498, v + (1 - .004) / rows


def board_sheet():
    """The boards over the street, 512 x 256 each: coloured rows with two lines of words and perhaps an arrow."""
    Q = boards(); img = Image.new("RGB", (1024, 256 * max(1, (len(Q) + 1) // 2)), (60, 60, 60)); d = ImageDraw.Draw(img)
    for k, q in enumerate(Q):
        x, y, h = k % 2 * 512, k // 2 * 256, 256 // len(q["rows"])
        for i, r in enumerate(q["rows"]):
            d.rectangle((x, y + i * h, x + 511, y + i * h + h - 1), fill=r["back"], outline=r.get("ink", WHITE), width=5); ink = r.get("ink", WHITE); step = (h - 20) / len(r["lines"]); way = r.get("arrow"); icon = r.get("icon")
            if icon == "bus":  # bus lane: blue bus, one word, arrow to the lane
                c = x + 256; d.rectangle((c - 52, y + 18, c + 52, y + 122), fill=BLUE); d.rounded_rectangle((c - 32, y + 32, c + 32, y + 100), 9, fill=WHITE); d.rectangle((c - 24, y + 44, c + 24, y + 72), fill=BLUE); [d.ellipse((c + e - 6, y + 80, c + e + 6, y + 92), fill=BLUE) for e in (-20, 20)]; [d.rectangle((c + e - 6, y + 98, c + e + 6, y + 110), fill=WHITE) for e in (-20, 20)]
                d.text((c, y + 158), r["lines"][0], ink, font(50), anchor="mm"); d.line((c, y + 192, c, y + 216), fill=ink, width=16); d.polygon([(c - 32, y + 212), (c + 32, y + 212), (c, y + 246)], fill=ink); continue
            if icon:  # speed limit in its ring, words beside it
                c = (x + 108, y + i * h + h / 2); d.ellipse((c[0] - 84, c[1] - 84, c[0] + 84, c[1] + 84), fill=RED); d.ellipse((c[0] - 66, c[1] - 66, c[0] + 66, c[1] + 66), fill=WHITE); d.text(c, icon, BLACK, font(80), anchor="mm")
                for j, text in enumerate(r["lines"]): d.text((x + 352, c[1] + 62 * (j - (len(r["lines"]) - 1) / 2)), text, ink, font(44 if len(text) < 12 else 38), anchor="mm")
                continue
            if way: arrow(d, (x + (446 if way == ">" else 66), y + i * h + h / 2), 50, way, ink)
            for j, text in enumerate(r["lines"]):
                s = 46; room = 490 - (110 if way else 0)
                while d.textlength(text, font(s)) > room: s -= 2
                d.text((x + (116 if way and way != ">" else 18), y + i * h + 8 + step * (j + .5)), text, ink, font(s), anchor="lm")
    return img


FOUNTAIN = """
basin = cyl(5.5, .7, segs=40) | cut(cyl(5.1, .6, segs=40), at=(0, 0, .3)) | move(0, 0, .35) | mat("stone")
rim = torus(5.3, .14, segs=40, rings=8) | move(0, 0, .72) | mat("cream")
water = cyl(5.1, .05, segs=40) | move(0, 0, .52) | mat("lightblue")
bowl = revolve([(0, .3), (.55, .3), (.35, .7), (.35, 1.4), (1.5, 1.75), (1.6, 1.9), (.3, 1.8), (.22, 2.5), (.8, 2.7), (.85, 2.8), (0, 2.75)], segs=28) | mat("stone")
jets = [tube([(.9 * cos(i), .9 * sin(i), 1.9), (2.0 * cos(i), 2.0 * sin(i), 2.3), (3.1 * cos(i), 3.1 * sin(i), .55)], r=.03) for i in range(6)] | mat("white")
"""
OBELISK = """
steps = box(4, 4, .3, at=(0, 0, .15)) | add(box(3, 3, .3, at=(0, 0, .45))) | mat("grey")
base = box(1.8, 1.8, 1.5, at=(0, 0, 1.35)) | mat("stone")
shaft = loft([(2.1, [(-.6,-.6),(.6,-.6),(.6,.6),(-.6,.6)]), (9.4, [(-.36,-.36),(.36,-.36),(.36,.36),(-.36,.36)]), (10.2, [(-.02,-.02),(.02,-.02),(.02,.02),(-.02,.02)])]) | mat("stone")
plate = box(.9, .06, .7, at=(0, -.92, 1.4)) | mat("dark")
"""
MONUMENT = 'slab = loft([(0, [(-.95,-.45),(.95,-.45),(.95,.45),(-.95,.45)]), (4.6, [(-.38,-.3),(.38,-.3),(.38,.3),(-.38,.3)])]) | mat("white")\nfoot = box(2.3, 1.3, .2, at=(0, 0, .1)) | mat("stone")'
FLAGPOLE = 'pole = cyl(.055, 9, segs=8) | move(0, 0, 4.5) | mat("steel")'
PLANTER = 'low = box(2.0, 1.1, .35, at=(-1.5, 0, .17)) | add(box(2.4, 1.1, .6, at=(.7, 0, .3))) | mat("COLOUR")\nplants = box(1.7, .8, .2, at=(-1.5, 0, .4)) | add(box(2.1, .8, .2, at=(.7, 0, .65))) | mat("green")'
BUST = 'base = box(.7, .7, 1.6, at=(0, 0, .8)) | mat("stone")\nhead = sphere(.19, segs=14, rings=10) | move(0, 0, 2.15) | add(revolve([(0, 0), (.32, 0), (.34, .2), (.12, .4), (0, .42)], segs=14) | move(0, 0, 1.6)) | mat("dark")'
GLOBES = 'post = cyl(.06, 4.2, segs=8) | move(0, 0, 2.1) | add(cyl(.14, .5, segs=8) | move(0, 0, .25)) | add(box(1.3, .06, .06, at=(0, 0, 3.95))) | mat("dark")\nball = [sphere(.2, segs=12, rings=8) | move(p, 0, 4.2) for p in [-.6, .6]] | mat("white")'
CABINET = 'box1 = box(.7, .42, 1.35, at=(0, 0, .72)) | mat("grey")\nline = box(.02, .44, 1.2, at=(0, 0, .74)) | mat("dark")\nfoot = box(.8, .5, .1, at=(0, 0, .05)) | mat("stone")'
MAIL = 'body = box(.5, .42, .8, at=(0, 0, 1.1)) | mat("gold")\nslot = box(.34, .44, .05, at=(0, 0, 1.3)) | mat("dark")\nleg = box(.1, .1, .7, at=(0, 0, .35)) | mat("dark")'
HYDRANT = 'body = cyl(.12, .7, segs=10) | move(0, 0, .35) | add(sphere(.13, segs=10, rings=6) | move(0, 0, .72)) | add(cyl(.06, .42, segs=8, axis=x) | move(0, 0, .5)) | mat("red")'
RANK = 'post = [cyl(.05, 2.6, segs=8) | move(p, 0, 1.3) for p in [-2.2, 2.2]] | mat("steel")\nroof = box(5.2, 2.2, .12, at=(0, 0, 2.65)) | mat("blue")\nboard = box(1.6, .08, .5, at=(0, -1.06, 2.95)) | mat("gold")'


# "EU (heart) SJC" beside the church of São Benedito: bars (x from the middle, bottom, width, height) of each colour
_bars = lambda name, ink, B: f"{name} = " + " | add(".join(f"box({w}, .4, {h}, at=({x + w / 2:.3f}, 0, {y + h / 2:.3f}))" + ")" * (i > 0) for i, (x, y, w, h) in enumerate(B)) + f' | mat("{ink}")\n'
LETTERS = _bars("eu", "yellow", [(-3.6, 0, .32, 1.9), (-3.6, 0, 1.0, .34), (-3.6, .78, .85, .32), (-3.6, 1.56, 1.0, .34), (-2.4, .15, .32, 1.75), (-1.6, .15, .32, 1.75), (-2.3, 0, .92, .34)]) + _bars("sjc", "lightblue", [(.62, 0, .95, .34), (.62, .78, .95, .32), (.62, 1.56, .95, .34), (.62, .8, .32, 1.05), (1.25, .05, .32, 1.0), (1.72, 0, .75, .34), (2.15, .05, .32, 1.85), (1.72, .05, .3, .6), (2.65, .05, .32, 1.8), (2.65, 0, .95, .34), (2.65, 1.56, .95, .34)]) + 'heart = loft([(.1, [(-.04,-.2),(.04,-.2),(.04,.2),(-.04,.2)]), (1.2, [(-.8,-.2),(.8,-.2),(.8,.2),(-.8,.2)])]) | add(cyl(.42, .4, segs=20, axis=y) | move(-.4, 0, 1.3)) | add(cyl(.42, .4, segs=20, axis=y) | move(.4, 0, 1.3)) | move(-.35, 0, 0) | mat("red")\n'


def build(kit, L, data, net, G, road, m):
    """Returns the texture sheets it needs."""
    area = net["region"]; D = detail.load(data, area)
    if not D: return {}
    B = Batch(m); shapely.prepare(road); count = {}; S = [l for l in L if not l["connector"] and not l["road"]["layer"] and length(l["p"])[-1] > 6]; P, Dn, W, R = [], [], [], []
    for l in S:
        q, d, r, _ = along(l["p"], np.arange(.5, length(l["p"])[-1], 1.5)); P.append(q); Dn.append(d); W.append(np.full(len(q), edge(l))); R.append(np.full(len(q), l["right"] is None))
    P, Dn, W, R = np.vstack(P), np.vstack(Dn), np.concatenate(W), np.concatenate(R); every, kerb = cKDTree(P[:, :2]), cKDTree(P[R, :2]); PK, DK, WK = P[R], Dn[R], W[R]

    def beside(q, off, far=11):
        """Move points to the footway: positions, direction of the nearest lane, side of it they stand on, height."""
        if not len(q): return (np.zeros((0, 2)),) * 3 + (np.zeros(0),)
        d, i = kerb.query(q); ok = d < far; q, i = q[ok], i[ok]; r = np.c_[-DK[i][:, 1], DK[i][:, 0]]; side = np.where(((q - PK[i, :2]) * r).sum(1) >= 0, 1, -1)
        for _ in range(14):  # step outwards until off the carriageway
            on = shapely.contains_xy(road, *q.T)
            if not on.any(): break
            q = np.where(on[:, None], q + r * side[:, None] * .5, q)
        on = shapely.contains_xy(road, *q.T); edge_ = shapely.distance(shapely.points(q), road); q = np.where((edge_ > off + .6)[:, None], q - r * (side * (edge_ - off))[:, None], q); keep = ~on & ~shapely.contains_xy(road, *q.T); return q[keep], DK[i][keep], (r * side[:, None])[keep], G(*q[keep].T) + .14 if keep.any() else np.zeros(0)

    taken = []; n = 0
    for name, what in SIGNS.items():
        q, d, r, y = beside(detail.points(data, area, name), .45); k = FACES.index(what); u, v = k % COLS / COLS, k // COLS / 4; e = .004
        for i in range(len(q)):
            twin = next((t for t in taken if np.hypot(*(t[0] - q[i])) < 2.2), None); low = 2.15 if twin is None else twin[1] + .72
            if low > 3.2: continue
            if twin is None and road.intersects(shapely.Point(q[i]).buffer(.3)): continue
            if twin is None: from_box(B, q[i], d[i], .03, .03, y[i] - .2, y[i] + 2.95, 250, "steel")
            else: twin[1] = low
            c = q[i] - d[i] * .05; face(B, ("roadsigns", "VIS", 1, 250), c, y[i] + low, y[i] + low + .68, np.array([-d[i][1], d[i][0]]), .34, d[i], (u + e, v + e, u + 1 / COLS - e, v + .25 - e), 0, False); face(B, ("signbacks", "VIS", 1, 250), c + d[i] * .012, y[i] + low + .05, y[i] + low + .63, np.array([d[i][1], -d[i][0]]), .29, -d[i], (0, 0, 1, 1), 0, False)
            if twin is None: taken.append([q[i], low])
            n += 1
    count["traffic signs"] = n
    far = lambda q, reach: every.query(q)[0] < reach if len(q) else np.zeros(0, bool)
    for name, k in ARROWS.items():
        q = detail.points(data, area, f"marking--discrete--arrow--{name}"); q = q[far(q, 2.6)]
        if len(q): i = every.query(q)[1]; d = Dn[i]; flat(B, ("arrows", "VIS", 1, 250), P[i] - np.c_[d * 2.5, np.zeros(len(d))], d, np.c_[-d[:, 1], d[:, 0]], .75, 5, .022, (k / 8, 0, (k + 1) / 8, 1)); count["arrows"] = count.get("arrows", 0) + len(q)
    def decal(kinds, half, long, uv, reach, middle=False):
        q = detail.points(data, area, *kinds); q = q[far(q, reach)]
        if not len(q): return 0
        i = every.query(q)[1]; d = Dn[i]; p = np.c_[P[i, :2] if middle else q, P[i, 2]] - np.c_[d * long / 2, np.zeros(len(d))]; flat(B, ("decals", "VIS", 1, 250), p, d, np.c_[-d[:, 1], d[:, 0]], half, long, .024, uv); return len(q)
    count["manholes"] = decal(("object--manhole",), .34, .68, (.005, .02, .245, .98), 4); count["drains"] = decal(("object--catch-basin",), .45, .5, (.255, .15, .495, .85), 5); count["PARE"] = decal(("marking--discrete--text--stop",), 1.25, 2.6, (.505, .01, .995, .99), 3, True)
    for name, kind, script, off, lod in (("junction boxes", "object--junction-box", CABINET, .7, 200), ("bins", "object--trash-can", props.BIN, .5, 120), ("mailboxes", "object--mailbox", MAIL, .7, 150), ("hydrants", "object--fire-hydrant", HYDRANT, .5, 120)):
        q, d, r, y = beside(detail.points(data, area, kind), off); q, ok = props.fits(road, q, r, .4, .4) if len(q) else (q, np.zeros(0, bool)); count[name] = props.scatter(kit, script, q[ok], r[ok], y[ok], lod) if ok.any() else 0
    q, d, r, y = beside(detail.points(data, area, "object--cctv-camera"), .6)
    for i in range(len(q)):
        f = np.linspace(0, np.pi / 2, 6); b = q[i] - r[i] * (1.4 * (1 - np.cos(f)))[:, None]; pipe(B, ("steel", "VIS", 1, 300), np.vstack([[q[i][0], y[i] - .3, q[i][1]], np.c_[b[:, 0], y[i] + 4.6 + 1.3 * np.sin(f), b[:, 1]], [q[i][0] - r[i][0] * 2.4, y[i] + 5.95, q[i][1] - r[i][1] * 2.4]]), .06); from_box(B, q[i] - r[i] * 2.4, d[i], .22, .08, y[i] + 5.7, y[i] + 5.9, 250, "ac")
    count["cameras"] = len(q)
    Q = survey.things("boards")
    for k, o in enumerate(Q):  # on an arm from the kerb, towards the drivers
        q, d, r, y = beside(np.array([[o["x"], o["z"]]], float), .5)
        if not len(q): continue
        q, d, r, y = q[0], d[0], r[0], y[0]; f = np.linspace(0, np.pi / 2, 7)
        if "heading" in o: t = np.radians(o["heading"]); d = np.array([np.sin(t), -np.cos(t)]); r = np.array([-d[1], d[0]]) * (1 if o.get("side") != "left" else -1)  # where its drivers are going: needed on a median, between two directions
        top = o["bottom"] + .9; a = q - r * (1.6 * (1 - np.cos(f)))[:, None]; out_ = q - r * o["reach"]; c = out_ - d * .09; w, h = o["width"], o["width"] / 2; rows = (len(boards()) + 1) // 2; u, v = k % 2 / 2, k // 2 / rows
        if not o["reach"]: pipe(B, ("steel", "VIS", 1, 400), np.array([[q[0], y - .3, q[1]], [q[0], y + o["bottom"] + h, q[1]]]), .04)  # a small sign on its own post
        else: pipe(B, ("steel", "VIS", 1, 400), np.vstack([[q[0], y - .3, q[1]], np.c_[a[:, 0], y + top - 1.3 + 1.3 * np.sin(f), a[:, 1]], [out_[0] - r[0] * w * .3, y + top, out_[1] - r[1] * w * .3]]), .085)
        side = np.array([-d[1], d[0]]); face(B, ("boards", "VIS", 1, 400), c, y + o["bottom"], y + o["bottom"] + h, side, w / 2, d, (u + .002, v + .002 / rows, u + .498, v + (1 - .004) / rows), 0, False); face(B, ("signbacks", "VIS", 1, 400), c + d * .03, y + o["bottom"], y + o["bottom"] + h, -side, w / 2, -d, (0, 0, 1, 1), 0, False)
    count["boards"] = len(Q)
    for o in survey.things("boxes"):  # yellow lines: a frame, and two sets of slanted ones
        t = np.radians(o["heading"]); d = np.array([np.sin(t), -np.cos(t)]); r = np.array([-d[1], d[0]]); w, l = o["width"] / 2, o["length"] / 2; C = np.array([o["x"], o["z"]]); frame = shapely.box(-w, -l, w, l); edge_ = shapely.get_coordinates(frame.exterior); lines = [shapely.LineString(s) for s in zip(edge_[:-1], edge_[1:])]
        for e in np.arange(-w - l, w + l, 1.9): lines += [shapely.LineString([(e - l, -l), (e + l, l)]), shapely.LineString([(e + l, -l), (e - l, l)])]
        for s in lines:
            s = s.intersection(frame)
            if s.length < .3 or s.geom_type != "LineString": continue
            p = shapely.get_coordinates(s.segmentize(1.2)); p, e = p[:-1], np.diff(p, axis=0); n = np.hypot(*e.T); ok = n > .01; p, e, n = p[ok], e[ok], n[ok]; W = lambda v: v[:, :1] * r + v[:, 1:] * d; q = C + W(p); a = W(e / n[:, None]); b = np.c_[-a[:, 1], a[:, 0]] * .07; c4 = [q - b, q + b, q + a * n[:, None] + b, q + a * n[:, None] - b]
            B.add(("marks", "VIS", 1, 250), *(np.c_[c[:, 0], G(*c.T) + .022, c[:, 1]] for c in c4), [np.tile(kit.colour("gold"), (len(q), 1))] * 4, np.tile([0, 1.0, 0], (len(q), 1)))
    count["boxes"] = len(survey.things("boxes"))
    for o in survey.things("rails"):  # green posts, a handrail and thin bars
        p = shapely.get_coordinates(shapely.LineString(o["line"]).segmentize(2.0)); y = G(*p.T) + .14; a = np.diff(p, axis=0); a /= np.hypot(*a.T)[:, None]; a = np.vstack([a, a[-1]])
        for q, d, h in zip(p, a, y): from_box(B, q, d, .035, .035, h - .3, h + 1.12, 250, "railing")
        for h, r in ((1.12, .03), (.85, .012), (.6, .012), (.35, .012), (.12, .012)): pipe(B, ("railing", "VIS", 1, 300 if h > 1 else 150), np.c_[p[:, 0], y + h, p[:, 1]], r, 4)
    for o in survey.things("planters"):
        t = np.radians(o["heading"]); d = np.array([[np.sin(t), -np.cos(t)]]); q = np.array([[o["x"], o["z"]]], float); props.scatter(kit, PLANTER.replace("COLOUR", o["colour"]), q, d, G(*q.T) + .1, 250)
    for kind, script, lod in (("monuments", MONUMENT, 400), ("flagpoles", FLAGPOLE, 300)):
        for o in survey.things(kind):
            t = np.radians(o.get("heading", 0)); q = np.array([[o["x"], o["z"]]], float); props.scatter(kit, script, q, np.array([[np.sin(t), -np.cos(t)]]), G(*q.T) + .1, lod)
    at_ = lambda f: np.array([p.mean(0) for _, k, t, p in D["osm"] if f(t)]).reshape(-1, 2); north = lambda q: np.tile([0., 1.], (len(q), 1)); put = lambda s, q, lod: props.scatter(kit, s, q, north(q), G(*q.T) + .1, lod) if len(q) else 0
    q = at_(lambda t: t.get("amenity") == "fountain"); own = [detail.polygon(p) for i, _, _, p in D["osm"] if i == parks.ARANHA]; q = q[[not any(P.contains(shapely.Point(v)) for P in own) for v in q]] if len(q) else q; room = shapely.distance(shapely.points(q), road) if len(q) else q; count["fountains"] = put(FOUNTAIN, q[room > 7.5], 400) if len(q) else 0; count["obelisks"] = put(OBELISK, at_(lambda t: t.get("historic") == "monument"), 500); count["busts"] = put(BUST, at_(lambda t: t.get("artwork_type") in ("statue", "bust")), 200)
    if area == "centro": q = np.array([[-1201., -1549.]]); props.scatter(kit, LETTERS, q, np.array([[-.95, .31]]), G(*q.T) + .1, 400)
    q, d, r, y = beside(at_(lambda t: t.get("amenity") == "taxi"), 1.4, 30); q, ok = props.fits(road, q, r, 2.7, 1.2); count["taxi ranks"] = props.scatter(kit, RANK, q[ok], r[ok], G(*q[ok].T) + .14, 250) if ok.any() else 0
    lamps = walls = 0
    for _, k, t, p in D["osm"]:  # gardens of the squares: low brick edge with openings, and lamps with two globes
        if t.get("leisure") != "park" or not t.get("name", "").startswith("Praça") or k != "way": continue
        g = detail.polygon(p); inner = g.buffer(-5.8 if g.area > 6000 else -2.5)
        for a in shapely.get_parts(inner):
            if a.area < 60: continue
            c = shapely.get_coordinates(a.exterior.segmentize(3.0)); s, e = c[:-1], c[1:]; v = e - s; l = np.hypot(*v.T); keep = (np.arange(len(s)) % 9 < 7) & (l > .3) & (shapely.distance(shapely.linestrings(np.stack([s, e], 1)), road) > .5); y = G(*((s + e) / 2).T)
            for i in np.flatnonzero(keep): from_box(B, (s[i] + e[i]) / 2, v[i] / l[i], l[i] / 2 + .02, .13, y[i] - .3, y[i] + .52, 250, "brickwork"); walls += 1
            h = shapely.get_coordinates(a.buffer(-3).exterior.segmentize(20)) if a.buffer(-3).geom_type == "Polygon" and not a.buffer(-3).is_empty else np.zeros((0, 2)); h = h[:-1:1] if len(h) else h; h = h[detail.spread(h, 16)] if len(h) else h; h = h[shapely.distance(shapely.points(h), road) > 1.2] if len(h) else h; lamps += put(GLOBES, h, 250) if len(h) else 0
    count["garden walls"], count["garden lamps"] = walls, lamps
    B.flush(); print("roadside:", count); return {"roadsigns": sign_sheet(), "decals": decal_sheet(), "boards": board_sheet()}


if __name__ == "__main__":
    import sys
    a = Image.new("RGB", (1024, 780), (110, 130, 150)); s = sign_sheet(); a.paste(s, (0, 0), s); s = decal_sheet(); a.paste(s, (0, 518), s); a.save(sys.argv[1])
