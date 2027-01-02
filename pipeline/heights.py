"""Give every road a smooth height profile, using a terrain model only as a soft guide.

Heights are solved for the whole network at once (least squares): stay near the terrain, bend gently, share the height at
junctions, and keep clearance where one road passes over another.

Usage: python pipeline/heights.py D:/ac-sjc/data D:/ac-sjc/build/slice
"""
import pickle, sys, urllib.request
from collections import Counter
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from scipy import sparse
from scipy.ndimage import binary_dilation, gaussian_filter, gaussian_filter1d, map_coordinates, maximum_filter1d, grey_opening
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

import network, survey

TIE = 1.5  # how firmly overlapping roads share one height; at 6 some streets float 10 m above the ground
LEVEL = 0.8  # metres; overlapping roads further apart than this are on different levels
CLEARANCE = 6.0  # road surface to road surface: 5 m of headroom plus the deck
DATUM = 550.0  # metres above sea level at y = 0
GLO30 = "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S24_00_W046_00_DEM/Copernicus_DSM_COG_10_S24_00_W046_00_DEM.tif"


class Terrain:
    """Bare-ground estimate on a local grid. Swap `load` to use a better source."""

    def __init__(self, data_dir, box, cell=15.0):
        self.x0, self.z0, x1, z1 = box
        self.cell = cell
        gx, gz = np.arange(self.x0, x1 + cell, cell), np.arange(self.z0, z1 + cell, cell)
        raw = self.load(Path(data_dir), *np.meshgrid(gx, gz))
        # GLO-30 sees roofs and treetops: take local lows, then smooth away the steps
        low = grey_opening(gaussian_filter(raw, 12 / cell), size=int(90 / cell) | 1)  # an opening takes buildings away but leaves the edge of a cliff where it is
        self.grid = gaussian_filter(low, 22 / cell)
        self.grid += np.median(gaussian_filter(raw, 60 / cell) - self.grid) * 0.5 - DATUM

    @staticmethod
    def load(data_dir, X, Z):
        path = data_dir / "glo30_S24_W046.tif"
        if not path.exists():
            urllib.request.urlretrieve(GLO30, path)
        back = Transformer.from_crs(network._TM.target_crs, "EPSG:4326", always_xy=True)
        lon, lat = back.transform(X, -Z)
        with rasterio.open(path) as src:
            inv = ~src.transform
            c, r = inv * (lon, lat)
            r0, c0 = int(r.min()) - 3, int(c.min()) - 3
            win = src.read(1, window=((r0, int(r.max()) + 4), (c0, int(c.max()) + 4)))
        return map_coordinates(win.astype(float), [r - 0.5 - r0, c - 0.5 - c0], order=3, mode="nearest")

    def __call__(self, x, z):
        return map_coordinates(self.grid, [(np.asarray(z) - self.z0) / self.cell, (np.asarray(x) - self.x0) / self.cell], order=1, mode="nearest")


def dig(net):
    """Depth of every road point below the land, for roads that run in a cut (survey: cuts). Slip roads that join such a road go down with it."""
    for c in net["chains"]:
        c["cut"] = np.zeros(len(c["xz"]))
    for o in survey.things("cuts"):
        path = np.array(o["path"], float); line = shapely.LineString(path[:, :2]); at = np.r_[0, np.cumsum(np.hypot(*np.diff(path[:, :2], axis=0).T))]
        named = [c for c in net["chains"] if any(net["ways"][w]["road"]["name"] == o["road"] for w, _ in c["owner"])]
        assert named, f"cut: no road called {o['road']}"
        nodes = {k for c in named for k in c["nodes"]}
        for c in net["chains"]:
            own = any(c is k for k in named)
            if own or (net["ways"][c["owner"][0][0]]["road"]["link"] and nodes & set(c["nodes"])):
                p = shapely.points(c["xz"]); far = shapely.distance(line, p)
                c["cut"] = np.maximum(c["cut"], np.interp(shapely.line_locate_point(line, p), at, path[:, 2]) * np.clip((70 - far) / 20 if own else (40 - far) / 20, 0, 1))


