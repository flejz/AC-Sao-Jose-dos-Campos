"""Cut the front of every building along a street out of real street photos, labelled with its building number, to survey façades.

Usage: tools/facades.py AREA X,Z HALF_SIZE NAME      sheets D:/ac-sjc/photos/facades_NAME_1.jpg ... and the list NAME.json (id, size, storeys as built now)
Facts read from the sheets go to survey/AREA/buildings.json. The photos themselves are never part of the map.
"""
import json, math, pickle, sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

import photos
from photos import ROOT, TILT, WORK, fetch, near
import detail, surface, survey

area, at, R, name = sys.argv[1], tuple(map(float, sys.argv[2].split(","))), float(sys.argv[3]), sys.argv[4]
net = pickle.load(open(WORK / f"build/{area}/heights.pkl", "rb")); surface.settle(net); G = surface.Ground(net); D = detail.load(str(WORK / "data"), area)
C = np.vstack([c["xz"] for c in net["chains"]]); T = np.vstack([np.gradient(c["xz"], axis=0) for c in net["chains"]]); T /= np.maximum(np.hypot(*T.T), 1e-9)[:, None]; street = cKDTree(C)
known = survey.facts("buildings")  # already surveyed ones are left out
B = {i: detail.polygon(p) for i, k, t, p in D["osm"] if "building" in t and k == "way" and np.abs(p.mean(0) - at).max() < R and not known.get(str(i), {}).get("facade")}; tags = {i: t for i, _, t, _ in D["osm"] if i in B}; every = {i: detail.polygon(p) for i, k, t, p in D["osm"] if "building" in t and k == "way"}; all_ids = list(every); tree = shapely.STRtree([every[i] for i in all_ids])
I = near(*at, R + 30); print(len(B), "buildings,", len(I), "photos")
for i in I:  # put the camera on its street, as positions are up to 15 m off sideways
    a = math.radians(i["computed_compass_angle"]); q = np.array([i["x"], i["z"]]); d, k = street.query(q, k=60); d = d + 40 * (np.abs(T[k] @ (math.sin(a), -math.cos(a))) < .85); k = k[d.argmin()]; r = np.array([-T[k][1], T[k][0]]); off = (q - C[k]) @ r; i["p"] = q + r * (np.clip(off, -2.5, 2.5) - off); i["y"] = float(G(*i["p"][:, None])[0]) + 1.5


def project(i, P):
    """Pixel position (0..1) of world points (x, y, z) in a photo, with the lens bend."""
    a = math.radians(i["computed_compass_angle"]); up = TILT.get((i.get("creator") or {}).get("username"), 0); f = np.array([math.sin(a), up, -math.cos(a)]); f /= np.linalg.norm(f); s = np.cross(f, [0, 1.0, 0]); s /= np.linalg.norm(s); u = np.cross(s, f)
    v = P - np.array([i["p"][0], i["y"], i["p"][1]]); z = v @ f; x, y = v @ s / np.maximum(z, .1), -(v @ u) / np.maximum(z, .1); F, k1, k2 = (list(i.get("camera_parameters") or []) + [.8, 0, 0])[:3]; r2 = np.minimum(x * x + y * y, 2.2); g = F * (1 + k1 * r2 + k2 * r2 * r2)
    return np.c_[x * g + .5, y * g * i["width"] / i["height"] + .5], z


found = {}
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
            if best is None or score > best[0]: best = (score, i, q, L)
    if best: found[b] = best
order = sorted(found, key=lambda b: (round(math.atan2(*(np.array(B[b].centroid.coords[0]) - at)), 1), B[b].centroid.x)); files = dict(zip(order, ThreadPoolExecutor(4).map(lambda b: fetch(found[b][1]["id"]), order))); W, H = 474, 330
for s in range(0, len(order), 12):
    S = Image.new("RGB", (4 * W, 3 * H)); g = ImageDraw.Draw(S)
    for n, b in enumerate(order[s:s + 12]):
        _, i, q, L = found[b]; m = Image.open(files[b]).convert("RGB"); w, h = m.size; pad = max(np.ptp(q[:, 0]) * .25, .04); box = [max(0, q[:, 0].min() - pad), max(0, min(q[:, 1].min() - .06, .75)), min(1, q[:, 0].max() + pad), min(1, max(q[:, 1].max() + .05, .3))]
        d = ImageDraw.Draw(m); d.polygon([tuple(v * (w, h)) for v in q], outline="yellow", width=3); c = m.crop([int(box[0] * w), int(box[1] * h), max(int(box[2] * w), int(box[0] * w) + 9), max(int(box[3] * h), int(box[1] * h) + 9)]); k = min((W - 4) / c.width, (H - 18) / c.height); c = c.resize((max(1, int(c.width * k)), max(1, int(c.height * k))))
        x, y = n % 4 * W, n // 4 * H; S.paste(c, (x, y + 15)); g.text((x + 3, y + 1), f"{b}  front {L:.0f} m  {tags[b].get('name', '')[:28]}".encode("latin1", "replace").decode("latin1"), fill="yellow")
    f = WORK / f"photos/facades_{name}_{s // 12 + 1}.jpg"; S.save(f, quality=88); print(f)
json.dump({str(b): {"photo": found[b][1]["id"], "front": round(found[b][3], 1), "name": tags[b].get("name"), "levels": tags[b].get("building:levels")} for b in order}, open(WORK / f"photos/facades_{name}.json", "w")); print(len(found), "fronts seen; not seen:", len(B) - len(found))
