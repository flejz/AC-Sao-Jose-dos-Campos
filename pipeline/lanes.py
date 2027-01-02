"""Build the traffic lane graph and write it in the format the traffic engine reads (malha.bin, "SPT1").

Usage: python pipeline/lanes.py D:/ac-sjc/build/slice
"""
import pickle, struct, sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from network import width
from surface import Ground, check_edges, layers, settle

SPACING, CELL = 4.0, 25.0
CYCLE = ((0, 46, 90), (52, 84, 90))  # green from, green to, period: main axis, cross axis
KIND = {"motorway": 1, "trunk": 1, "primary": 3, "secondary": 3, "tertiary": 5}  # engine road types; 4 is a ramp


def right(d):
    return np.c_[-d[:, 1], d[:, 0]]


def tangent(p):
    d = np.gradient(p, axis=0) if len(p) > 2 else np.repeat(p[1:] - p[:1], 2, 0)
    return d / np.maximum(np.hypot(*d.T), 1e-6)[:, None]


def length(p):
    return np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]


def offsets(r, forward):
    """Lane centres from the way's centre line, leftmost first, positive to the driver's right."""
    c = -width(r) / 2 + r["left"] + (0 if r["oneway"] else r["back"] * r["lane"])
    n = r["fwd"] if forward else r["back"]
    return (c if forward else -c) + (np.arange(n) + 0.5) * r["lane"]


