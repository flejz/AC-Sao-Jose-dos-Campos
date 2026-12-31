"""Room to walk: metres from the kerb lines of the streets to the walls beside them. tools/check_walks.py NETWORK.pkl DATA AREA"""
import pickle, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
import detail, network

net = pickle.load(open(sys.argv[1], "rb")); B, T = detail.houses(sys.argv[2], sys.argv[3]); G, X = [], []
for c in net["chains"]:
    d = np.gradient(c["xz"], axis=0); d /= np.maximum(np.hypot(*d.T), 1e-9)[:, None]; r = np.c_[-d[:, 1], d[:, 0]]; R = [net["ways"][c["owner"][s][0]]["road"] for s in c["seg"]]
    ok = np.array([not (q["layer"] or q["link"] or q["rank"] < 2) for q in R]); half = np.array([network.width(q) / 2 for q in R]); i = np.flatnonzero(ok)
    for sg in (1, -1): G.append(detail.to_walls(c["xz"][i], r[i] * sg, B, T) - half[i]); X.append(c["xz"][i])
G, X = np.concatenate(G), np.vstack(X); k = np.isfinite(G); G, X = G[k], X[k]; low = G < 1.5
print(f"walls beside a street: {len(G)}, footway median {np.median(G):.1f} m; under 0 m {(G < 0).mean() * 100:.1f} %, under 1 m {(G < 1).mean() * 100:.1f} %, under 1.5 m {low.mean() * 100:.1f} %, under 2 m {(G < 2).mean() * 100:.1f} %")
c, m = np.unique((X[low] / 40).round().astype(int) * 40, axis=0, return_counts=True); print("narrowest around", [(*map(int, c[j]), int(m[j])) for j in np.argsort(-m)[:8]])