def crossings(net):
    """Places where chains cross without sharing a node: (upper chain, index, lower chain, index)."""
    ch, ways = net["chains"], net["ways"]
    lines = [shapely.LineString(c["xz"]) for c in ch]
    tree = shapely.STRtree(lines)
    found, odd = [], 0
    A, B = tree.query(lines, predicate="intersects")
    for a, b in zip(A, B):
        if a >= b:
            continue
        shared = [net["pos"][k] for k in set(ch[a]["nodes"]) & set(ch[b]["nodes"])]
        for p in shapely.get_parts(lines[a].intersection(lines[b])):
            q = np.array(p.representative_point().coords[0])
            if any(np.hypot(*(q - s)) < 12 for s in shared):
                continue
            i, j = (int(np.argmin(np.hypot(*(ch[k]["xz"] - q).T))) for k in (a, b))
            la, lb = (ways[ch[k]["owner"][ch[k]["seg"][min(m, len(ch[k]["seg"]) - 1)]][0]]["road"]["layer"] for k, m in ((a, i), (b, j)))
            if la == lb:
                odd += 1
            else:
                found.append((a, i, b, j) if la > lb else (b, j, a, i))
    return found, odd


def solve(net, terrain):
    ch, ways = net["chains"], net["ways"]
    start = np.cumsum([0] + [len(c["xz"]) for c in ch])
    n = start[-1]
    xz = np.vstack([c["xz"] for c in ch])
    cut = np.concatenate([c["cut"] for c in ch]); ground = terrain(xz[:, 0], xz[:, 1]) - cut
    free = np.zeros(n, bool)  # on bridges and in tunnels the terrain says nothing about the road
    stiff = np.ones(n)
    for c, s in zip(ch, start):
        layer = np.array([ways[w]["road"]["layer"] for w, _ in c["owner"]])[c["seg"]]
        m = layer != 0
        free[s:s + len(m)] |= m; free[s + 1:s + 1 + len(m)] |= m
        stiff[s:s + len(c["xz"])] = 1.0 if c["rank"] > 4 else 2.5 if c["rank"] >= 2 else 5.0
    rows, cols, vals, rhs, k = [], [], [], [], 0

    def add(ix, w, b):
        nonlocal k
        ix, w = np.atleast_2d(ix), np.atleast_2d(w)
        m = len(ix)
        rows.append(np.repeat(np.arange(k, k + m), ix.shape[1])); cols.append(ix.ravel()); vals.append(np.broadcast_to(w, ix.shape).ravel()); rhs.append(np.broadcast_to(b, m)); k += m

    keep = np.flatnonzero(~free)
    add(keep[:, None], np.full((len(keep), 1), 0.05), ground[keep] * 0.05)
    add(np.arange(n)[:, None], np.full((n, 1), 1e-4), ground * 1e-4)
    for c, s in zip(ch, start):
        m = len(c["xz"])
        if m > 2:
            i = np.arange(s, s + m - 2)
            add(np.c_[i, i + 1, i + 2], stiff[i][:, None] * np.array([[12.0, -24.0, 12.0]]), 0.0)
        i = np.arange(s, s + m - 1)
        add(np.c_[i, i + 1], np.tile([0.25, -0.25], (m - 1, 1)), 0.0)
    where = {}
    for c, s in zip(ch, start):
        for i, node in zip(c["at"], c["nodes"]):
            where.setdefault(node, []).append(s + i)
    same = np.array([(v[0], b) for v in where.values() for b in v[1:] if b != v[0]])
    if len(same):
        add(same, np.array([[300.0, -300.0]]), 0.0)
    # carriageways side by side sit on the same ground: pull them together, gently, so crossovers and verges are not cliffs
    cross, odd = crossings(net)
    pairs = np.array([(start[a] + i, start[b] + j) for a, i, b, j in cross]).reshape(-1, 2)
    beside = ~free  # the first metres of a bridge too, unless they are already over another road
    for c, s in zip(ch, start):
        f = free[s:s + len(c["xz"])]
        low = np.r_[True, ~f, True]
        beside[s:s + len(f)] |= binary_dilation(low, iterations=8)[1:-1]
    for i in pairs.ravel():
        beside[max(0, i - 6):i + 7] &= ~free[max(0, i - 6):i + 7]
    ids = np.flatnonzero(beside)
    chain = np.repeat(np.arange(len(ch)), [len(c["xz"]) for c in ch])[ids]
    side = cKDTree(xz[ids]).query_pairs(22, output_type="ndarray")
    side = side[chain[side[:, 0]] != chain[side[:, 1]]]; deep = cut[ids] > 1; has = [set(c["nodes"]) for c in ch]
    side = side[(deep[side[:, 0]] == deep[side[:, 1]]) | np.array([bool(has[a] & has[b]) for a, b in chain[side]], bool)]  # a street on the rim of a cut stays up there
    merge = np.empty((0, 2), int)
    if len(side):
        gap = np.hypot(*(xz[ids[side[:, 0]]] - xz[ids[side[:, 1]]]).T)
        w = (0.12 * (1 - gap / 23) + 0.8 * np.clip(1 - gap / 12, 0, 1))[:, None]
        add(ids[side], w * np.array([[1.0, -1.0]]), 0.0)
        # where two roads really overlap, as in a merge, they are one surface; each point is tied to its nearest neighbour below
        half = np.concatenate([np.array([network.width(ways[w]["road"]) / 2 for w, _ in c["owner"]])[np.r_[c["seg"], c["seg"][-1]]] for c in ch])[ids]
        both = np.r_[side, side[:, ::-1]]; g2 = np.r_[gap, gap]; order = np.lexsort((g2, chain[both[:, 1]], both[:, 0])); both, g2 = both[order], g2[order]
        first = np.r_[True, (np.diff(both[:, 0]) != 0) | (np.diff(chain[both[:, 1]]) != 0)] & (g2 < half[both[:, 0]] + half[both[:, 1]])
        merge = ids[both[first]]
    active = np.zeros(len(pairs), bool)
    for tied in (False, True):  # first without the ties, to see which overlapping roads really are on one level
        if tied:
            near = merge[np.abs(h[merge[:, 0]] - h[merge[:, 1]]) < LEVEL]; add(near, TIE * np.array([[1.0, -1.0]]), 0.0)
        for _ in range(8):
            R, C, V, B = (np.concatenate(v) for v in (rows, cols, vals, rhs))
            if active.any():
                p = pairs[active]; m = len(p)
                R, C, V, B = np.r_[R, np.repeat(np.arange(k, k + m), 2)], np.r_[C, p.ravel()], np.r_[V, np.tile([60.0, -60.0], m)], np.r_[B, np.full(m, 60 * (CLEARANCE + 0.1))]
            A = sparse.csr_matrix((V, (R, C)), shape=(k + active.sum(), n))
            h = spsolve((A.T @ A).tocsc(), A.T @ B)
            low = (h[pairs[:, 0]] - h[pairs[:, 1]] < CLEARANCE - 0.05) & ~active if len(pairs) else active
            if not low.any():
                break
            active |= low
    for c, s in zip(ch, start):
        c["y"] = h[s:s + len(c["xz"])]
    return {"ground": ground, "pairs": pairs, "h": h, "odd": odd, "same": same, "free": free}


