"""Write the paths a car can take (traffic lanes and the driving line of every street) for sweep.py.

Usage: python pipeline/sweep_points.py BUILD_DIR
"""
import pickle, sys
import numpy as np
from lanes import length, right, tangent
b = sys.argv[1]
net = pickle.load(open(f"{b}/heights.pkl", "rb")); L = pickle.load(open(f"{b}/lanes.pkl", "rb"))["lanes"]
rows = []


def path(i, kind, p, y):
    s = length(p); t = np.arange(0, s[-1], 1.0)
    if len(t) < 2:
        return
    R = right(tangent(p))
    q = np.c_[[np.interp(t, s, v) for v in (p[:, 0], y, p[:, 1], R[:, 0], R[:, 1])]].T
    rows.append(np.c_[np.full(len(t), i), np.full(len(t), kind), q])


for i, l in enumerate(L):
    path(i, 3 if l.get("uturn") else int(l["connector"]),  # 3: turnaround loops, which only traffic uses
         l["p"][:, :2], l["p"][:, 2])
for i, c in enumerate(net["chains"]):
    path(i, 2, c["xz"], c["y"])
np.save(f"{b}/sweep.npy", np.vstack(rows).astype("f8")); print(len(np.vstack(rows)), "points")
