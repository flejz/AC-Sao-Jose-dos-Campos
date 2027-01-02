"""Pick real street photos to compare the game with, and download them.

Usage: tools/photos.py pick AREA X,Z[;X,Z...]     nearest good forward-facing photo to each point, added to survey/AREA/views.json
       tools/photos.py get AREA                   download the photos of views.json (kept outside the repository)
       tools/photos.py around AREA X,Z [RADIUS]   contact sheet of everything photographed near a point, to survey a building or a street
       tools/photos.py along AREA "STREET@.2,.5" ...  numbers of photos looking along the named streets, for render.sh
Photos are CC BY-SA 4.0 from Mapillary: facts are read from them, they are never put in the map. The token is read from a file and only sent to Mapillary.
"""
import hashlib, io, json, math, os, pickle, sys, urllib.parse, urllib.request, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer

ROOT = Path(__file__).resolve().parent.parent; WORK = Path(os.environ.get("SJC_WORK", "D:/ac-sjc"))
sys.path.insert(0, str(ROOT / "pipeline")); import network
BACK = Transformer.from_crs(network._TM.target_crs, "EPSG:4326", always_xy=True)
# "geometry" is the camera's own GPS: 2-3 m from the street here, while Mapillary's computed positions are up to 10 m off
FIELDS = "id,captured_at,geometry,computed_compass_angle,camera_parameters,camera_type,width,height,creator,quality_score,sequence"
SHIFT = float(os.environ.get("SHIFT", 0))  # metres ahead in the direction of travel, for a street where the numbers are still off
LAG = {"yaf1": 3.7}  # seconds by which the GPS of a camera runs behind its pictures, measured on shop fronts whose place is known


def api(path, **k):
    token = (WORK / "mapillary-token.txt..txt").read_text(encoding="utf-8-sig").strip()
    q = urllib.request.Request(f"https://graph.mapillary.com/{path}?" + urllib.parse.urlencode(k), headers={"Authorization": "OAuth " + token, "User-Agent": "map-research/1.0"})
    for i in range(3):
        try: return json.load(urllib.request.urlopen(q, timeout=60))
        except Exception as e: err = type(e).__name__  # never print the request, it holds the token
    raise SystemExit(f"Mapillary {path}: {err}")


def bright(m):
    """A photo taken against the light, lifted so that its signs can be read."""
    v = np.asarray(m.convert("L")).mean(); return m if v > 85 else m.point([min(255, int(255 * (j / 255) ** .6)) for j in range(256)] * 3)


def near(x, z, r):
    """Photos around a point, at their GPS position moved on by the lag of the camera."""
    x0, z0, r0 = x, z, r; r = r + 45
    (w, s), (e, n) = BACK.transform(x - r, -(z + r)), BACK.transform(x + r, -(z - r)); out = []
    box = f"{w:.6f},{s:.6f},{e:.6f},{n:.6f}"; f = WORK / "photos/near" / (hashlib.sha256((box + FIELDS).encode()).hexdigest()[:24] + ".json")  # asked once: delete the folder to see new photos
    if not f.exists(): f.parent.mkdir(parents=True, exist_ok=True); part = f.with_suffix(f".{os.getpid()}"); part.write_text(json.dumps(api("images", bbox=box, fields=FIELDS, limit=2000)["data"])); part.replace(f)
    for i in json.loads(f.read_text()):
        if "computed_compass_angle" not in i or i.get("camera_type") not in ("perspective", "fisheye", "brown"): continue
        a, b = network.project(*i["geometry"]["coordinates"]); i["x"], i["z"] = float(a), float(b); out.append(i)
    runs = {}
    for i in out: runs.setdefault(i["sequence"], []).append(i)
    for L in runs.values():
        lag = LAG.get((L[0].get("creator") or {}).get("username"), 0) * 1000; L.sort(key=lambda i: i["captured_at"]); t = np.array([i["captured_at"] for i in L], float); P = np.array([[i["x"], i["z"]] for i in L])
        for i, now in zip(L, t):
            j = min(np.searchsorted(t, now + lag), len(t) - 1); gap = np.interp(now + lag, t, np.arange(len(t))); i["x"], i["z"] = (float(np.interp(gap, np.arange(len(t)), P[:, k])) for k in (0, 1)); i["sure"] = bool(t[j] - now < 3 * lag + 1)
        if SHIFT and len(L) > 1:
            v = np.gradient(np.array([[i["x"], i["z"]] for i in L]), axis=0); v /= np.maximum(np.hypot(*v.T), .3)[:, None]  # a standing car goes nowhere
            for i, d in zip(L, v): i["x"] += float(d[0]) * SHIFT; i["z"] += float(d[1]) * SHIFT
    return [i for i in out if i["sure"] and math.hypot(i["x"] - x0, i["z"] - z0) < r0 * 1.42]