def check(net, info):
    grades = []
    for c in net["chains"]:
        d = np.hypot(*np.diff(c["xz"], axis=0).T)
        g = np.abs(np.diff(c["y"])) / np.maximum(d, 0.5)
        r = net["ways"][c["owner"][0][0]]["road"]
        grades.append((g.max(), r["name"] or r["kind"], round(float(c["xz"][g.argmax()][0])), round(float(c["xz"][g.argmax()][1])), r["main"]))
    main = sorted((g for g in grades if g[4]), reverse=True)
    h, p = info["h"], info["pairs"]
    clear = (h[p[:, 0]] - h[p[:, 1]]) if len(p) else np.array([99.0])
    step = np.abs(h[info["same"][:, 0]] - h[info["same"][:, 1]]).max()
    print(f"heights {h.min():.0f}..{h.max():.0f} m; road minus terrain (ground roads) 5/50/95%: {np.round(np.percentile((h - info['ground'])[~info['free']], [5, 50, 95]), 1)}")
    print(f"{len(p)} crossings, lowest clearance {clear.min():.2f} m; {info['odd']} crossings on one level without a shared node; largest step at a junction {step * 100:.1f} cm")
    print("steepest main roads:", [(f"{g * 100:.0f}%", *r[:3]) for g, *r in main[:8]])
    assert np.isfinite(h).all() and step < 0.05 and clear.min() > CLEARANCE - 0.6