class Graph:
    def __init__(self, net):
        print(f"{settle(net)} road segments moved between bridge and ground")
        self.net, self.ground, self.lanes, self.turns = net, Ground(net), [], []; check_edges(net, self.ground)
        self._sections()
        self._connect()
        self._turnarounds()
        self._prune()

    def add(self, pts, y, **kw):
        self.lanes.append({"p": np.c_[pts, y], "next": {}, "left": None, "right": None, "node_end": None, "node_start": None, "turn": 0.0, "join": False, "stop": None, **kw})
        return len(self.lanes) - 1

    def _sections(self):
        net = self.net
        arms = defaultdict(int)
        for c in net["chains"]:
            for i, k in enumerate(c["nodes"]):
                sides = [c["owner"][j][0] for j in (i - 1, i) if 0 <= j < len(c["owner"])]
                arms[k] += sum(net["ways"][w]["road"]["main"] for w in sides)
        self.junction = {k for k, n in arms.items() if n > 2}
        self.ends = defaultdict(lambda: ([], []))  # node: sections arriving, sections leaving
        self.half = defaultdict(float)
        runs = []
        for ci, c in enumerate(net["chains"]):
            roads = [net["ways"][w]["road"] for w, _ in c["owner"]]
            shape = [(r["main"], r["fwd"], r["back"], r["lane"], r["left"], r["right"], rev) for r, (_, rev) in zip(roads, c["owner"])]
            a = 0
            for i in range(1, len(roads) + 1):
                if i == len(roads) or shape[i] != shape[a] or c["nodes"][i] in self.junction:
                    if roads[a]["main"] and c["at"][i] > c["at"][a]:
                        runs.append((ci, a, i, roads[a], c["owner"][a][1]))
                        for k in (c["nodes"][a], c["nodes"][i]):
                            self.half[k] = max(self.half[k], width(roads[a]) / 2)
                    a = i
        splits = self._splits(runs)
        for run_id, (ci, a, b, r, rev) in enumerate(runs):
            c = net["chains"][ci]
            i0, i1 = c["at"][a], c["at"][b]
            line, y = c["xz"][i0:i1 + 1], c["y"][i0:i1 + 1]
            lay = layers(net, c)
            up = np.r_[lay[i0:i1], lay[i1 - 1]] != 0
            up[1:] |= up[:-1]
            total = length(line)[-1]
            way = c["owner"][a][0]
            for fwd in (True, False):
                if not (r["fwd"] if fwd else r["back"]):
                    continue
                along = fwd != rev  # driving in the direction of the dense points?
                p, h, u = (line, y, up) if along else (line[::-1], y[::-1], up[::-1])
                n0, n1 = (c["nodes"][a], c["nodes"][b]) if along else (c["nodes"][b], c["nodes"][a])
                s, R = length(p), right(tangent(p))
                push = np.zeros(len(p))
                for other in splits.get(run_id, ()):  # both halves start at one mapped point: keep each on its own side
                    apart = cKDTree(other).query(p)[0]
                    push = np.maximum(push, np.clip(width(r) / 2 - r["left"] + 0.2 - apart / 2, 0, None))
                cut = [min(max(self.half[k] + 3, 6) if k in self.junction else 4, total * 0.35) for k in (n0, n1)]
                t = np.linspace(cut[0], total - cut[1], max(2, int((total - sum(cut)) / 3) + 1))
                ids = []
                for o in offsets(r, fwd):
                    q = p + R * (o + push)[:, None]
                    q = np.c_[np.interp(t, s, q[:, 0]), np.interp(t, s, q[:, 1])]
                    deck = np.interp(t, s, h)
                    yy = np.where(np.interp(t, s, u.astype(float)) > 0, deck, self.ground(q[:, 0], q[:, 1]))
                    ids.append(self.add(q, yy, road=r, way=way, node_start=n0, node_end=n1, connector=False, prio=-r["rank"], two_way=not r["oneway"], chain=ci, flared=bool(push.max() > 0.1)))
                for m, l in enumerate(ids):
                    self.lanes[l]["left"] = ids[m - 1] if m else None
                    self.lanes[l]["right"] = ids[m + 1] if m + 1 < len(ids) else None
                self.ends[n1][0].append(ids); self.ends[n0][1].append(ids)

    def _splits(self, runs):
        """Where two one-way halves of a road start at one point, or pinch closer than their lanes allow: run -> centre lines of its opposite half."""
        at = defaultdict(list)
        for n, (ci, a, b, r, rev) in enumerate(runs):
            c = self.net["chains"][ci]; line = c["xz"][c["at"][a]:c["at"][b] + 1]
            for k, p, leaves in ((c["nodes"][a], line, not rev), (c["nodes"][b], line[::-1], rev)):
                far = p[min(len(p) - 1, 8)] - p[0]
                at[k].append((n, r["oneway"], leaves, far / max(np.hypot(*far), 1e-6), line))
        out = defaultdict(list)
        for arms in at.values():
            for i, one, leaves, d, line in arms:
                for j, one2, leaves2, d2, line2 in arms:
                    if one and one2 and leaves != leaves2 and d @ d2 > 0.75:
                        out[i].append(line2)
        one = [(n, self.net["chains"][ci], a, b, r, rev) for n, (ci, a, b, r, rev) in enumerate(runs) if r["oneway"]]
        cut = [slice(c["at"][a], c["at"][b] + 1) for _, c, a, b, _, _ in one]
        P = np.vstack([c["xz"][q] for (_, c, *_), q in zip(one, cut)]); Y = np.concatenate([c["y"][q] for (_, c, *_), q in zip(one, cut)])
        D = np.vstack([tangent(c["xz"][q]) * (-1 if rev else 1) for (_, c, _, _, _, rev), q in zip(one, cut)])
        W = np.concatenate([np.full(q.stop - q.start, width(r) / 2 - r["left"]) for (*_, r, _), q in zip(one, cut)])
        I = np.repeat(np.arange(len(one)), [q.stop - q.start for q in cut])
        i, j = cKDTree(P).query_pairs(18, output_type="ndarray").T
        i, j = np.r_[i, j], np.r_[j, i]
        d = P[j] - P[i]; ahead = np.abs((d * D[i]).sum(1)); left = -(d * right(D[i])).sum(1)
        ok = ((D[i] * D[j]).sum(1) < -0.94) & (ahead < 2) & (left > 0) & (np.abs(Y[i] - Y[j]) < 1.5) & (W[i] - left / 2 > 0.4)
        for u, v in set(zip(I[i[ok]].tolist(), I[j[ok]].tolist())):
            out[one[u][0]].append(P[I == v])
        return out

    def _link(self, a, b, share, turn=0.0, uturn=False):
        A, B = self.lanes[a], self.lanes[b]
        p, q = A["p"][-1], B["p"][0]
        d0, d1 = tangent(A["p"][:, :2])[-1], tangent(B["p"][:, :2])[0]
        gap = np.hypot(*(q - p)[:2])
        if uturn:  # drive on past whichever end is further out, turn in a half ellipse, come back
            n = np.array([-d0[1], d0[0]])
            reach = max(0.0, (q[:2] - p[:2]) @ d0) + 2
            a0, b0 = p[:2] + d0 * reach, q[:2] - d1 * (reach - (q[:2] - p[:2]) @ d0)
            mid, half = (a0 + b0) / 2, (a0 - b0) / 2
            phi = np.linspace(0, np.pi, 13)[:, None]
            curve = np.vstack([p[:2], mid + half * np.cos(phi) + d0 * max(np.hypot(*half), 6) * np.sin(phi), q[:2]])
            s = length(curve)
            t = np.linspace(0, 1, max(4, int(s[-1] / 1.5)))[:, None]
            xz = np.c_[np.interp(t[:, 0] * s[-1], s, curve[:, 0]), np.interp(t[:, 0] * s[-1], s, curve[:, 1])]
        else:
            t = np.linspace(0, 1, max(3, int(gap * 1.1 / 1.5) + 2))[:, None]
            m = max(gap, 0.5)
            h = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
            xz = h[0] * p[:2] + h[1] * d0 * m + h[2] * q[:2] + h[3] * d1 * m
        lin = p[2] + (q[2] - p[2]) * t[:, 0]
        g = self.ground(xz[:, 0], xz[:, 1])
        fade = np.minimum(1, 4 * np.minimum(t[:, 0], 1 - t[:, 0]))
        if uturn and np.abs(np.diff(g)).max() > 0.15 * 1.5:
            g = lin  # the loop crosses an embankment
        if uturn and max(abs(g[0] - lin[0]), abs(g[-1] - lin[-1])) > 0.3:
            g = lin  # the lanes end on a bridge
        y = lin + (g - lin) * fade if uturn else np.where(np.abs(g - lin) < 1.2, lin + (g - lin) * fade, lin)
        r = A["road"] if A["road"]["rank"] >= B["road"]["rank"] else B["road"]
        c = self.add(xz, y, road=r, way=None, connector=True, prio=A["prio"] - (0.0 if abs(turn) < 0.35 else 1.5 if turn > 0 else 1.0), turn=turn, two_way=False, chain=None, uturn=uturn, flared=not uturn and bool(A.get("flared") or B.get("flared")))
        A["next"][c] = share
        self.lanes[c]["next"][b] = 1.0
        if uturn:
            self.turns.append(self.lanes[c]["p"])
        return c

    def _connect(self):
        banned, only = set(), {}
        ids = [w["id"] for w in self.net["ways"]]
        for f, via, t, kind in self.net["restrictions"]:
            if kind.startswith("no_"):
                banned.add((f, via, t))
            elif kind.startswith("only_"):
                only[(f, via)] = t
        for node, (arrive, leave) in self.ends.items():
            for I in arrive:
                A = self.lanes[I[0]]
                hi = tangent(A["p"][:, :2])[-1]
                fro = ids[A["way"]]
                outs = []
                for O in leave:
                    B = self.lanes[O[0]]
                    to = ids[B["way"]]
                    ho = tangent(B["p"][:, :2])[0]
                    ang = np.arctan2(hi[1] * ho[0] - hi[0] * ho[1], hi @ ho)  # left positive
                    if abs(ang) > 2.6 or (fro, node, to) in banned or only.get((fro, node), to) != to:
                        continue
                    outs.append((ang, O, B["road"]))
                if not outs:
                    continue
                straight = min(outs, key=lambda o: abs(o[0]) + 0.12 * max(0, o[2]["rank"] - A["road"]["rank"]))
                for o in outs:
                    ang, O, r = o
                    if o is straight:
                        rt = np.array([-hi[1], hi[0]])
                        side = lambda ls, e: np.array([self.lanes[l]["p"][e, :2] @ rt for l in ls])
                        si, so = side(I, -1), side(O, 0)
                        if abs(ang) > 0.6:  # a real bend: line the lanes up by order, not by position
                            si, so = si - si.mean(), so - so.mean()
                        pairs = {(int(np.abs(si - x).argmin()), j) for j, x in enumerate(so)}
                        for i in set(range(len(I))) - {i for i, _ in pairs}:
                            pairs.add((i, int(np.abs(so - si[i]).argmin())))
                        for i, j in sorted(pairs):
                            self._link(I[i], O[j], 1.0, ang)
                    else:
                        share = 0.3 if r["rank"] <= A["road"]["rank"] else 0.18
                        i, j = (0, 0) if ang > 0 else (-1, -1)
                        self._link(I[i], O[j], share, ang)

    def _turnarounds(self):
        """Where the map ends, traffic turns back on the opposite carriageway."""
        leaving = [O for _, out in self.ends.values() for O in out]
        fed = {k for l in self.lanes for k in l["next"]}
        P = np.array([self.lanes[O[0]]["p"][0] for O in leaving]); D = np.array([tangent(self.lanes[O[0]]["p"][:, :2])[0] for O in leaving])
        fresh = np.array([0 if O[0] not in fed else 40 for O in leaving])
        options = []
        for arrive, _ in self.ends.values():
            for I in arrive:
                l = self.lanes[I[0]]
                if any(self.lanes[i]["next"] for i in I):
                    continue
                p, d = l["p"][-1], tangent(l["p"][:, :2])[-1]
                dist = np.hypot(*(P - p)[:, :2].T)
                same = np.array([0 if self.lanes[O[0]]["road"]["name"] == l["road"]["name"] else 45 for O in leaving])
                ok = (dist < 90) & (D @ d < -0.5) & (np.abs(P[:, 2] - p[2]) < 5)
                options += [(dist[k] + fresh[k] + same[k], n, k, I) for n, k in enumerate(np.flatnonzero(ok))]
        done, taken = set(), set()
        for again in (False, True):  # each carriageway gets its own way back; sharing only when none is left
            for _, _, k, I in sorted(options, key=lambda o: o[0]):
                if I[0] in done or (k in taken and not again):
                    continue
                done.add(I[0]); taken.add(k)
                O = leaving[k]
                for n, i in enumerate(I):  # nested: the inner lane stays inside
                    self._link(i, O[min(n, len(O) - 1)], 1.0, 3.1, uturn=True)

    def _prune(self):
        """Drop lanes that lead nowhere, then renumber."""
        live = set(range(len(self.lanes)))
        while True:
            dead = {i for i in live if not any(k in live for k in self.lanes[i]["next"])}
            if not dead:
                break
            live -= dead
        self.dropped_m = sum(length(self.lanes[i]["p"])[-1] for i in range(len(self.lanes)) if i not in live and not self.lanes[i]["connector"])
        # a connector nobody can enter only creates false conflicts
        fed = {k for i in live for k in self.lanes[i]["next"]}
        live -= {i for i in live if self.lanes[i]["connector"] and i not in fed}
        new = {old: n for n, old in enumerate(sorted(live))}
        keep = []
        for old in sorted(live):
            l = self.lanes[old]
            l["next"] = {new[k]: v for k, v in l["next"].items() if k in new}
            l["left"], l["right"] = new.get(l["left"]), new.get(l["right"])
            keep.append(l)
        self.lanes = keep

    def signals(self):
        net = self.net
        lit = [net["pos"][k] for k, t in net["tags"].items() if t.get("highway") == "traffic_signals" and k in net["pos"]]
        nodes = [k for k in self.junction if k in net["pos"]]
        if not lit or not nodes:
            return []
        near = cKDTree(lit).query([net["pos"][k] for k in nodes])[0] < 28
        nodes = [k for k, n in zip(nodes, near) if n]
        if not nodes:
            return []
        P = np.array([net["pos"][k] for k in nodes])
        group = np.arange(len(nodes))
        for i, j in cKDTree(P).query_pairs(38):  # dual carriageways cross at several nodes that share one controller
            group[group == group[j]] = group[i]
        where = dict(zip(nodes, group))
        arms = defaultdict(list)
        for i, l in enumerate(self.lanes):
            if not l["connector"] and l["node_end"] in where:
                inner = l["node_start"] in where and where[l["node_start"]] == where[l["node_end"]]
                if not inner and length(l["p"])[-1] > 14:
                    arms[where[l["node_end"]]].append(i)
        out = []
        for g, ls in arms.items():
            best = min(ls, key=lambda i: (self.lanes[i]["road"]["rank"], -length(self.lanes[i]["p"])[-1]))
            axis = tangent(self.lanes[best]["p"][:, :2])[-1]
            phase = {i: int(abs(tangent(self.lanes[i]["p"][:, :2])[-1] @ axis) < 0.7) for i in ls}
            if len(set(phase.values())) < 2:
                continue
            for i, f in phase.items():
                self.lanes[i]["stop"] = f
            c = P[group == g].mean(0)
            out.append({"x": c[0], "z": c[1], "lanes": ls})
        return out


