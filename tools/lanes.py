"""How many lanes has a street really? The road of street photos seen from straight above, with a grid of metres.

python -X utf8 tools/lanes.py AREA gaps                  one-way main streets whose lanes the map does not give, longest first: their width is a guess
python -X utf8 tools/lanes.py AREA OUT.jpg "STREET" ...   up to 8 places along each street; 6 to 24 m in front of the car, 20 m wide, the car in the middle at the bottom

Lanes are 2.8 to 3.5 m. What is read goes to survey/AREA/streets.json: {"WAY": {"lanes": "3", "_photo": "..."}}; the roads need a build without "models" then.
Level ground is assumed: on a slope the metres are some 10 % off, the number of lanes is not. Shadows and wet roads hide the lines: trust several places.
"""
import json, math, pickle, sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw

import photos
from photos import WORK

area, out, *names = sys.argv[1:]; net = pickle.load(open(WORK / f"build/{area}/heights.pkl", "rb")); M = 15  # pixels a metre


def street(name):
    P, D = [], []
    for c in net["chains"]:
        k = np.flatnonzero(np.array([net["ways"][w]["road"]["name"] == name for w, _ in c["owner"]])[c["seg"]]); P.append(c["xz"][k]); D.append(np.diff(c["xz"], axis=0)[k])
    return np.vstack(P), np.vstack(D), np.concatenate([[net["ways"][c["owner"][j][0]]["id"] for j in c["seg"] if net["ways"][c["owner"][j][0]]["road"]["name"] == name] for c in net["chains"]])


def above(i):
    m = Image.open(photos.fetch(i["id"])).convert("RGB"); m = np.asarray(photos.bright(m)); a = math.radians(i["computed_compass_angle"]); f, s = np.array([math.sin(a), -math.cos(a)]), np.array([math.cos(a), math.sin(a)])
    ahead, side = np.meshgrid(24 - (np.arange(18 * M) + .5) / M, (np.arange(20 * M) + .5) / M - 10, indexing="ij"); q = ahead.ravel()[:, None] * f + side.ravel()[:, None] * s
    uv, _ = photos.project({**i, "p": (0, 0), "y": 1.5}, np.c_[q[:, 0], np.zeros(len(q)), q[:, 1]]); h, w = m.shape[:2]; x, y = (uv[:, 0] * w).astype(int), (uv[:, 1] * h).astype(int); ok = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    o = np.zeros((len(q), 3), "u1"); o[ok] = m[y[ok], x[ok]]; S = Image.fromarray(o.reshape(18 * M, 20 * M, 3)); d = ImageDraw.Draw(S)
    for v in range(0, 21): d.line((v * M, 0, v * M, 8 if v % 5 else 20), fill="yellow")
    return S


if out == "gaps":
    T = defaultdict(float)
    for c in net["chains"]:
        L = np.hypot(*np.diff(c["xz"], axis=0).T)
        for j, (w, _) in enumerate(c["owner"]):
            r = net["ways"][w]; t = r["tags"]
            if t["highway"] in ("trunk", "primary", "secondary", "tertiary") and r["road"]["oneway"] and not r["road"]["link"] and "lanes" not in t: T[r["road"]["name"] or "no name", r["road"]["fwd"]] += L[c["seg"][:len(L)] == j].sum()
    for (n, k), l in sorted(T.items(), key=lambda e: -e[1]): print(f"{l:6.0f} m  built with {k}  {n}")
    sys.exit()
W, H = 20 * M + 4, 18 * M + 18; S = Image.new("RGB", (8 * W, len(names) * H)); d = ImageDraw.Draw(S)
for r, name in enumerate(names):
    P, D, ids = street(name); o = np.argsort(P @ np.linalg.svd(P - P.mean(0), full_matrices=False)[2][0]); got = {}
    for f in (np.arange(8) + .5) / 8:
        x, z = P[o[int(f * len(o))]]

        def good(i): a, k = math.radians(i["computed_compass_angle"]), np.hypot(*(P - (i["x"], i["z"])).T).argmin(); v = D[k] / np.hypot(*D[k]); return (i.get("creator") or {}).get("username") in photos.TILT and 8.5 < (i["captured_at"] / 3.6e6 - 3) % 24 < 16.5 and np.hypot(*(P[k] - (i["x"], i["z"]))) < 9 and abs(v @ (math.sin(a), -math.cos(a))) > .97
        c = sorted(filter(good, photos.near(x, z, 60)), key=lambda i: math.hypot(i["x"] - x, i["z"] - z))
        if c: got[c[0]["id"]] = (c[0], ids[np.hypot(*(P - (c[0]["x"], c[0]["z"])).T).argmin()])
    for k, ((i, w), t) in enumerate(zip(got.values(), ThreadPoolExecutor(4).map(lambda v: above(v[0]), got.values()))): S.paste(t, (k * W, r * H + 16)); d.text((k * W + 2, r * H + 2), f"{name[-18:]} {w} {i['x']:.0f},{i['z']:.0f}".encode("latin1", "replace").decode("latin1"), fill="yellow")
    print(name, {int(w): i["id"] for i, w in got.values()})
S.save(out, quality=88); print(out)
