"""Write the lanes of a build as streets.txt, the map our own traffic (traffic/engine.lua) drives on.

Usage: python pipeline/streets.py D:/ac-sjc/build/centro

Plain text, one list of numbers per line: "name = 1 2 3". Lanes, points and zones count from 1, as Lua does.
A zone is a stretch where two lanes share space. Its kind: 1 they cross, 2 they merge, 3 they part after the same lane,
4 they bend side by side so tightly that a bus or truck needs part of the other one.
"""
import pickle, sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from lanes import conflicts, sample, speeds, tangent


def smooth(lanes, S):
    """Speed at every point, low enough to brake at 2 m/s² for whatever comes next."""
    V = [speeds(l, q, L) for l, (L, _, q) in zip(lanes, S)]
    for _ in range(4):
        for l, v, (L, n, _) in zip(lanes, V, S):
            v[-1] = min(v[-1], max(V[k][0] for k in l["next"]))
            for j in range(n - 1, -1, -1): v[j] = min(v[j], np.sqrt(v[j + 1] ** 2 + 4 * L / n))
    return V


def bends(S, i, j, tight=35.0, pad=3.0):
    """Stretches where lane i turns tighter than a long vehicle can follow inside its lane: from and to on lane i, and the same on its neighbour j."""
    (L, n, q), (M, m, r) = S[i], S[j]; t = np.unwrap(np.arctan2(*tangent(q[:, :2]).T)); k = max(1, round(3 * n / L)); turn = np.abs(t[2 * k:] - t[:-2 * k]) / (2 * k * L / n); hot = np.r_[False, turn > 1 / tight, False]
    for a, b in np.flatnonzero(np.diff(hot.astype(int))).reshape(-1, 2) + [0, 2 * k - 1]:
        u, v = max(a * L / n - pad, 0), min(b * L / n + pad, L); o = [np.hypot(*(r[:, :2] - q[int(round(w / L * n)), :2]).T).argmin() * M / m for w in (u, v)]
        if o[1] > o[0]: yield u, v, *o


def write(lanes, path):
    S = [sample(l) for l in lanes]; V = smooth(lanes, S); first = np.cumsum([1] + [n + 1 for _, n, _ in S]); before = defaultdict(set)
    for i, l in enumerate(lanes):
        for k in l["next"]: before[k].add(i)
    zones = [[] for _ in lanes]
    for i, a0, a1, j, b0, b1, kind, rank, _ in conflicts(SimpleNamespace(lanes=lanes), S):
        if before[i] & before[j]: kind, rank = 3, 0
        zones[i].append((a0, a1, j + 1, b0, b1, kind, rank)); zones[j].append((b0, b1, i + 1, a0, a1, kind, -rank))
    for i, l in enumerate(lanes):
        j = l["right"]
        if j is None: continue
        for a0, a1, b0, b1 in bends(S, i, j): zones[i].append((a0, a1, j + 1, b0, b1, 4, 0)); zones[j].append((b0, b1, i + 1, a0, a1, 4, 0))
    flat = [z for zs in zones for z in sorted(zs)]; Q = np.vstack([q for *_, q in S]); T = np.vstack([tangent(q[:, :2]) for *_, q in S])
    starts = lambda counts: np.cumsum([1] + list(counts))
    out = dict(length=[L for L, *_ in S], first=first, stop=[0 if l["stop"] is None else l["stop"] + 1 for l in lanes], inside=[int(l["connector"]) for l in lanes],
               next_first=starts(len(l["next"]) for l in lanes), next_lane=[k + 1 for l in lanes for k in l["next"]], next_share=[v / sum(l["next"].values()) for l in lanes for v in l["next"].values()],
               left=[0 if l["left"] is None else l["left"] + 1 for l in lanes], right=[0 if l["right"] is None else l["right"] + 1 for l in lanes],
               zone_first=starts(map(len, zones)), **{f"zone_{k}": [z[c] for z in flat] for c, k in enumerate(("from", "to", "lane", "other_from", "other_to", "kind", "rank"))},
               x=Q[:, 0], y=Q[:, 2], z=Q[:, 1], tx=T[:, 0], tz=T[:, 1], speed=np.concatenate(V))
    text = "".join(f"{k} = {' '.join(format(float(n), '.3f').rstrip('0').rstrip('.') for n in v)}\n" for k, v in out.items()); assert "nan" not in text
    Path(path).write_text(text, newline="\n"); print(f"{len(S)} lanes, {len(Q)} points, {len(flat) // 2} zones, {len(text) / 1e6:.1f} MB")


if __name__ == "__main__":
    out = Path(sys.argv[1]); write(pickle.load(open(out / "lanes.pkl", "rb"))["lanes"], out / "streets.txt")
