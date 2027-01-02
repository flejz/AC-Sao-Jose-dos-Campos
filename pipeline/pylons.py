"""High-voltage lines: lattice towers and their cables, at the places OpenStreetMap gives. They stand over Avenida Florestan Fernandes and the Dutra in every photo."""
import numpy as np
import shapely

import buildings

REACH = 500  # metres beyond the map that a line still goes on


def bar(B, a, b, w, far):
    """Flat steel from a to b, w wide, seen from every side: two strips that cross."""
    a, b = np.atleast_2d(a), np.atleast_2d(b); t = b - a; t /= np.linalg.norm(t, axis=1)[:, None]; up = np.where(np.abs(t[:, 1:2]) > .9, [[1.0, 0, 0]], [[0, 1.0, 0]]); s = np.cross(t, up); s /= np.linalg.norm(s, axis=1)[:, None]; u = np.cross(s, t); z = np.zeros((len(a), 2))
    for h, n in ((s, u), (u, s)):
        h = h * w / 2
        for g in (1, -1): B.add(("metal", "VIS", 1, far), a - h * g, b - h * g, b + h * g, a + h * g, [z, z + [1, 0], z + 1, z + [0, 1]], n * g)


def tower(B, at, y, d, H, arm, sides):
    """One lattice tower, H metres tall. d: the way the line runs. Returns where its cables hang, top one last."""
    r = np.array([-d[1], d[0]]); base, neck, waist = H * .11, H * .035, .62; corner = ((1, 1), (1, -1), (-1, -1), (-1, 1))
    half = lambda h: np.interp(h / H, [0, waist, .97, 1], [base, neck, neck, .1]); P = lambda s, e, h: np.array([at[0] + d[0] * s + r[0] * e, y + h, at[1] + d[1] * s + r[1] * e]); A, E = [], []; a, e = [], []
    for s, t in corner: A += [P(s * half(0), t * half(0), -.5), P(s * neck, t * neck, H * waist), P(s * neck, t * neck, H * .97)]; E += [P(s * neck, t * neck, H * waist), P(s * neck, t * neck, H * .97), P(0, 0, H)]
    bar(B, np.array(A), np.array(E), .2, 1500)
    h = [0.0]
    while h[-1] < H * .95: h.append(min(h[-1] + max(1.9 * half(h[-1]), 1.6), H * .97))  # panels as tall as the tower is wide there
    for lo, hi in zip(h, h[1:]):
        w, v = half(lo), half(hi)
        for (s, t), (s2, t2) in zip(corner, corner[1:] + corner[:1]): a += [P(s * w, t * w, lo), P(s2 * w, t2 * w, lo), P(s * v, t * v, hi)]; e += [P(s2 * v, t2 * v, hi), P(s * v, t * v, hi), P(s2 * v, t2 * v, hi)]
    hang = []
    for k, f in enumerate((.66, .79, .92)):
        for g in (1, -1) if sides == 2 else ((1, -1, 1)[k],):
            tip = P(0, g * arm * (1.15 if k == 1 else 1), H * f)
            for s in (1, -1): a += [P(s * neck, g * neck, H * f), P(s * neck, g * neck, H * f + 1.6)]; e += [tip, tip]
            hang.append(tip - [0, 1.3, 0]); a.append(tip); e.append(hang[-1])
    bar(B, np.array(a), np.array(e), .1, 1000); return hang + [P(0, 0, H)]


def build(D, G, road, box, m):
    """Every line of the area. D: map objects as (number, kind, tags, points)."""
    B = buildings.Batch(m); x0, z0, x1, z1 = box; up, n, moved, spans, stuck = {}, 0, 0, 0, []; real = {tuple(np.round(p[0])) for _, k, t, p in D if k == "node" and t.get("power") == "tower"}
    for i, k, t, p in D:
        if k != "way" or t.get("power") != "line": continue
        p = np.asarray(p, float); big = int((t.get("voltage") or "0").split(";")[0]) > 150000; sides = 2 if t.get("cables") == "6" else 1; last = None
        for j, q in enumerate(p):
            inside = x0 - REACH < q[0] < x1 + REACH and z0 - REACH < q[1] < z1 + REACH; on = x0 < q[0] < x1 and z0 < q[1] < z1
            if not inside: last = None; continue
            key = tuple(np.round(q)); d = p[min(j + 1, len(p) - 1)] - p[max(j - 1, 0)]; d /= np.hypot(*d)
            if key not in up:
                y = float(G(q[:1], q[1:])[0]); H, arm = (40.0, 5.2) if big else (29.0, 3.3)
                if key in real or 0 < j < len(p) - 1:
                    b = H * .11; legs = lambda q: [q + d * s * b + np.array([-d[1], d[0]]) * e * b for s in (1, -1) for e in (1, -1)]; clear = lambda q: not road.intersects(shapely.MultiPoint(legs(q)).convex_hull.buffer(.6))
                    if on and not clear(q):  # the map is some metres off: step aside to the nearest place beside the road
                        near = next((w for r in np.arange(1, 14) for a in np.arange(0, 2 * np.pi, .26) if clear(w := q + r * np.array([np.cos(a), np.sin(a)]))), None); moved += 1
                        if near is None: stuck.append(tuple(q.round()))
                        else: q = near; y = float(G(q[:1], q[1:])[0])
                    up[key] = tower(B, q, y, d, H, arm, sides); n += 1
                    if on:
                        for v in legs(q): buildings.from_box(B, v, d, .3, .3, y - 1, y + .35, 300, "slab", "1WALL")
                else: r = np.array([-d[1], d[0]]); up[key] = [np.array([*(q + r * e), 0])[[0, 2, 1]] + [0, y + 11, 0] for e in ((3, -3, 1.5, -1.5, .5, -.5) if sides == 2 else (3, 0, -3))] + [np.array([q[0], y + 13, q[1]])]  # the frame of a substation
            if last is not None:
                a, c = np.array(up[last]), np.array(up[key]); k_ = min(len(a), len(c)); r = np.array([-d[1], 0, d[0]]); o = lambda v: np.r_[np.array(sorted(range(len(v) - 1), key=lambda w: (v[w] @ r - v[-1] @ r > 0, v[w][1])))[:k_ - 1], len(v) - 1].astype(int)
                a, c = a[o(a)], c[o(c)]; L = float(np.linalg.norm(c[-1] - a[-1])); f = np.linspace(0, 1, 13)[:, None]; spans += 1
                for s, e in zip(a, c): w = s + (e - s) * f - np.array([0, L * .11, 0]) * f * (1 - f); bar(B, w[:-1], w[1:], .07, 800)
            last = key
    B.flush(); print(f"power line towers: {n}, spans: {spans}, moved off a road: {moved}, still on one: {stuck}"); return n
