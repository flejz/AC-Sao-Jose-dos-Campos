"""Cut the front of every building along a street out of real street photos, labelled with its building number, to survey façades.

Usage: tools/facades.py AREA X,Z HALF_SIZE NAME      sheets D:/ac-sjc/photos/facades_NAME_1.jpg ... and the list NAME.json (id, size, storeys as built now)
       tools/facades.py AREA ids ID,ID,...           two photos of each wall that a street passes, beside the same wall straightened with a grid of metres: D:/ac-sjc/photos/wall_ID.jpg
Facts read from the sheets go to survey/AREA/buildings.json. The photos themselves are never part of the map.
"""
import json, math, pickle, sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

import photos
from photos import ROOT, TILT, WORK, fetch, near, bright
import detail, surface, survey

area = sys.argv[1]; only = {int(i) for i in sys.argv[3].split(",")} if sys.argv[2] == "ids" else None
if only: q_ = np.vstack([p for i, _, _, p in detail.load(str(WORK / "data"), area)["osm"] + detail.traced(WORK / "data") if i in only]); at, R, name = q_.mean(0), float(np.abs(q_ - q_.mean(0)).max()) + 5, "ids"
else: at, R, name = tuple(map(float, sys.argv[2].split(","))), float(sys.argv[3]), sys.argv[4]
net = pickle.load(open(WORK / f"build/{area}/heights.pkl", "rb")); surface.settle(net); G = surface.Ground(net); D = detail.load(str(WORK / "data"), area); D["osm"] += detail.traced(WORK / "data")
C = np.vstack([c["xz"] for c in net["chains"]]); T = np.vstack([np.gradient(c["xz"], axis=0) for c in net["chains"]]); T /= np.maximum(np.hypot(*T.T), 1e-9)[:, None]; street = cKDTree(C)
known = survey.facts("buildings")  # already surveyed ones are left out
B = {i: detail.polygon(p) for i, k, t, p in D["osm"] if "building" in t and k == "way" and (i in only if only else np.abs(p.mean(0) - at).max() < R and not known.get(str(i), {}).get("facade"))}; tags = {i: t for i, _, t, _ in D["osm"] if i in B}; every = {i: detail.polygon(p) for i, k, t, p in D["osm"] if "building" in t and k == "way"}; all_ids = list(every); tree = shapely.STRtree([every[i] for i in all_ids])
I = near(*at, R + 30); print(len(B), "buildings,", len(I), "photos")
for i in I:  # put the camera on its street, as positions are up to 15 m off sideways
    a = math.radians(i["computed_compass_angle"]); q = np.array([i["x"], i["z"]]); d, k = street.query(q, k=60); d = d + 40 * (np.abs(T[k] @ (math.sin(a), -math.cos(a))) < .85); k = k[d.argmin()]; r = np.array([-T[k][1], T[k][0]]); off = (q - C[k]) @ r; i["p"] = q + r * (np.clip(off, -2.5, 2.5) - off); i["y"] = float(G(*i["p"][:, None])[0]) + 1.5


def project(i, P):
    """Pixel position (0..1) of world points (x, y, z) in a photo, with the lens bend."""
    a = math.radians(i["computed_compass_angle"]); up = TILT.get((i.get("creator") or {}).get("username"), 0); f = np.array([math.sin(a), up, -math.cos(a)]); f /= np.linalg.norm(f); s = np.cross(f, [0, 1.0, 0]); s /= np.linalg.norm(s); u = np.cross(s, f)
    v = P - np.array([i["p"][0], i["y"], i["p"][1]]); z = v @ f; x, y = v @ s / np.maximum(z, .1), -(v @ u) / np.maximum(z, .1); F, k1, k2 = (list(i.get("camera_parameters") or []) + [.8, 0, 0])[:3]; r2 = np.minimum(x * x + y * y, 2.2); g = F * (1 + k1 * r2 + k2 * r2 * r2)
    return np.c_[x * g + .5, y * g * i["width"] / i["height"] + .5], z


found, walls = {}, {}
for b, P in B.items():
    ring = shapely.get_coordinates(shapely.geometry.polygon.orient(P, 1).exterior); best = None
    for A, E in zip(ring, ring[1:]):
        L = np.hypot(*(E - A)); m = (A + E) / 2
        if L < 3.0: continue
        n = np.array([(E - A)[1], -(E - A)[0]]) / L
        if street.query(m + n * 7)[0] > 11: continue
        for i in I:
            v = m - i["p"]; d = np.hypot(*v)
            if not 5 < d < 45 or -(v @ n) / d < .22: continue
            y0 = float(G(*m[:, None])[0]); h = float(tags[b].get("building:levels", 3) if str(tags[b].get("building:levels", 3)).isdigit() else 3) * 3 + 1.5; q, z = project(i, np.array([[A[0], y0, A[1]], [E[0], y0, E[1]], [E[0], y0 + h, E[1]], [A[0], y0 + h, A[1]]]))
            if (z < 1.5).any() or q[:, 0].min() < -.2 or q[:, 0].max() > 1.2 or min(q[:, 0].max(), 1) - max(q[:, 0].min(), 0) < .05: continue
            see = shapely.LineString([i["p"], m + n * .5]);
            if any(all_ids[k] != b for k in tree.query(see, predicate="intersects")): continue
            size = min(np.ptp(q[:, 0]), .45); score = size * (-(v @ n) / d) + .06 * (q[:, 1].min() > 0) - .002 * d + .05 * (i["captured_at"] > 1.6e12)
            walls.setdefault((b, round(float(L), 1), round(math.degrees(math.atan2(n[0], -n[1])) % 360)), []).append((score, i, A, E, y0, float(L)))
            if best is None or score > best[0]: best = (score, i, q, L)
    if best: found[b] = best