# upward slope of the camera, judged from the horizon in the photos; the tilt Mapillary computes jumps between 2 and 30 degrees for one and the same car camera
TILT = {"yaf1": .36, "and_eng": .165}  # slope of the view
HIGH = {"yaf1": ("2021-07-15", .53)}  # that day the camera looked higher: level streets end at .89 of the height, on all other days at .78 (533 drives measured). One tilt for both puts walls 3 m too high or too low and aslant


def tilt(i):
    who = (i.get("creator") or {}).get("username"); day, up = HIGH.get(who, ("", 0)); return up if day and time.strftime("%Y-%m-%d", time.gmtime(i["captured_at"] / 1000)) == day else TILT.get(who, 0)


def project(i, P):
    """Where world points (x, y, z) are in a photo, 0 to 1 from the top left corner, and how far ahead. "p" and "y" are the place of the camera, "up" its slope if measured. Most photos here come from a fisheye lens: as an ordinary one its walls land 5 to 25 % off towards the sides."""
    a = math.radians(i["computed_compass_angle"]); up = i.get("up", tilt(i)); f = np.array([math.sin(a), up, -math.cos(a)]); f /= np.linalg.norm(f); s = np.cross(f, [0, 1.0, 0]); s /= np.linalg.norm(s); u = np.cross(s, f)
    v = P - np.array([i["p"][0], i["y"], i["p"][1]]); z = v @ f; x, y = v @ s, -(v @ u); R = np.hypot(x, y); F, k1, k2 = (list(i.get("camera_parameters") or []) + [.8, 0, 0])[:3]
    if i.get("camera_type") == "fisheye": t = np.minimum(np.arctan2(R, z), 1.5); g = F * t * (1 + k1 * t ** 2 + k2 * t ** 4) / np.maximum(R, 1e-9)
    else: n = np.maximum(z, .1); t = np.minimum((R / n) ** 2, 2.2); g = F * (1 + k1 * t + k2 * t * t) / n
    return np.c_[x * g + .5, y * g * i["width"] / i["height"] + .5], z


def horizon(i):
    """Height in a photo where level ground ends, 0 to 1 from the top."""
    a = math.radians(i["computed_compass_angle"]); return float(project({**i, "p": (0, 0), "y": 0}, np.array([[math.sin(a) * 1e6, 0, -math.cos(a) * 1e6]]))[0][0, 1])


def view(i):
    f = (i.get("camera_parameters") or [.8])[0]; w, h = i["width"], i["height"]
    return {"photo": i["id"], "x": round(i["x"], 1), "z": round(i["z"], 1), "heading": round(i["computed_compass_angle"], 1), "pitch": round((horizon(i) - .5) * h / w / f, 3), "fov": round(math.degrees(2 * math.atan(h / 2 / (f * max(w, h)))), 1),
            "aspect": round(w / h, 3), "date": time.strftime("%Y-%m", time.gmtime(i["captured_at"] / 1000)), "by": (i.get("creator") or {}).get("username")}


def fetch(i):
    f = WORK / "photos" / f"{i}.jpg"; f.parent.mkdir(exist_ok=True)
    if not f.exists(): f.write_bytes(urllib.request.urlopen(api(i, fields="thumb_2048_url")["thumb_2048_url"], timeout=60).read())
    return f