def sample(l):
    p = l["p"]
    s = length(p)
    n = max(1, int(round(s[-1] / SPACING)))
    t = np.linspace(0, s[-1], n + 1)
    q = np.c_[[np.interp(t, s, p[:, k]) for k in range(3)]].T
    return s[-1], n, q


def speeds(l, q, total):
    """Comfortable speed at each node: 2.2 m/s² sideways, braking at 2 m/s² towards slower parts."""
    cap = max(l["road"]["limit"] / 3.6 * 1.05, 5)
    d = tangent(q[:, :2])
    step = total / (len(q) - 1)
    bend = np.zeros(len(q))
    turn = np.abs(np.arctan2(d[:-1, 0] * d[1:, 1] - d[:-1, 1] * d[1:, 0], (d[:-1] * d[1:]).sum(1)))
    bend[:-1] = turn / max(step, 0.3); bend[1:] = np.maximum(bend[1:], bend[:-1])
    return np.minimum(cap, np.sqrt(2.2 / np.maximum(bend, 1e-4))).clip(2.2, 25)


def conflicts(G, S):
    """Stretches where two lanes share space. Returns rows (lane, from, to, other, from, to, kind, priority, gap)."""
    pts, who, at, dirs = [], [], [], []
    for i, l in enumerate(G.lanes):
        s = length(l["p"])
        t = np.arange(0, s[-1] + 0.5, 1.0).clip(0, s[-1])
        q = np.c_[[np.interp(t, s, l["p"][:, k]) for k in range(3)]].T
        pts.append(q); who.append(np.full(len(t), i)); at.append(t); dirs.append(tangent(q[:, :2]) if len(q) > 1 else np.zeros((1, 2)))
    pts, who, at, dirs = np.vstack(pts), np.concatenate(who), np.concatenate(at), np.vstack(dirs)
    pairs = cKDTree(pts[:, :2]).query_pairs(2.1, output_type="ndarray")
    a, b = who[pairs[:, 0]], who[pairs[:, 1]]
    ok = (a != b) & (np.abs(pts[pairs[:, 0], 2] - pts[pairs[:, 1], 2]) < 3)
    pairs = pairs[ok]; a, b = who[pairs[:, 0]], who[pairs[:, 1]]
    flip = a > b
    pairs[flip] = pairs[flip][:, ::-1]; a, b = who[pairs[:, 0]], who[pairs[:, 1]]
    order = np.lexsort((b, a)); pairs, a, b = pairs[order], a[order], b[order]
    cuts = np.flatnonzero(np.r_[True, (np.diff(a) != 0) | (np.diff(b) != 0), True])
    rows = []
    for u, v in zip(cuts[:-1], cuts[1:]):
        i, j = int(a[u]), int(b[u])
        if j in G.lanes[i]["next"] or i in G.lanes[j]["next"]:
            continue
        si, sj = at[pairs[u:v, 0]], at[pairs[u:v, 1]]
        o = np.argsort(si); si, sj, pq = si[o], sj[o], pairs[u:v][o]
        if not G.lanes[i]["connector"] and not G.lanes[j]["connector"] and G.lanes[i]["node_end"] != G.lanes[j]["node_end"] and G.lanes[i]["node_start"] != G.lanes[j]["node_start"] and np.median(np.hypot(*(pts[pq[:, 0], :2] - pts[pq[:, 1], :2]).T)) > 1.5 and abs(np.median((dirs[pq[:, 0]] * dirs[pq[:, 1]]).sum(1))) > 0.9:
            continue  # two roads running side by side, drawn a little too wide: they do not merge here
        for part in np.split(np.arange(len(si)), np.flatnonzero(np.diff(si) > 6) + 1):
            x, y = si[part], sj[part]
            gap = np.hypot(*(pts[pq[part, 0], :2] - pts[pq[part, 1], :2]).T).min()
            same = np.median((dirs[pq[part, 0]] * dirs[pq[part, 1]]).sum(1)) > 0.75
            Li, Lj = S[i][0], S[j][0]
            pad = 1.0
            pr = np.sign(round(G.lanes[i]["prio"] - G.lanes[j]["prio"], 2))
            rows.append((i, max(0, x.min() - pad), min(Li, x.max() + pad), j, max(0, y.min() - pad), min(Lj, y.max() + pad), 2 if same else 1, int(pr), gap))
    return rows


