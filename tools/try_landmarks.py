"""Run the landmark functions without a build, on flat ground: tools/try_landmarks.py [NAME...]. Finds scripts that Sculta refuses, in seconds, and prints the size of each. To look at one: tools/landmark.py."""
import os, sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import detail, landmarks, mesh, network

data = os.environ.get("SJC_WORK", "D:/ac-sjc") + "/data"; want = sys.argv[1:]; D = {i: p for i, k, t, p in detail.load(data, "centro")["osm"] if i in landmarks.WHAT}; lines = np.vstack([p for _, k, t, p in detail.load(data, "centro")["osm"] if k == "way" and t.get("highway") in ("primary", "secondary", "tertiary", "residential")]); bad = 0
for number, f in landmarks.WHAT.items():
    if number not in D or want and f.__name__ not in want: continue
    m = mesh.Model("try"); from buildings import Batch
    k = landmarks.Kit(Batch(m), m, lambda x, z: np.zeros(len(np.ravel(x))), cKDTree(lines), {n: (0, 0, 1, 1) for n in landmarks.SIGNS}); P = detail.polygon(D[number])
    try: f(k, P); k.B.flush(); v = np.vstack([q[0] for part in m.parts.values() for q in part]); print(f"{f.__name__:18} {number}: {v[:, 1].max():5.1f} m high, {sum(len(q[3]) for part in m.parts.values() for q in part):6d} triangles")
    except (SystemExit, Exception) as e: bad += 1; print(f"{f.__name__:18} {number}: FAILED {type(e).__name__} {str(e)[:300]}")
sys.exit(bad > 0)
