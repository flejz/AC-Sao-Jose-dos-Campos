"""Height of the ground anywhere: roads where there are roads, terrain elsewhere. Mesh and traffic both ask here, so cars sit on the road."""
import numpy as np
from scipy.spatial import cKDTree

from network import width

REACH = 12.0  # a road stops influencing the surface this far from its edge


def layers(net, c):
    """Layer of each dense segment of a chain."""
    if "lay" in c:
        return c["lay"]
    return np.array([net["ways"][w]["road"]["layer"] for w, _ in c["owner"]])[c["seg"]]


def settle(net, near=1.5):
    """A mapped bridge starts before it leaves the ground. Count its ends as ground road until the deck is clear of the surface."""
    G, moved = Ground(net), 0
    new = []
    for c in net["chains"]:
        lay = layers(net, c).copy()
        if (lay > 0).any():
            low = np.abs(c["y"] - G(c["xz"][:, 0], c["xz"][:, 1])) < near
            low = low[:-1] & low[1:]
            for e in (0, -1):  # a bridge that starts where the chain does
                if lay[e] > 0 and low[e]:
                    lay[e] = 0; moved += 1
            for order in (range(1, len(lay)), range(len(lay) - 2, -1, -1)):
                step = -1 if order.step > 0 else 1
                for i in order:
                    if lay[i] > 0 and lay[i + step] == 0 and low[i]:
                        lay[i] = 0; moved += 1
        new.append(lay)
    for c, lay in zip(net["chains"], new):
        c["lay"] = lay
    # the opposite case: a mapped bridge that ends while still above the road it crosses
    G, start = Ground(net), 0
    for k, c in enumerate(net["chains"]):
        on = np.flatnonzero(c["lay"] == 0); n = len(on)
        i = np.arange(start, start + n); start += n
        if not n:
            continue
        mid, y = (G.A[i] + G.B[i]) / 2, (G.ya[i] + G.yb[i]) / 2
        _, near_ = G.tree.query(mid, k=48)
        off = np.hypot(*np.moveaxis((G.A[near_] + G.B[near_]) / 2 - mid[:, None], 2, 0)) - G.half[near_] - G.half[i][:, None]
        over = ((G.chain[near_] != k) & (off < 3.0) & (y[:, None] - (G.ya[near_] + G.yb[near_]) / 2 > 2.0)).any(1)
        c["over"] = on[over]
    for c in net["chains"]:
        up = c.pop("over", np.zeros(0, int))
        c["lay"][up] = 1; moved += len(up)
    return moved


class Ground:
    def __init__(self, net):
        self.terrain = net["terrain"]
        A, B, ya, yb, half, chain = [], [], [], [], [], []
        for k, c in enumerate(net["chains"]):
            on = np.flatnonzero(layers(net, c) == 0)
            w = np.array([width(net["ways"][w]["road"]) / 2 for w, _ in c["owner"]])[c["seg"]]
            A.append(c["xz"][on]); B.append(c["xz"][on + 1]); ya.append(c["y"][on]); yb.append(c["y"][on + 1]); half.append(w[on]); chain.append(np.full(len(on), k))
        self.A, self.B, self.ya, self.yb, self.half, self.chain = (np.concatenate(v) for v in (A, B, ya, yb, half, chain))
        self.tree = cKDTree((self.A + self.B) / 2)

    def __call__(self, x, z, k=32):
        P = np.c_[np.ravel(x), np.ravel(z)].astype(float)
        out, edge = np.empty(len(P)), np.empty(len(P))
        for s in range(0, len(P), 100000):
            out[s:s + 100000], edge[s:s + 100000] = self._part(P[s:s + 100000], k)
        self.edge = edge  # distance to the nearest road edge at the last points asked for
        return out

    def _part(self, P, k):
        _, idx = self.tree.query(P, k=k)
        a, d = self.A[idx], self.B[idx] - self.A[idx]
        t = np.clip(((P[:, None] - a) * d).sum(2) / np.maximum((d * d).sum(2), 1e-6), 0, 1)
        off = np.hypot(*np.moveaxis(P[:, None] - a - d * t[..., None], 2, 0))
        y = self.ya[idx] * (1 - t) + self.yb[idx] * t
        gap = np.maximum(off - self.half[idx], 0)
        # one vote per chain, from its closest segment
        order = np.argsort(off, axis=1)
        ch = np.take_along_axis(self.chain[idx], order, 1)
        first = np.ones_like(ch, bool)
        for j in range(1, k):
            first[:, j] = (ch[:, :j] != ch[:, j:j + 1]).all(1)
        gap, y, off = (np.take_along_axis(v, order, 1) for v in (gap, y, off))
        near = gap.min(1)
        w = first * np.maximum(1 - gap / REACH, 0) ** 2 / (gap ** 2 + 0.3) * 1 / (1 + off / 3)
        w[np.arange(len(P)), 0] += 1e-9
        road = (w * y).sum(1) / w.sum(1)
        far = np.clip((near - 4) / 36, 0, 1)
        far = far * far * (3 - 2 * far)
        return road * (1 - far) + self.terrain(P[:, 0], P[:, 1]) * far, near
