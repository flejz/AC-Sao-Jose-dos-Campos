"""How heavy a build is to draw: pieces and triangles in view range from places, and file sizes. tools/weight.py BUILD_DIR X,Z [X,Z...]"""
import collections, re, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import kn5
spots = [np.array([float(v) for v in a.split(",")]) for a in sys.argv[2:]]; total = np.zeros((len(spots), 3)); C = [collections.Counter() for _ in spots]; files = sorted(p for p in Path(sys.argv[1]).rglob("*.kn5"))
assert spots and files, "give a folder that holds models/*.kn5 and at least one place"
for f in files:
    m = kn5.loads(f.read_bytes()); print(f"{f.stem:11} {f.stat().st_size / 1e6:5.0f} MB, textures {sum(len(t[2]) for t in m['textures']) / 1e6:4.0f} MB, {len(m['root']['children'])} pieces in the file")
    for n in m["root"]["children"]:
        if n["type"] != 2 or not n["renderable"]: continue
        for i, at in enumerate(spots):
            d = np.hypot(n["sphere"][0] - at[0], n["sphere"][2] - at[1])
            if d >= n["lod_in"] and (not n["lod_out"] or d < n["lod_out"]): total[i] += (1, len(n["indices"]) / 6, n["flags"][0]); C[i][f"{re.sub('[0-9]+$', '', f.stem)}:{re.sub('_?(f?)[0-9]+$', '_' + chr(92) + '1', m['materials'][n['material']]['name']).strip('_')} to {n['lod_out']:.0f} m"] += 1
for a, t, c in zip(sys.argv[2:], total, C): print(f"{a:12} {t[0]:.0f} pieces, {t[1] / 1000:.0f}k triangles, {t[2]:.0f} throw shadows; most:", *(f"{k} {v}" for k, v in c.most_common(12)))
