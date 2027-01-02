"""Boards over the street (directions, bus lanes, speed control) that the photos recognised: cut each one out, big enough to read, for `boards` in survey/AREA/things.json.

python -X utf8 tools/boards.py AREA [WHERE ...]     sheets D:/ac-sjc/photos/boards_1.jpg ... and the list D:/ac-sjc/photos/boards.json (place, road, photos with the direction they look)

WHERE limits it to streets by a part of their name ("nove de julho", accents do not matter) or to a box x0,z0,x1,z1; without it the whole area is asked for, which takes long.

The cross is where the board should be, often 10 m off; boards already in things.json are left out. Each has two pictures taken driving in opposite ways where there are such photos, as nothing tells which side is written on, else from near and from far.
"""
import json, math, pickle, re, sys, unicodedata
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

import photos
from photos import WORK
import detail, surface, survey

plain = lambda s: unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
area = sys.argv[1]; boxes = [[float(v) for v in a.split(",")] for a in sys.argv[2:] if re.fullmatch(r"-?[\d.]+(,-?[\d.]+){3}", a)]; names = [plain(a) for a in sys.argv[2:] if a.count(",") != 3]; net = pickle.load(open(WORK / f"build/{area}/heights.pkl", "rb")); surface.settle(net); G = surface.Ground(net)
P = detail.points(str(WORK / "data"), area, "information--general-directions--g1", "regulatory--trams-and-buses-only--g1"); left = np.ones(len(P), bool); Q = []
for n, near in enumerate(cKDTree(P).query_ball_point(P, 9)):  # one board is often seen as several
    if left[n]: Q.append(P[near].mean(0)); left[near] = False
xz = np.vstack([c["xz"] for c in net["chains"]]); way = np.concatenate([np.array([w for w, _ in c["owner"]])[c["seg"]] if len(c["seg"]) == len(c["xz"]) else np.r_[np.array([w for w, _ in c["owner"]])[c["seg"]], c["owner"][-1][0]] for c in net["chains"]]); road = cKDTree(xz)
have = [(b["x"], b["z"]) for b in survey.things("boards")] + [(b["x"], b["z"]) for o in survey.things("bridges") for b in o.get("boards", [])]


def seen(q):
    """The board at a place, as its place, its road and a look at it from each side."""
    d, k = road.query(q)
    if d > 14 or have and min(math.hypot(q[0] - a, q[1] - b) for a, b in have) < 12: return
    name = net["ways"][way[k]]["road"]["name"] or ""
    if len(sys.argv) > 2 and not any(n in plain(name) for n in names) and not any(x0 <= q[0] <= x1 and z0 <= q[1] <= z1 for x0, z0, x1, z1 in boxes): return
    got = []
    for i in photos.near(*q, 60):
        p = np.array([i["x"], i["z"]]); r = math.hypot(*(q - p)); i = {**i, "p": p, "y": float(G(*p[:, None])[0]) + 1.5}
        if not 9 < r < 55: continue
        uv, z = photos.project(i, np.array([[q[0], float(G(*q[:, None])[0]) + 5, q[1]]])); a = math.degrees(math.atan2(q[0] - p[0], p[1] - q[1])) % 360
        if z[0] > 6 and (uv > .04).all() and (uv < .96).all(): got.append((r, i, uv[0], a))
    if not got: return
    got.sort(key=lambda g: abs(g[0] - 24) + 25 * (not 8 < (g[1]["captured_at"] / 3.6e6 - 3) % 24 < 17) + 12 * (g[1]["captured_at"] < 1.6e12)); one = got[0]; turn = lambda g: abs((g[3] - one[3] + 180) % 360 - 180)  # in daylight, and not too old
    two = next((g for g in got if turn(g) > 130), None) or next((g for g in got if abs(g[0] - one[0]) > 9), None); return q, name, [g for g in (one, two) if g]


out = [o for o in ThreadPoolExecutor(4).map(seen, Q) if o]; list(ThreadPoolExecutor(4).map(photos.fetch, {g[1]["id"] for o in out for g in o[2]}))
out.sort(key=lambda o: (o[1], o[0][0])); W, H, N = 500, 375, 8; notes = []
for s in range(0, len(out), N):
    S = Image.new("RGB", (4 * W, N // 2 * (H + 16))); d = ImageDraw.Draw(S)
    for n, (q, name, two) in enumerate(out[s:s + N]):
        for c, (r, i, uv, a) in enumerate(two):
            m = photos.bright(Image.open(photos.fetch(i["id"])).convert("RGB")); w, h = m.size; half = min(.55 * w * 8 / r, .3 * w); x, y = uv * (w, h); m = m.crop((int(x - half), int(y - half * H / W), int(x + half), int(y + half * H / W))).resize((W - 4, H), Image.LANCZOS)
            X, Y = (n % 2 * 2 + c) * W, n // 2 * (H + 16); S.paste(m, (X, Y + 16)); d.text((X + 2, Y + 3), plain(f"{s + n} {name[:24]} {i['id']} {r:.0f} m to {a:.0f}"), fill="yellow"); e = X + W // 2, Y + 16 + H // 2; d.line((e[0] - 8, e[1], e[0] + 8, e[1]), fill="yellow"); d.line((e[0], e[1] - 8, e[0], e[1] + 8), fill="yellow")
        notes.append({"n": s + n, "x": round(float(q[0]), 1), "z": round(float(q[1]), 1), "road": name, "photos": [[g[1]["id"], round(g[3])] for g in two]})
    f = WORK / f"photos/boards_{s // N + 1}.jpg"; S.save(f, quality=90); print(f, flush=True)
(WORK / "photos/boards.json").write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf8"); print(len(out), "boards of", len(Q))
