"""Towers make the skyline: show each one whole, from two sides, in street photos taken 30 to 160 m away.

python -X utf8 tools/towers.py AREA NAME [ID,ID,...]     sheets D:/ac-sjc/photos/towers_NAME_1.jpg ...; without numbers: all of 8 storeys or more that have no facts yet

Above each picture: building number, mapped storeys, photo, compass direction the seen side looks to (for "facade:bare"). The yellow frame is the map's outline with its mapped height: count storeys when the tower ends elsewhere.
"""
import json, math, pickle, sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import shapely
from PIL import Image, ImageDraw

import photos
from photos import WORK
import detail, surface, survey

area, name, *ids = sys.argv[1:]; ids = {int(i) for i in ids[0].split(",")} if ids else None; net = pickle.load(open(WORK / f"build/{area}/heights.pkl", "rb")); surface.settle(net); G = surface.Ground(net); known = survey.facts("buildings")
T = {}
for i, k, t, p in detail.load(str(WORK / "data"), area)["osm"]:
    try: lv = float(known.get(str(i), {}).get("building:levels") or t.get("building:levels") or 0)
    except ValueError: continue
    if "building" in t and len(p) > 3 and lv >= (3 if ids and i in ids else 6): T[i] = (detail.polygon(p), lv)
want = [i for i in T if (i in ids if ids else T[i][1] >= 8 and not known.get(str(i), {}).get("facade"))]; want.sort(key=lambda i: (round(T[i][0].centroid.x / 300), T[i][0].centroid.y)); tree = shapely.STRtree([T[i][0] for i in T]); order = list(T)


def best(b):
    P, lv = T[b]; c = np.array(P.centroid.coords[0]); ring = shapely.get_coordinates(P.exterior); y0 = float(G(*c[:, None])[0]); h = lv * 3 + 2; got = []
    for dx, dz in ((0, 0), (80, 0), (-80, 0), (0, 80), (0, -80)):
        for i in photos.near(*(c + (dx, dz)), 75):
            p = np.array([i["x"], i["z"]]); r = np.hypot(*(c - p))
            if not 30 < r < 165 or not 8 < (i["captured_at"] / 3.6e6 - 3) % 24 < 17: continue
            i = {**i, "p": p, "y": float(G(*p[:, None])[0]) + 1.5}; q, z = photos.project(i, np.r_[np.c_[ring[:, 0], np.full(len(ring), y0 + 6), ring[:, 1]], np.c_[ring[:, 0], np.full(len(ring), y0 + h), ring[:, 1]]])
            if (z < 5).any() or q.min() < -.02 or q.max() > 1.02: continue
            if any(order[j] != b and T[order[j]][1] > .5 * lv for j in tree.query(shapely.LineString([p, c]), predicate="intersects")): continue
            got.append((np.ptp(q[:, 1]) * i["height"] * min(1, 2048 / i["width"]), i, q, math.degrees(math.atan2(*(p - c) * (1, -1))) % 360))
    got.sort(key=lambda g: -g[0]); two = got[:1]; two += [g for g in got if two and abs((g[3] - two[0][3] + 180) % 360 - 180) > 50][:1]; return b, two


R = list(ThreadPoolExecutor(4).map(best, want)); seen = [(b, g) for b, two in R for g in two]; print("not seen:", *[b for b, two in R if not two]); W, H = 380, 480
for s in range(0, len(seen), 15):
    S = Image.new("RGB", (5 * W, 3 * (H + 16))); d = ImageDraw.Draw(S)
    for n, (b, (_, i, q, to)) in enumerate(seen[s:s + 15]):
        m = photos.bright(Image.open(photos.fetch(i["id"])).convert("RGB")); w, h = m.size; q = q * (w, h); ImageDraw.Draw(m).line([tuple(v) for v in shapely.get_coordinates(shapely.MultiPoint(q).convex_hull.exterior)], fill="yellow"); pad = .2 * np.ptp(q[:, 1]); m = m.crop((int(max(0, q[:, 0].min() - pad)), int(max(0, q[:, 1].min() - pad)), int(min(w, q[:, 0].max() + pad)), int(min(h, q[:, 1].max() + pad))))
        f = min((W - 6) / m.width, H / m.height); m = m.resize((int(m.width * f), int(m.height * f)), Image.LANCZOS); x, y = n % 5 * W, n // 5 * (H + 16); S.paste(m, (x, y + 15)); d.text((x + 2, y + 2), f"{b} {T[b][1]:.0f} st {i['id']} side {to:.0f}", fill="yellow")
    f = WORK / f"photos/towers_{name}_{s // 15 + 1}.jpg"; S.save(f, quality=88); print(f)