if __name__ == "__main__":
    for day, low in ((1626350400, .89), (1626782400, .78)): dash = {"captured_at": day * 1000, "computed_compass_angle": 40, "creator": {"username": "yaf1"}, "camera_type": "fisheye", "camera_parameters": [.46, -.05, 0], "width": 3840, "height": 2160}; assert abs(horizon(dash) - low) < .015, "TILT does not fit the lens: see where a level street ends in a photo"
    do, area, *rest = sys.argv[1:]; book = ROOT / "survey" / area / "views.json"; views = json.loads(book.read_text()) if book.exists() else []
    if do == "pick":
        for p in rest[0].split(";"):
            x, z = map(float, p.split(",")); c = [i for i in near(x, z, 60) if all(math.hypot(i["x"] - v["x"], i["z"] - v["z"]) > 25 for v in views)]
            if not c: print("no photo near", p); continue
            c.sort(key=lambda i: math.hypot(i["x"] - x, i["z"] - z) - 15 * (i["captured_at"] > 1.6e12) - 20 * (i.get("quality_score") or 0)); views.append(view(c[0])); print(views[-1])
        book.write_text("[\n " + ",\n ".join(json.dumps(v) for v in views) + "\n]\n")
    if do == "of":  # views from where the given photos were taken, for render.sh
        def found(n): x, z = map(float, network.project(*api(n, fields="geometry")["geometry"]["coordinates"])); return next((view(i) for i in near(x, z, 60) if i["id"] == n), None)
        views = [v for v in ThreadPoolExecutor(4).map(found, rest[1:]) if v]; Path(rest[0]).write_text(json.dumps(views)); print(len(views), "of", len(rest) - 1, "photos can be used:", *[v["photo"] for v in views])
    if do in ("pick", "get", "of"): print(len(list(ThreadPoolExecutor(4).map(fetch, [v["photo"] for v in views]))), "photos ready")
    if do == "along":  # one daylight photo per place on each street, "NAME@.2,.5,.8", looking along it; numbers on one line for render.sh
        net = pickle.load(open(WORK / "build" / area / "heights.pkl", "rb")); ids = []
        for spec in rest:
            name, _, at = spec.partition("@"); P, D = [], []
            for c in net["chains"]:
                k = np.flatnonzero(np.array([net["ways"][w]["road"]["name"] == name for w, _ in c["owner"]])[c["seg"]]); P.append(c["xz"][k]); D.append(np.diff(c["xz"], axis=0)[k])
            P, D = np.vstack(P), np.vstack(D)
            if not len(P): print("no street called", name, "- like it:", *sorted({w["road"]["name"] for w in net["ways"] if w["road"]["name"] and name.split()[-1].lower() in w["road"]["name"].lower()}), sep=" | ", file=sys.stderr); continue
            o = np.argsort(P @ np.linalg.svd(P - P.mean(0), full_matrices=False)[2][0])
            for f in map(float, (at or ".5").split(",")):
                x, z = P[o[int(f * (len(o) - 1))]]
                def good(i): a, k = math.radians(i["computed_compass_angle"]), np.hypot(*(P - (i["x"], i["z"])).T).argmin(); d = D[k] / np.hypot(*D[k]); return 8.5 < (i["captured_at"] / 3.6e6 - 3) % 24 < 16.5 and np.hypot(*(P[k] - (i["x"], i["z"]))) < 9 and abs(d @ (math.sin(a), -math.cos(a))) > .95
                c = sorted(filter(good, near(x, z, 60)), key=lambda i: math.hypot(i["x"] - x, i["z"] - z) - 15 * (i["captured_at"] > 1.6e12)); print(spec, f, c[0]["id"] if c else "no photo", file=sys.stderr); ids += [c[0]["id"]] if c else []
        print(*dict.fromkeys(ids))
    if do == "around":
        x, z = map(float, rest[0].split(",")); c = sorted(near(x, z, float(rest[1]) if len(rest) > 1 else 35), key=lambda i: -i["captured_at"]); pick = []
        for i in c:  # different places or directions only
            if all(math.hypot(i["x"] - q["x"], i["z"] - q["z"]) > 9 or abs((i["computed_compass_angle"] - q["computed_compass_angle"] + 180) % 360 - 180) > 40 for q in pick): pick.append(i)
        pick = pick[:9]; S = Image.new("RGB", (1920, 380 * math.ceil(len(pick) / 3))); d = ImageDraw.Draw(S)
        for n, (i, f) in enumerate(zip(pick, ThreadPoolExecutor(4).map(fetch, [i["id"] for i in pick]))):
            m = Image.open(f).convert("RGB"); m.thumbnail((638, 378)); S.paste(m, (n % 3 * 640, n // 3 * 380)); d.text((n % 3 * 640 + 4, n // 3 * 380 + 4), f"{i['id']} at {i['x']:.0f},{i['z']:.0f} facing {i['computed_compass_angle']:.0f}", fill="yellow", stroke_width=2, stroke_fill="black")
        o = WORK / "photos" / f"around_{x:.0f}_{z:.0f}.jpg"; S.save(o, quality=88); print(len(c), "photos here, sheet:", o)
