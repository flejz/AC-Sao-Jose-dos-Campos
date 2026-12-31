"""Pick real street photos to compare the game with, and download them.

Usage: tools/photos.py pick AREA X,Z[;X,Z...]     nearest good forward-facing photo to each point, added to survey/AREA/views.json
       tools/photos.py get AREA                   download the photos of views.json (kept outside the repository)
       tools/photos.py around AREA X,Z [RADIUS]   contact sheet of everything photographed near a point, to survey a building or a street
Photos are CC BY-SA 4.0 from Mapillary: facts are read from them, they are never put in the map. The token is read from a file and only sent to Mapillary.
"""
import io, json, math, os, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw
from pyproj import Transformer

ROOT = Path(__file__).resolve().parent.parent; WORK = Path(os.environ.get("SJC_WORK", "D:/ac-sjc"))
sys.path.insert(0, str(ROOT / "pipeline")); import network
BACK = Transformer.from_crs(network._TM.target_crs, "EPSG:4326", always_xy=True)
FIELDS = "id,captured_at,computed_geometry,computed_compass_angle,camera_parameters,camera_type,width,height,creator,quality_score"


def api(path, **k):
    token = (WORK / "mapillary-token.txt..txt").read_text(encoding="utf-8-sig").strip()
    q = urllib.request.Request(f"https://graph.mapillary.com/{path}?" + urllib.parse.urlencode(k), headers={"Authorization": "OAuth " + token, "User-Agent": "map-research/1.0"})
    for i in range(3):
        try: return json.load(urllib.request.urlopen(q, timeout=60))
        except Exception as e: err = type(e).__name__  # never print the request, it holds the token
    raise SystemExit(f"Mapillary {path}: {err}")


def near(x, z, r):
    (w, s), (e, n) = BACK.transform(x - r, -(z + r)), BACK.transform(x + r, -(z - r)); out = []
    for i in api("images", bbox=f"{w},{s},{e},{n}", fields=FIELDS, limit=2000)["data"]:
        if "computed_geometry" not in i or i.get("camera_type") not in ("perspective", "fisheye", "brown"): continue
        a, b = network.project(*i["computed_geometry"]["coordinates"]); i["x"], i["z"] = float(a), float(b); out.append(i)
    return out


# upward slope of the camera, judged from the horizon in the photos; the tilt Mapillary computes jumps between 2 and 30 degrees for one and the same car camera
TILT = {"yaf1": .36}


def view(i):
    f = (i.get("camera_parameters") or [.8])[0]; w, h = i["width"], i["height"]
    return {"photo": i["id"], "x": round(i["x"], 1), "z": round(i["z"], 1), "heading": round(i["computed_compass_angle"], 1), "pitch": TILT.get((i.get("creator") or {}).get("username"), 0), "fov": round(math.degrees(2 * math.atan(h / 2 / (f * max(w, h)))), 1),
            "aspect": round(w / h, 3), "date": __import__("time").strftime("%Y-%m", __import__("time").gmtime(i["captured_at"] / 1000)), "by": (i.get("creator") or {}).get("username")}


def fetch(i):
    f = WORK / "photos" / f"{i}.jpg"; f.parent.mkdir(exist_ok=True)
    if not f.exists(): f.write_bytes(urllib.request.urlopen(api(i, fields="thumb_2048_url")["thumb_2048_url"], timeout=60).read())
    return f


if __name__ == "__main__":
    do, area, *rest = sys.argv[1:]; book = ROOT / "survey" / area / "views.json"; views = json.loads(book.read_text()) if book.exists() else []
    if do == "pick":
        for p in rest[0].split(";"):
            x, z = map(float, p.split(",")); c = [i for i in near(x, z, 60) if all(math.hypot(i["x"] - v["x"], i["z"] - v["z"]) > 25 for v in views)]
            if not c: print("no photo near", p); continue
            c.sort(key=lambda i: math.hypot(i["x"] - x, i["z"] - z) - 15 * (i["captured_at"] > 1.6e12) - 20 * (i.get("quality_score") or 0)); views.append(view(c[0])); print(views[-1])
        book.write_text("[\n " + ",\n ".join(json.dumps(v) for v in views) + "\n]\n")
    if do in ("pick", "get"): print(len(list(ThreadPoolExecutor(4).map(fetch, [v["photo"] for v in views]))), "photos ready")
    if do == "around":
        x, z = map(float, rest[0].split(",")); c = sorted(near(x, z, float(rest[1]) if len(rest) > 1 else 35), key=lambda i: -i["captured_at"]); pick = []
        for i in c:  # different places or directions only
            if all(math.hypot(i["x"] - q["x"], i["z"] - q["z"]) > 9 or abs((i["computed_compass_angle"] - q["computed_compass_angle"] + 180) % 360 - 180) > 40 for q in pick): pick.append(i)
        pick = pick[:9]; S = Image.new("RGB", (1920, 380 * math.ceil(len(pick) / 3))); d = ImageDraw.Draw(S)
        for n, (i, f) in enumerate(zip(pick, ThreadPoolExecutor(4).map(fetch, [i["id"] for i in pick]))):
            m = Image.open(f).convert("RGB"); m.thumbnail((638, 378)); S.paste(m, (n % 3 * 640, n // 3 * 380)); d.text((n % 3 * 640 + 4, n // 3 * 380 + 4), f"{i['id']} at {i['x']:.0f},{i['z']:.0f} facing {i['computed_compass_angle']:.0f}", fill="yellow", stroke_width=2, stroke_fill="black")
        o = WORK / "photos" / f"around_{x:.0f}_{z:.0f}.jpg"; S.save(o, quality=88); print(len(c), "photos here, sheet:", o)