def write(G, path):
    S = [sample(l) for l in G.lanes]
    nf = len(S)
    f0 = np.cumsum([0] + [n + 1 for _, n, _ in S])
    Q = np.vstack([q for *_, q in S])
    T = np.vstack([tangent(q[:, :2]) for *_, q in S])
    # tangents continue through the joints, so the engine's curves have no kinks
    F = {}
    ids = lambda f: [f(l) for l in G.lanes]
    back = defaultdict(list)
    for i, l in enumerate(G.lanes):
        for k in l["next"]:
            back[k].append(i)
    speed = [speeds(l, q, L) for l, (L, _, q) in zip(G.lanes, S)]
    for _ in range(4):  # brake in time, also for what comes after this lane
        for i, l in enumerate(G.lanes):
            v = speed[i]
            v[-1] = min(v[-1], max(speed[k][0] for k in l["next"]))
            d = S[i][0] / S[i][1]
            for j in range(len(v) - 2, -1, -1):
                v[j] = min(v[j], np.sqrt(v[j + 1] ** 2 + 4 * d))
    kind = ids(lambda l: 4 if l["road"]["link"] else KIND.get(l["road"]["kind"], 5))
    F["fn"] = ("i", 1, [n for _, n, _ in S]); F["fL"] = ("i", 1e-3, [L for L, *_ in S])
    F["ftipo"] = ("B", 1, kind); F["flarg"] = ("h", 1e-3, ids(lambda l: l["road"]["lane"]))
    F["falc"] = F["flongo"] = ("h", 1, [3000] * nf)
    F["fnuc"] = ("B", 1, [1] * nf)
    F["fmao"] = ("h", 1e-2, ids(lambda l: 9 if not l["two_way"] or l["left"] is not None else l["road"]["lane"]))
    F["pxn"] = ("B", 1, ids(lambda l: len(l["next"]))); F["px"] = ("i", 1, [k + 1 for l in G.lanes for k in l["next"]])
    F["pp"] = ("h", 1e-4, [v / sum(l["next"].values()) for l in G.lanes for v in l["next"].values()])
    F["ann"] = ("B", 1, [len(back[i]) for i in range(nf)]); F["an"] = ("i", 1, [k + 1 for i in range(nf) for k in back[i]])
    stops = [(L - 1.0, *CYCLE[l["stop"]]) if l["stop"] is not None else None for l, (L, *_) in zip(G.lanes, S)]
    F["smn"] = ("B", 1, [int(s is not None) for s in stops])
    for name, col, fmt, e in (("sms", 0, "i", 1e-3), ("smv", 1, "h", 1), ("sma", 2, "h", 1), ("smc", 3, "h", 1)):
        F[name] = (fmt, e, [s[col] for s in stops if s])
    Z = [[] for _ in range(nf)]
    for m, (i, a0, a1, j, b0, b1, t, p, gap) in enumerate(conflicts(G, S)):
        wide = 0.3 if G.lanes[i]["connector"] or G.lanes[j]["connector"] else 0.05
        Z[i].append((a0, a1, j + 1, b0, b1, t, p, 2 * m + 1, gap, wide)); Z[j].append((b0, b1, i + 1, a0, a1, t, -p, 2 * m + 2, gap, wide))
    Z = [sorted(z) for z in Z]
    F["zn"] = ("i", 1, [len(z) for z in Z])
    flat = [z for zs in Z for z in zs]
    for c, (name, fmt, e) in enumerate((("za0", "i", 1e-3), ("za1", "i", 1e-3), ("zo", "i", 1), ("zb0", "i", 1e-3), ("zb1", "i", 1e-3), ("zt", "B", 1), ("zp", "h", 1), ("zid", "i", 1), ("zv", "h", 1e-2), ("zw", "h", 1e-2))):
        F[name] = (fmt, e, [z[c] for z in flat])
    F["nx"], F["ny"], F["nz"] = ("i", 1e-3, Q[:, 0]), ("i", 1e-3, Q[:, 2]), ("i", 1e-3, Q[:, 1])
    F["tx"], F["tz"] = ("h", 3.125e-5, T[:, 0]), ("h", 3.125e-5, T[:, 1])
    F["nr"] = ("h", 1e-4, np.zeros(len(Q))); F["nv"] = ("h", 1e-2, np.concatenate(speed))
    F["nl"] = ("B", 1, np.repeat(ids(lambda l: min(127, l["road"]["limit"])), [n + 1 for _, n, _ in S])); F["nc"] = ("B", 1, np.zeros(len(Q)))
    for side, a, b in (("left", "eF", "eS"), ("right", "dF", "dS")):
        lane, dist = np.zeros(len(Q)), np.zeros(len(Q))
        for i, l in enumerate(G.lanes):
            if l[side] is not None:
                s = slice(f0[i], f0[i + 1])
                lane[s] = l[side] + 1; dist[s] = np.linspace(0, S[l[side]][0], S[i][1] + 1)
        F[a], F[b] = ("h", 1, lane), ("i", 1e-2, dist)
    gx0, gz0 = (np.floor(Q[:, :2].min(0) / CELL) * CELL).astype(int)
    cx, cz = ((Q[:, 0] - gx0) // CELL).astype(int), ((Q[:, 1] - gz0) // CELL).astype(int)
    gnx, gnz = cx.max() + 1, cz.max() + 1
    cell = cz * gnx + cx
    F["gn"] = ("h", 1, np.bincount(cell, minlength=gnx * gnz)); F["gi"] = ("i", 1, np.argsort(cell, kind="stable") + 1)
    F["vis"] = ("B", 2, [])
    out = [b"SPT1", struct.pack("<8i", nf, len(Q), gx0, gz0, gnx, gnz, int(CELL), len(F))]
    lim = {"B": (0, 255), "h": (-32768, 32767), "i": (-2 ** 31, 2 ** 31 - 1)}
    for name, (fmt, e, v) in F.items():
        v = np.rint(np.asarray(v, float) / e)
        assert not len(v) or (v.min() >= lim[fmt][0] and v.max() <= lim[fmt][1]), f"{name} does not fit"
        raw = v.astype({"B": "u1", "h": "<i2", "i": "<i4"}[fmt]).tobytes()
        out.append(name.ljust(8).encode() + fmt.encode() + b"\0\0\0" + struct.pack("<i", len(v)) + f"{e:g}".ljust(12).encode() + raw + b"\0" * (-len(raw) % 4))
    Path(path).write_bytes(b"".join(out))
    return S, flat


def check(G, S, flat, lights):
    joint = max(np.linalg.norm(l["p"][-1] - G.lanes[k]["p"][0]) for l in G.lanes for k in l["next"])
    fed = {k for l in G.lanes for k in l["next"]}
    steep = max(np.abs(np.diff(q[:, 2])).max() / (L / n) for L, n, q in S if L > 6)
    km = sum(L for l, (L, *_) in zip(G.lanes, S) if not l["connector"]) / 1000
    print(f"{len(S)} lanes ({km:.1f} km driven, {G.dropped_m / 1000:.1f} km dropped as dead ends), {len(flat) // 2} conflicts, {len(lights)} signal groups, {len(G.turns)} turnaround lanes")
    print(f"largest gap at a lane joint {joint * 100:.1f} cm; steepest lane {steep * 100:.0f}%; lanes nobody enters: {sum(i not in fed for i in range(len(S)))}")
    assert joint < 0.05 and all(l["next"] for l in G.lanes)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    net = pickle.load(open(out / "heights.pkl", "rb"))
    G = Graph(net)
    lights = G.signals()
    S, flat = write(G, out / "malha.bin")
    check(G, S, flat, lights)
    pickle.dump({"lanes": G.lanes, "turns": G.turns, "lights": lights}, open(out / "lanes.pkl", "wb"))
