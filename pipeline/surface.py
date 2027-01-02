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
        along = np.abs((G.dir[near_] * G.dir[i][:, None]).sum(2)) > .9
        over = ((G.chain[near_] != k) & ~(along & (G.cut[near_] > 1)) & (off < 3.0) & (y[:, None] - (G.ya[near_] + G.yb[near_]) / 2 > 2.0)).any(1)
        c["over"] = on[over]
    for c in net["chains"]:
        up = c.pop("over", np.zeros(0, int))
        c["lay"][up] = 1; moved += len(up)
        up = np.flatnonzero(c["lay"] > 0)
        for r in np.split(up, np.flatnonzero(np.diff(up) > 1) + 1):  # the last metres of a low bridge, left over between two settled ends, would be a hole in the road
            if len(r) and r[0] > 0 and r[-1] < len(c["lay"]) - 1 and np.hypot(*np.diff(c["xz"][r[0]:r[-1] + 2], axis=0).T).sum() < 15: c["lay"][r] = 0; moved += len(r)
    return moved


def check_edges(net, G, most=.8):
    """Every road must find its own height under it, out to the edges. Beside a cut a mix-up would be metres high."""
    off = []
    for c in net["chains"]:
        on = np.flatnonzero(layers(net, c) == 0); d = np.diff(c["xz"], axis=0)[on]; d /= np.maximum(np.hypot(*d.T), 1e-9)[:, None]
        w = np.array([width(net["ways"][k]["road"]) / 2 for k, _ in c["owner"]])[c["seg"][on]]; m, y = ((c[k][on] + c[k][on + 1]) / 2 for k in ("xz", "y"))
        for s in (-.95, 0, .95):
            q = m + np.c_[-d[:, 1], d[:, 0]] * (w * s)[:, None]; e = np.abs(G(*q.T) - y); off += [(round(float(a), 1), *map(round, p)) for a, p in zip(e[e > most], q[e > most])]
    off.sort(reverse=True); print(f"road surface more than {most} m off its own height: {len(off)} places {off[:6]}")
    cut = np.vstack([c["xz"][c["cut"] > 1] for c in net["chains"]])
    if len(cut): assert not [o for o in off if np.hypot(*(cut - o[1:]).T).min() < 30], "a road beside a cut lies at the wrong height"


class Ground:
    def __init__(self, net):
        self.terrain = net["terrain"]
        A, B, ya, yb, half, chain, cut = [], [], [], [], [], [], []
        for k, c in enumerate(net["chains"]):
            on = np.flatnonzero(layers(net, c) == 0)
            w = np.array([width(net["ways"][w]["road"]) / 2 for w, _ in c["owner"]])[c["seg"]]
            A.append(c["xz"][on]); B.append(c["xz"][on + 1]); ya.append(c["y"][on]); yb.append(c["y"][on + 1]); half.append(w[on]); cut.append(c.get("cut", np.zeros(len(c["xz"])))[on]); chain.append(np.full(len(on), k))
        self.A, self.B, self.ya, self.yb, self.half, self.chain, self.cut = (np.concatenate(v) for v in (A, B, ya, yb, half, chain, cut))
        self.dir = self.B - self.A; self.dir /= np.maximum(np.hypot(*self.dir.T), 1e-9)[:, None]
        self.tree = cKDTree((self.A + self.B) / 2)

    def __call__(self, x, z, k=32):
        P = np.c_[np.ravel(x), np.ravel(z)].astype(float)
        out, edge, deep = np.empty(len(P)), np.empty(len(P)), np.zeros(len(P), bool)
        for s in range(0, len(P), 100000):
            out[s:s + 100000], edge[s:s + 100000], deep[s:s + 100000] = self._part(P[s:s + 100000], k)
        self.deep = deep  # beside a road in a cut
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
        gap, y, off, cut = (np.take_along_axis(v, order, 1) for v in (gap, y, off, self.cut[idx]))
        near = gap.min(1)
        w = first * np.maximum(1 - gap / REACH, 0) ** 2 / (gap ** 2 + 0.3) * 1 / (1 + off / 3)
        # beside a cut the road below and the street on its rim do not share a surface: each keeps its own, and a narrow strip between them belongs to the street
        deep = (np.where(gap < REACH, cut, 0).max(1) > 1)[:, None]; on = (near < .4)[:, None]; mine = np.take_along_axis(y, gap.argmin(1)[:, None], 1); level = np.where(on, mine, np.where(gap < 5, y, -np.inf).max(1)[:, None])
        w *= ~(deep & np.isfinite(level) & (np.abs(y - level) > np.where(on, .8, 2)))
        w[np.arange(len(P)), np.where(deep[:, 0] & np.isfinite(level[:, 0]), np.abs(y - level).argmin(1), 0)] += 1e-9
        road = (w * y).sum(1) / w.sum(1)
        far = np.clip((near - 4) / 36, 0, 1)
        bank = np.clip((near - .8) / 7, 0, 1); low = np.clip(np.take_along_axis(cut, gap.argmin(1)[:, None], 1)[:, 0] / 3, 0, 1); far = far * (1 - low) + bank * low  # out of a cut the land climbs at once, about as steep as the earth slopes on photos of Avenida Florestan Fernandes
        far = far * far * (3 - 2 * far)
        return road * (1 - far) + self.terrain(P[:, 0], P[:, 1]) * far, near, deep[:, 0]
