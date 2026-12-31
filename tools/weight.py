"""How heavy a build is to draw: pieces and triangles in view range from a place, and file sizes. tools/weight.py BUILD_DIR X,Z"""
import collections, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import kn5
at = np.array(list(map(float, sys.argv[2].split(",")))); total = np.zeros(3); C = collections.Counter()
for f in sorted((Path(sys.argv[1]) / "models").glob("*.kn5")):
    m = kn5.loads(f.read_bytes()); s = np.zeros(3)
    for n in m["root"]["children"]:
        if n["type"] != 2 or not n["renderable"]: continue
        d = np.hypot(n["sphere"][0] - at[0], n["sphere"][2] - at[1])
        if d >= n["lod_in"] and (not n["lod_out"] or d < n["lod_out"]): s += (1, len(n["indices"]) / 6, n["flags"][0]); C[m["materials"][n["material"]]["name"].split("_")[0]] += 1
    total += s; print(f"{f.stem:11} {f.stat().st_size / 1e6:5.0f} MB, textures {sum(len(t[2]) for t in m['textures']) / 1e6:4.0f} MB, {s[0]:.0f} pieces, {s[1] / 1000:.0f}k triangles, {s[2]:.0f} throw shadows")
print(f"in all {total[0]:.0f} pieces, {total[1] / 1000:.0f}k triangles, {total[2]:.0f} throw shadows; most:", C.most_common(9))