def clear_ramps(net):
    """A ramp mapped too close to the road beside it would hang over its lanes: move the ramp sideways until both fit."""
    ch, half = net["chains"], [network.width(w["road"]) / 2 for w in net["ways"]]
    P = np.vstack([c["xz"][:-1] for c in ch]); Y = np.concatenate([c["y"][:-1] for c in ch])
    D = np.vstack([np.diff(c["xz"], axis=0) for c in ch]); D /= np.maximum(np.hypot(*D.T), 1e-9)[:, None]
    C = np.repeat(np.arange(len(ch)), [len(c["seg"]) for c in ch]); W = np.concatenate([[half[c["owner"][j][0]] for j in c["seg"]] for c in ch])
    a, b = cKDTree(P).query_pairs(12, output_type="ndarray").T
    a, b = np.where(Y[a] > Y[b], a, b), np.where(Y[a] > Y[b], b, a)  # a is the higher one
    d = P[a] - P[b]; side = d[:, 1] * D[a, 0] - d[:, 0] * D[a, 1]; dy = Y[a] - Y[b]; deep = np.concatenate([c["cut"][:-1] for c in ch])[b] > 1; over = W[a] + W[b] + np.where(deep, 1.0, .5) - np.abs(side)  # room for a wall
    ok = (C[a] != C[b]) & (np.abs((D[a] * D[b]).sum(1)) > .94) & (np.abs((d * D[a]).sum(1)) < 2) & (dy > .5) & ((dy < 5) | deep) & (over > .3)
    uses, moved = Counter(k for c in ch for k in set(c["nodes"])), []
    for k in np.unique(C[a[ok]]):
        c, on = ch[k], ok & (C[a] == k)
        at = a[on] - np.searchsorted(C, k)
        if len(np.unique(at)) < 10:  # roads that merely meet or cross
            continue
        rim = deep[on].mean() > .5; push = np.zeros(len(c["xz"])); np.maximum.at(push, at, over[on])
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(c["xz"], axis=0).T))]
        push = gaussian_filter1d(maximum_filter1d(push, 9), 3)
        for i, node in zip(c["at"], c["nodes"]):
            if uses[node] > 1 and not rim:  # junctions stay where they are
                push *= np.clip(np.abs(s - s[i]) / 20, 0, 1)
        t = np.gradient(c["xz"], axis=0); t /= np.hypot(*t.T)[:, None]
        by = np.c_[-t[:, 1], t[:, 0]] * (push * np.sign(np.median(side[on])))[:, None]; c["xz"] = c["xz"] + by
        for i, node in zip(c["at"], c["nodes"]):  # above a cut there is no room to keep a junction: the streets that meet there come along
            if rim and uses[node] > 1 and push[i] > .01:
                net["pos"][node] = tuple(c["xz"][i])
                for o in ch:
                    if o is not c and node in o["nodes"]:
                        k_ = o["at"][list(o["nodes"]).index(node)]; u = np.r_[0, np.cumsum(np.hypot(*np.diff(o["xz"], axis=0).T))]
                        o["xz"] = o["xz"] + by[i] * np.clip(1 - np.abs(u - u[k_]) / 30, 0, 1)[:, None]
        for i, node in zip(c["at"], c["nodes"]):
            if uses[node] == 1:
                net["pos"][node] = tuple(c["xz"][i])
        moved.append((net["ways"][c["owner"][c["seg"][at[0]]][0]]["road"]["name"], round(float(push.max()), 1)))
    print("ramps moved sideways, m:", moved)


if __name__ == "__main__":
    data, out = sys.argv[1:3]
    net = pickle.load(open(Path(out) / "network.pkl", "rb"))
    xz = np.vstack([c["xz"] for c in net["chains"]])
    lo, hi = xz.min(0) - 600, xz.max(0) + 600
    import heights  # pickle must name the module, not __main__
    terrain = heights.Terrain(data, (*lo, *hi))
    dig(net)
    info = solve(net, terrain)
    check(net, info)
    clear_ramps(net)
    net["terrain"] = terrain
    pickle.dump(net, open(Path(out) / "heights.pkl", "wb"))
