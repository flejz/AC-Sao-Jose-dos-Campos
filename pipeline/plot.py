"""Draw the lane graph around a point: python pipeline/plot.py BUILD_DIR x z radius out.png"""
import pickle, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
d, x, z, r, out = sys.argv[1], *map(float, sys.argv[2:5]), sys.argv[5]
L = pickle.load(open(f"{d}/lanes.pkl", "rb"))["lanes"]
fig, ax = plt.subplots(figsize=(11, 11))
for i, l in enumerate(L):
    p = l["p"]
    if (np.hypot(p[:, 0] - x, p[:, 1] - z) < r * 1.5).any():
        c = "tab:orange" if l["connector"] else "tab:blue"
        ax.plot(p[:, 0], p[:, 1], c=c, lw=1); m = len(p) // 2
        ax.annotate("", p[m, :2], p[m - 1, :2], arrowprops={"arrowstyle": "->", "color": c})
        if l["stop"] is not None: ax.plot(*p[-1, :2], "rs" if l["stop"] == 0 else "gs", ms=5)
        if not l["connector"] and abs(p[m, 0] - x) < r and abs(p[m, 1] - z) < r: ax.text(*p[m, :2], f"{l['road']['name'][:16]} {p[m, 2]:.0f}", fontsize=6)
ax.set(xlim=(x - r, x + r), ylim=(z + r, z - r), aspect="equal"); fig.savefig(out, dpi=85, bbox_inches="tight")