def straight(m, i, A, E, y0, L, H=11.0, k=60):
    """The wall as seen from straight in front, k pixels a metre, left end on the left for someone in the street."""
    a, b = np.meshgrid((np.arange(int(L * k)) + .5) / k, (np.arange(int(H * k)) + .5) / k); u = (A - E) / L; P = np.c_[E[0] + u[0] * a.ravel(), y0 + H - b.ravel(), E[1] + u[1] * a.ravel()]; q, z = project(i, P); w, h = m.size; x, y = (q[:, 0] * w).astype(int), (q[:, 1] * h).astype(int); ok = (x >= 0) & (x < w) & (y >= 0) & (y < h) & (z > 1)
    o = np.zeros((len(P), 3), "u1"); o[ok] = np.asarray(m)[y[ok], x[ok]]; S = Image.fromarray(o.reshape(*a.shape, 3)); d = ImageDraw.Draw(S)
    for v in range(0, int(L) + 1): d.line((v * k, 0, v * k, S.height), fill=(255, 255, 0) if v % 5 == 0 else (120, 120, 60)); d.text((v * k + 2, S.height - 12), str(v), fill="yellow")
    for v in range(0, int(H) + 1): d.line((0, S.height - v * k, S.width, S.height - v * k), fill=(0, 255, 255) if v % 3 == 0 else (50, 110, 110)); d.text((2, S.height - v * k - 12), str(v), fill="cyan")
    return S


if only:
    for b in only:
        rows = []
        for (_, L, to), c in sorted(((k, c) for k, c in walls.items() if k[0] == b), key=lambda t: -max(v[0] for v in t[1]))[:2]:
            c.sort(key=lambda v: -v[0]); second = next((v for v in c[1:] if np.hypot(*(v[1]["p"] - c[0][1]["p"])) > 5), None)
            for v in filter(None, (c[0], second)): rows.append((L, to, v))
        S = []
        for L, to, (_, i, A, E, y0, _) in rows:
            m = Image.open(fetch(i["id"])).convert("RGB"); q, _ = project(i, np.array([[A[0], y0, A[1]], [E[0], y0, E[1]], [E[0], y0 + 10, E[1]], [A[0], y0 + 10, A[1]]])); w, h = m.size; x0, x1 = np.clip([q[:, 0].min() - .06, q[:, 0].max() + .06], 0, 1) * w; c = m.crop((int(x0), int(np.clip(q[:, 1].min() - .1, 0, .6) * h), int(x1), int(np.clip(q[:, 1].max() + .06, .4, 1) * h)))
            g = straight(m, i, A, E, y0, L); f = 520 / c.height; c = c.resize((min(int(c.width * f), 1000), 520)); f = min(980 / g.width, 520 / g.height); g = g.resize((int(g.width * f), int(g.height * f)), Image.LANCZOS); t = Image.new("RGB", (2000, 540)); t.paste(c, (0, 18)); t.paste(g, (1010, 18)); ImageDraw.Draw(t).text((4, 3), f"{b}  wall {L} m to {to} deg  photo {i['id']}  {__import__('time').strftime('%Y-%m', __import__('time').gmtime(i['captured_at'] / 1000))}", fill="yellow"); S.append(t)
        if not S: print(b, "not seen"); continue
        o = Image.new("RGB", (2000, 540 * len(S))); [o.paste(t, (0, 540 * n)) for n, t in enumerate(S)]; f = WORK / f"photos/wall_{b}.jpg"; o.save(f, quality=90); print(f, len(S), "views")
    sys.exit()
order = sorted(found, key=lambda b: (round(math.atan2(*(np.array(B[b].centroid.coords[0]) - at)), 1), B[b].centroid.x)); files = dict(zip(order, ThreadPoolExecutor(4).map(lambda b: fetch(found[b][1]["id"]), order))); W, H = 474, 330
for s in range(0, len(order), 12):
    S = Image.new("RGB", (4 * W, 3 * H)); g = ImageDraw.Draw(S)
    for n, b in enumerate(order[s:s + 12]):
        _, i, q, L = found[b]; m = bright(Image.open(files[b]).convert("RGB")); w, h = m.size; pad = max(np.ptp(q[:, 0]) * .25, .04); box = [max(0, q[:, 0].min() - pad), max(0, min(q[:, 1].min() - .06, .75)), min(1, q[:, 0].max() + pad), min(1, max(q[:, 1].max() + .05, .3))]
        d = ImageDraw.Draw(m); d.polygon([tuple(v * (w, h)) for v in q], outline="yellow", width=3); c = m.crop([int(box[0] * w), int(box[1] * h), max(int(box[2] * w), int(box[0] * w) + 9), max(int(box[3] * h), int(box[1] * h) + 9)]); k = min((W - 4) / c.width, (H - 18) / c.height); c = c.resize((max(1, int(c.width * k)), max(1, int(c.height * k))))
        x, y = n % 4 * W, n // 4 * H; S.paste(c, (x, y + 15)); g.text((x + 3, y + 1), f"{b}  front {L:.0f} m  {tags[b].get('name', '')[:28]}".encode("latin1", "replace").decode("latin1"), fill="yellow")
    f = WORK / f"photos/facades_{name}_{s // 12 + 1}.jpg"; S.save(f, quality=88); print(f)
json.dump({str(b): {"photo": found[b][1]["id"], "front": round(found[b][3], 1), "name": tags[b].get("name"), "levels": tags[b].get("building:levels")} for b in order}, open(WORK / f"photos/facades_{name}.json", "w")); print(len(found), "fronts seen; not seen:", len(B) - len(found))
