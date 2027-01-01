"""Draw buildings of survey/centro/fronts.json alone, in seconds: tools/front.py walls ID... lists the walls of a building; tools/front.py OUT.jpg ID[:DEGREES[:METRES]]... renders each from the street, seen DEGREES from the side and METRES away."""
import math, os, pickle, shutil, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import shapely
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent; WORK = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")); sys.path.insert(0, str(ROOT / "pipeline"))
import buildings, detail, fronts, mesh, shopfront, survey, textures

if __name__ == "__main__":  # the textures are made by worker processes, which read this file again
    out, *ids = sys.argv[1:]; OSM = {i: (t, p) for i, k, t, p in detail.load(str(WORK / "data"), "centro")["osm"] + detail.traced(WORK / "data") if "building" in t and len(p) > 3}; road = pickle.load(open(WORK / "build/centro/scene.pkl", "rb"))["road"]; shapely.prepare(road); facts = survey.facts("buildings")
    def ring(i):
        P = buildings.trimmed(i, OSM[i][0], OSM[i][1], road, Counter()); r = shapely.get_coordinates(P.exterior); A, C = r[:-1], r[1:]; L = np.hypot(*(C - A).T); k = L > .05; A, C, L = A[k], C[k], L[k]; d = C - A; return P, A, C, d, L, np.c_[d[:, 1], np.zeros(len(d)), -d[:, 0]] / L[:, None]
    if out == "walls":
        for i in map(int, ids):
            if buildings.trimmed(i, OSM[i][0], OSM[i][1], road, Counter()) is None: print(i, "is left out of the map"); continue
            P, A, C, d, L, n = ring(i); print(i, OSM[i][0].get("name"), facts.get(str(i), {}).get("building:levels"), "levels;", ", ".join(f"{l:.1f} m to {math.degrees(math.atan2(v[0], -v[2])) % 360:.0f}° (street {shapely.distance(road, shapely.Point((a + c) / 2)):.0f} m)" for a, c, l, v in zip(A, C, L, n) if l > 2))
        raise SystemExit
    m = mesh.Model("front"); B = buildings.Batch(m); cams = []; tools = (buildings.wall, buildings.cap, buildings.at, buildings.ring_wall, buildings.from_box, buildings.SHOPS, buildings.SHOP_H, buildings.tiled_roof)
    for s, a in enumerate(ids):
        i, turn, far = (a.split(":") + ["25", "16"][len(a.split(":")) - 1:])[:3]; i, turn, far = int(i), float(turn), float(far); P, A, C, d, L, n = ring(i); spec = shopfront.survey()[str(i)]; t = {"facade": "blank", **OSM[i][0], **facts.get(str(i), {})}
        move = np.array([s * 2500.0, 0]) - P.centroid.coords[0]; P = shapely.affinity.translate(P, *move); A, C = A + move, C + move; toward = shapely.distance(road, shapely.points((A + C) / 2 - move)) < 9
        fronts.front(B, m, t, P, A, C, d / L[:, None], L, n, 0.0, -.5, toward, np.random.default_rng(i), 1500, "1WALL", 1500, tools, i); w = next(iter(shopfront.faces(spec, d, L, n))); c = (A[w] + C[w]) / 2; r = math.atan2(n[w][0], n[w][2]) + math.radians(turn); q = c + np.array([math.sin(r), math.cos(r)]) * far; cams.append(f"{q[0]},1.7,{q[1]},{c[0] - q[0]},{c[1] - q[1]},10,62")
        g = np.array([[-60, 60], [60, 60], [60, -60], [-60, -60.]]) + c; m.quads(("slab", "VIS", 1, 1500), *(np.array([[*x[:1], 0, x[1]]]) for x in g), [x[None] / 4 for x in g], np.array([[0, 1.0, 0]]))
    B.flush(); mesh.TEXTURES = defaultdict(lambda: textures.png(np.full((8, 8, 3), 190, "u1")))
    for k, img in {**fronts.sheets(), **shopfront.sheets()}.items(): mesh.TEXTURES[f"{k}.png"] = textures.png(np.asarray(img)); mesh.MATERIALS.setdefault(k, (k, .34, .32, .06, 0, 0))
    o = WORK / f"build/front/{os.getpid()}"; (o / "models").mkdir(parents=True, exist_ok=True); (o / "models/front.kn5").write_bytes(m.build())
    r = subprocess.run([os.environ.get("BLENDER", "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe"), "-b", "--factory-startup", "-P", str(ROOT / "pipeline/render.py"), "--", str(o / "models"), str(o / "v"), *cams], capture_output=True, text=True); print("\n".join(l for l in (r.stdout + r.stderr).splitlines() if "rror" in l or "Trace" in l)[:600])
    S = Image.new("RGB", (1000 * min(2, len(ids)), 564 * -(-len(ids) // 2)))
    for i in range(len(ids)): S.paste(Image.open(o / f"v{i}.png").convert("RGB").resize((996, 561)), (i % 2 * 1000, i // 2 * 564))
    S.save(out, quality=92); print(out); shutil.rmtree(o)
