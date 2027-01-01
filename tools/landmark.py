"""Build one landmark alone and render it in seconds: tools/landmark.py NAME [OUT.png]. NAME is a function of pipeline/landmarks.py that uses Kit.place."""
import os, subprocess, sys
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import detail, landmarks, solids

name = sys.argv[1]; number = next(n for n, f in landmarks.WHAT.items() if f.__name__ == name); P = next(detail.polygon(p) for i, _, t, p in detail.load(os.environ.get("SJC_WORK", "D:/ac-sjc") + "/data", "centro")["osm"] if i == number); last = []; view = sys.argv[3] if len(sys.argv) > 3 else 'iso'
class Flat:
    def query(self, q): q = np.atleast_2d(q); return np.hypot(*(q - P.centroid.coords[0]).T) * .01, None  # no streets here: the longest wall counts as the front
k = landmarks.Kit(type("B", (), {"add": lambda *a: None})(), type("M", (), {"add": lambda *a: None, "quads": lambda *a: None})(), lambda x, z: np.zeros(len(np.ravel(x))), Flat(), {n: (0, 0, 1, 1) for n in landmarks.SIGNS})
k.place = lambda s, c, e, o, y: last.append(s); landmarks.WHAT[number](k, P); s = last[0]
for c, v in landmarks.COLOURS.items(): s = s.replace(f'mat("{c}")', f'mat("{c}",color=({v[0] / 255:.2f},{v[1] / 255:.2f},{v[2] / 255:.2f}))')
f = solids.KEEP / f"{name}.sculta"; solids.KEEP.mkdir(exist_ok=True); f.write_text(s, encoding="utf8"); out = sys.argv[2] if len(sys.argv) > 2 else str(solids.KEEP / f"{name}.png")
r = subprocess.run(["sculta", "eval", "--scene", "--render", out, "--view", view, "--size", "1100", str(f)], capture_output=True, text=True); print((r.stdout + r.stderr)[-2500:]); print(out)
