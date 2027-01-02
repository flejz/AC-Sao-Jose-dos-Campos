"""Buildings: measured heights, storeys, roofs, shop fronts, and the names of real places on their walls."""
import json, re
from collections import Counter

import mapbox_earcut
import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely import Polygon

import fronts as fronts_
import network
from facades import BAY, SHOPS, STOREY, TOWERS, WALL_ROWS, WALL_U

# height read by satellite -> real height, from 3,490 buildings whose number of floors is mapped (3 m a floor)
SEEN, TRUE = (0, 5, 7, 9, 14, 22.5, 52.5, 67, 79.5, 91.5, 100), (2.8, 3.2, 3.8, 6.8, 11.5, 18.8, 33.8, 45.8, 54.8, 72.8, 82)
SHOP_H, SHOP_W = 3.6, 6.0
LOOKS = []  # surveyed buildings: positions, facts and storeys; filled before buildings() where there is a survey
SURVEYED_SIGNS = []  # filled by buildings(), lettered with the other real places

# colours of well-known chains and kinds of place: background, lettering
BRANDS = [("drogasil", (200, 30, 40), (255, 255, 255)), ("raia", (0, 120, 110), (255, 255, 255)), ("farma ?conde", (0, 84, 166), (255, 255, 255)), ("drogaria|farm[aá]cia", (240, 240, 240), (200, 30, 40)), ("ita[uú]", (240, 120, 20), (20, 40, 120)), ("bradesco", (204, 20, 50), (255, 255, 255)), ("santander", (236, 0, 0), (255, 255, 255)),
          ("caixa", (0, 92, 169), (255, 255, 255)), ("banco do brasil", (250, 220, 40), (30, 60, 140)), ("mc ?donald", (200, 20, 20), (255, 200, 30)), ("burger king", (240, 230, 210), (210, 40, 30)), ("subway", (0, 130, 70), (255, 210, 40)), ("carrefour", (240, 240, 240), (0, 80, 160)), ("extra", (230, 30, 40), (255, 255, 255)), ("p[aã]o de a[cç][uú]car", (0, 110, 70), (255, 255, 255)),
          ("shibata", (240, 240, 240), (210, 30, 30)), ("spani|semar|villarr?eal|nagumo|barbosa", (190, 26, 34), (255, 255, 255)), ("atacad", (240, 120, 30), (255, 255, 255)), ("leroy", (110, 180, 60), (255, 255, 255)), ("yp[eêé]", (30, 110, 190), (255, 255, 255)), ("havan", (20, 60, 140), (255, 255, 255)), ("casas bahia", (20, 50, 140), (255, 255, 255)), ("magazine|magalu", (0, 120, 230), (255, 255, 255)),
          ("petrobr[aá]s|^br\\b", (0, 130, 60), (255, 220, 40)), ("shell", (250, 206, 30), (210, 30, 30)), ("ipiranga", (250, 210, 0), (0, 70, 150))]
KINDS = {"school": ((40, 90, 160), (255, 255, 255)), "kindergarten": ((40, 90, 160), (255, 255, 255)), "college": ((30, 60, 110), (255, 255, 255)), "university": ((30, 60, 110), (255, 255, 255)), "hospital": ((240, 240, 240), (190, 30, 40)), "clinic": ((240, 240, 240), (20, 110, 130)), "place_of_worship": ((236, 232, 222), (70, 60, 50)), "bank": ((40, 60, 110), (255, 255, 255)),
         "bakery": ((150, 80, 36), (255, 240, 200)), "supermarket": ((190, 30, 34), (255, 255, 255)), "restaurant": ((110, 34, 28), (250, 232, 200)), "fast_food": ((220, 60, 30), (255, 230, 60)), "hotel": ((40, 44, 60), (236, 220, 180)), "car": ((236, 236, 236), (30, 40, 60)), "car_repair": ((30, 70, 140), (255, 230, 60))}


def colours(name, tags):
    for pattern, back, ink in BRANDS:
        if re.search(pattern, name.lower()):
            return back, ink
    for k in ("shop", "amenity", "tourism"):
        if tags.get(k) in KINDS:
            return KINDS[tags[k]]
    return [((36, 62, 92), (255, 255, 255)), ((150, 36, 40), (255, 255, 255)), ((238, 236, 230), (40, 40, 44)), ((34, 96, 72), (255, 255, 255)), ((44, 42, 46), (240, 220, 170))][sum(map(ord, name)) % 5]


def height(number, tags, area, seen, dsm, rng):
    """Mapped height, then mapped floors, then the measured height, then a guess."""
    try:
        return float(str(tags.get("height", "")).replace("m", "")), "height tag"
    except ValueError:
        pass
    try:
        return float(tags["building:levels"]) * STOREY + .8, "floors tag"
    except (KeyError, ValueError):
        pass
    if str(number) in seen:
        return float(np.interp(seen[str(number)], SEEN, TRUE)), "measured"
    return (rng.uniform(5.5, 8.5) if area > 400 else rng.uniform(3.2, 6.6)), "guessed"


class Batch:
    """Collects quads per material and hands them to the model in one go; far faster than one call per building."""

    def __init__(self, m):
        self.m, self.q = m, {}

    def add(self, key, a, b, c, d, uv, n):
        self.q.setdefault(key, []).append((a, b, c, d, *uv, n))

    def flush(self):
        for key, parts in self.q.items():
            a, b, c, d, u0, u1, u2, u3, n = (np.vstack([p[k] for p in parts]) for k in range(9))
            self.m.quads(key, a, b, c, d, [u0, u1, u2, u3], n)


def at(q, y):
    return np.c_[q[:, 0], np.broadcast_to(y, len(q)), q[:, 1]]


def wall(B, key, A, C, y0, y1, u0, u1, v0, v1, n):
    """Upright quads from A to C; v0 is the bottom of the texture part and v1 its top."""
    f = lambda u, v: np.c_[np.broadcast_to(u, len(A)), np.broadcast_to(v, len(A))]
    B.add(key, at(A, y0), at(C, y0), at(C, y1), at(A, y1), [f(u0, v0), f(u1, v0), f(u1, v1), f(u0, v1)], n)


def cap(m, key, ring, y, scale=4.0):
    tri = mapbox_earcut.triangulate_float64(ring, np.array([len(ring)], "u4")).reshape(-1, 3)
    m.add(key, at(ring, y), np.tile([0, 1.0, 0], (len(ring), 1)), ring / scale, tri)


def turned(t):
    """Twice the area of flat triangles, positive when they run counter-clockwise."""
    a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


def hip_roof(m, P, y, pitch=.42, over=.5, far=1500, key="clay"):
    """Hip roof with eaves over a plan of any shape: outlines moved inwards step by step, each higher than the one before. Returns the height of its top, or None when the plan is too wide or broken."""
    P = P.simplify(.25); E = shapely.geometry.polygon.orient(P.buffer(over, join_style="mitre"), 1)
    if E.geom_type != "Polygon" or E.interiors or not E.is_valid: return None
    r = shapely.length(shapely.maximum_inscribed_circle(E))
    if not 1.5 < r < 15: return None
    rings = [(d, E.buffer(-d, join_style="mitre") if d else E) for d in r * np.array([0, .3, .5, .65, .8, .93])]; V, N, T = [], [], []
    for (d0, a), (d1, b) in zip(rings, rings[1:] + [(rings[-1][0], shapely.Polygon())]):
        t = shapely.get_coordinates(shapely.constrained_delaunay_triangles(a.difference(b))).reshape(-1, 4, 2)[:, :3]
        if not len(t): continue
        c = turned(t); t = t[np.abs(c) > 1e-5]; c = c[np.abs(c) > 1e-5]; t[c > 0] = t[c > 0][:, ::-1]; q = t.reshape(-1, 2)
        h = np.where(shapely.distance(shapely.points(q), a.boundary) < 1e-4, d0, d1) if d1 > d0 else np.full(len(q), d0); V.append(np.c_[q[:, 0], y - .12 + h * pitch, q[:, 1]])
    V = np.vstack(V); t = V.reshape(-1, 3, 3); n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); n /= np.linalg.norm(n, axis=1)[:, None]; g = n[:, [0, 2]]; w = np.hypot(*g.T); g = np.where(w[:, None] > 1e-3, g / np.maximum(w, 1e-3)[:, None], (1.0, 0)); g = np.repeat(g, 3, 0); q = V[:, [0, 2]]
    m.add((key, "VIS", 1, far), V, np.repeat(n, 3, 0), np.c_[q[:, 0] * g[:, 1] - q[:, 1] * g[:, 0], (q * g).sum(1) * np.hypot(1, pitch)] / 4, np.arange(len(V)).reshape(-1, 3))
    u = shapely.get_coordinates(shapely.constrained_delaunay_triangles(E.difference(P))).reshape(-1, 4, 2)[:, :3]; c = turned(u); u[c < 0] = u[c < 0][:, ::-1]; u = u.reshape(-1, 2); m.add(("slab", "VIS", 1, 150), at(u, y - .13), np.tile([0, -1.0, 0], (len(u), 1)), u / 4, np.arange(len(u)).reshape(-1, 3))
    return y - .12 + r * .93 * pitch


def tiled_roof(B, P, y, rng, far, gable=None):
    """Hip or gable roof with eaves over a house that is close to a rectangle. gable: texture and the spot on it for the triangles under a gable roof. Returns False when the plan does not suit one."""
    R = P.minimum_rotated_rectangle
    if R.geom_type != "Polygon" or P.area / max(R.area, 1) < .8: return P.area < 900 and hip_roof(B.m, P, y, rng.uniform(.38, .48), far=far) is not None
    c = shapely.get_coordinates(R.exterior)[:4]
    if np.hypot(*(c[1] - c[0])) < np.hypot(*(c[2] - c[1])): c = np.roll(c, -1, 0)
    L, W = np.hypot(*(c[1] - c[0])), np.hypot(*(c[2] - c[1]))
    if W > 16 or W < 3: return W > 3 and P.area < 900 and hip_roof(B.m, P, y, rng.uniform(.34, .42), far=far) is not None
    d, r, mid = (c[1] - c[0]) / L, (c[2] - c[1]) / W, c.mean(0); e = .5; a, b = L / 2 + e, W / 2 + e; rise = b * rng.uniform(.38, .5); hip = rng.random() < .6 or P.area < .94 * R.area; k = a - b if hip and a > b else a if not hip else 0
    p = lambda i, j: (mid + d * i + r * j)[None]
    top = y + rise; key = ("clay", "VIS", 1, far); s = np.hypot(b, rise)
    for sg in (1, -1):
        n = np.r_[r * sg * rise, 0] ; n = np.array([[n[0], b, n[1]]]) / s; o = lambda u, v: np.array([[u / 4, v / 4]])
        B.add(key, at(p(-a, b * sg), y - .12), at(p(a, b * sg), y - .12), at(p(k, 0), top), at(p(-k, 0), top), [o(-a, s), o(a, s), o(k, 0), o(-k, 0)], n)
        if hip:
            n = np.array([[d[0] * sg * rise, b, d[1] * sg * rise]]) / s; q = p(k * sg, 0)
            B.add(key, at(p(a * sg, -b), y - .12), at(p(a * sg, b), y - .12), at(q, top), at(q, top), [o(-b, s), o(b, s), o(0, 0), o(0, 0)], n)
        else:
            q = p((a - e) * sg, 0); n = np.array([[d[0] * sg, 0, d[1] * sg]]); w = lambda u, v: np.array([[u / WALL_U + .3, (WALL_ROWS - 12 + .9 - v) / WALL_ROWS]])
            name, spot = gable or ("walls", w(0, 0)); i, j, h = p((a - e) * sg, -b + e), p((a - e) * sg, b - e), y + e / b * rise - .03  # the roof already stands this high where it passes over the wall
            B.add((name, "VIS", 1, far), at(i, y - .02), at(j, y - .02), at(j, h), at(i, h), [spot] * 4, n); B.add((name, "VIS", 1, far), at(i, h), at(j, h), at(q, top - .03), at(q, top - .03), [spot] * 4, n)
        soffit = np.array([[0, -1.0, 0]]); B.add(("slab", "VIS", 1, 150), at(p(-a, b * sg), y - .13), at(p(a, b * sg), y - .13), at(p(a, (b - e) * sg), y - .13), at(p(-a, (b - e) * sg), y - .13), [o(0, 0), o(1, 0), o(1, 1), o(0, 1)], soffit)
    return True


def trimmed(number, tags, q, road, stats):
    P = Polygon(q); drawn = str(number) in fronts_.shopfront.survey()
    if not P.is_valid or P.area < (15 if drawn else 30):
        return None
    room = 0.0 if drawn else 2.0  # metres of footway kept clear; walls drawn from photos keep their length
    if shapely.dwithin(road, P, room) if room else road.intersects(P):
        b = P.bounds; P = P.difference(shapely.clip_by_rect(road, b[0] - 5, b[1] - 5, b[2] + 5, b[3] + 5).buffer(room or .5)); stats["set back from a road"] += 1
        P = max(shapely.get_parts(P), key=lambda q: q.area, default=None)
        if P is None or P.area < (15 if drawn else 25) or P.geom_type != "Polygon":
            return None
    return shapely.geometry.polygon.orient(P.simplify(.15), 1)


def real(els, road, traced, drawn):
    """Without outlines a computer traced from satellite pictures that are no house: small ones on the pavement are trees and vans, somewhat larger ones in front of a wall drawn from photos are parked cars or awnings."""
    P = [Polygon(q) if e in traced and str(e) not in drawn else None for e, _, q in els]; i = np.array([n for n, p in enumerate(P) if p is not None and p.is_valid and p.area < 110], int)
    if not len(i): return els
    Q = np.array([P[n] for n in i]); shapely.prepare(road); edge = shapely.distance(Q, road); wall = np.array([Polygon(q).buffer(0) for e, _, q in els if str(e) in drawn and e not in traced] or [Polygon()]); tree = shapely.STRtree(wall); deep = shapely.distance(wall, road); hides = np.zeros(len(i), bool)
    a, b = tree.query(Q, predicate="dwithin", distance=14); hides[a[deep[b] > edge[a] + 2]] = True; out = set(i[(edge < 3) & ((shapely.area(Q) < 50) | hides)]); print(f"left out {len(out)} traced outlines on the pavement")
    return [e for n, e in enumerate(els) if n not in out]


def buildings(els, G, road, main_pts, avenue, data, dsm, special, lots, m):
    """avenue: points along streets with shops. special: footprint ids modelled by hand; they are only reported as occupied ground."""
    seen = json.loads((data / "building_heights.json").read_text()) if (data / "building_heights.json").exists() else {}
    reach, busy = cKDTree(main_pts), cKDTree(avenue); shapely.prepare(road); fronts_.shopfront.ROAD[0] = road
    parked = shapely.STRtree(lots)
    stats, feet, info, B = Counter(), [], [], Batch(m)
    for number, t, q in sorted(els, key=lambda e: (*np.floor(e[2].mean(0) / 1000), *np.floor(e[2].mean(0) / 500))):  # neighbours share a texture sheet
        fronts_._block[0] = fronts_.shopfront._block[0] = tuple(np.floor(q.mean(0) / 500))  # as large as one piece of the model
        if t.get("tower:type") == "monument":  # legs of the Arco, see arch()
            continue
        P = trimmed(number, t, q, road, stats)
        if P is None: continue
        rng = np.random.default_rng(number % 2 ** 32); c = q.mean(0); h, how = height(number, t, P.area, seen, dsm, rng); stats[how] += 1
        ring = shapely.get_coordinates(P.exterior); gy = G(ring[:, 0], ring[:, 1]); y0 = G(*shapely.get_coordinates(shapely.segmentize(P.exterior, 3)).T).min() - 6; base = max(gy[np.argmin(reach.query(ring)[0])], gy.max() - .6 * h)  # ground floor level with the street, not with the top of the slope
        feet.append(P); kind = t.get("building", "yes"); near = reach.query(c)[0] < 130; pre, hide = "1WALL" if near else "VIS", 1500 if h > 15 else 800
        A, C = ring[:-1], ring[1:]; d = C - A; L = np.hypot(*d.T); ok = L > .05; A, C, d, L = A[ok], C[ok], d[ok], L[ok]; n = np.c_[d[:, 1], np.zeros(len(d)), -d[:, 0]] / L[:, None]
        info.append([P, base, h, number, number in special])  # last: open to the street, no wall in front
        if number in special: continue
        shade = kind == "yes" and not t.get("name") and P.area < 1200 and len(parked.query(P.centroid, predicate="within")) > 0  # sun roofs over the bays of a car park
        if shade or kind == "roof" or t.get("amenity") == "fuel":
            canopy(B, m, P, A, C, L, n, base, t, 2.7 if shade else 5.0); continue
        far = 1500 if h > 15 else 800
        if not t.get("facade") and LOOKS and P.area < 3000 and near and kind not in ("church", "chapel", "school", "hospital", "train_station", "industrial") and reach.query(c)[0] < 60:  # not in any photo: dressed like a surveyed neighbour, without a sign
            d2 = np.hypot(*(LOOKS[0] - c).T); lv = max(1, int(round((h - .7) / 3))); alike = np.flatnonzero((np.abs(LOOKS[2] - lv) <= max(1, lv * .35)) & (d2 < 2500)); alike = alike[np.argsort(d2[alike])][:14]
            if len(alike): u = LOOKS[1][alike[int(rng.integers(len(alike)))]]; shops = busy.query(ring)[0].min() < 12 and not kind in ("house", "apartments", "residential"); t = {**t, **{k_: v for k_, v in u.items() if k_ in ("facade", "building:colour", "facade:trim", "shop:front")}, "building:levels": str(lv)}; t["building:colour"] = fronts_.quiet(t.get("building:colour", "#cecac0")); t["shop:front"] = t.get("shop:front", "shutter") if shops else "none"
        if t.get("facade") or str(number) in fronts_.shopfront.survey():
            t = {"facade": "windows" if fronts_.shopfront.survey().get(str(number), {}).get("top", 0) > 12 else "blank", **t}; toward = (reach.query((A + C) / 2 + n[:, [0, 2]] * 6)[0] < 10) & (L > 1.5); tall, sign = fronts_.front(B, m, t, P, A, C, d / L[:, None], L, n, base, y0, toward, rng, far, pre, hide, (wall, cap, at, ring_wall, from_box, SHOPS, SHOP_H, tiled_roof), number); info[-1][2] = tall; info[-1][4] = str(number) in fronts_.shopfront.survey() or bool(t.get("sign")) or t.get("shop:front", "shutter") != "none"  # homes get a wall with a gate along the footway, see street.fences
            if sign: SURVEYED_SIGNS.append(sign)
            continue
        homes = kind in ("house", "detached", "residential", "apartments", "terrace", "semidetached_house")
        toward = busy.query((A + C) / 2 + n[:, [0, 2]] * 6)[0] < 11; shop = toward & (L > 4) & (not homes) & (h < 60)
        if kind in ("retail", "commercial", "supermarket"): shop |= (busy.query((A + C) / 2 + n[:, [0, 2]] * 10)[0] < 45) & (L > 5)
        info[-1][4] = bool(shop.any())
        floors = max(1, int(round(h / STOREY)))
        if h > 13:
            style = 7 if kind in ("office", "commercial") or (P.area > 1500 and rng.random() < .5) else int(rng.integers(0, 7)); y1, y = base + floors * STOREY, y0
            k = np.maximum(1, np.round(L / BAY)).astype(int); i = np.repeat(np.arange(len(L)), k); j = np.concatenate([np.arange(v) for v in k]); f0, f1 = (j / k[i])[:, None], ((j + 1) / k[i])[:, None]
            a, b = A[i] + d[i] * f0, A[i] + d[i] * f1; column = style * 2 + ((j + (k[i] // 2) % 2) % 2 if style < 7 else j % 2); u = column / (TOWERS * 2)
            low = SHOP_H if shop.any() else 0; storeys = (y1 - base - low) / STOREY / 4; e = .5 / 4096
            wall(B, ("towers", pre, 1, hide), a, b, base + low, y1, u + e, u + 1 / (TOWERS * 2) - e, storeys, 0, n[i])
            wall(B, ("slab", pre, 1, hide), A, C, y0, base + .02, 0, L / 4, 1, .8, n)
            if low: fronts(B, pre, hide, A, C, d, L, n, base, shop | (L > 4), rng, toward)
            ring_wall(B, A, C, n, L, y1, 1.1, far); cap(m, ("slab", "VIS", 1, far), ring[:-1], y1 + .02)
            R = P.representative_point(); w = min(4.5, np.sqrt(P.area) * .22); from_box(B, np.array([R.x, R.y]), d[np.argmax(L)] / L.max(), w * 1.3, w, y1, y1 + rng.uniform(3.5, 6.5), far)  # lift room and water tank
        elif P.area > 900 and not homes and kind not in ("school", "hospital", "university", "hotel"):
            u = np.r_[0, np.cumsum(L)[:-1]] / 12; y1 = base + max(h, 5.5)
            low = 1.0; wall(B, ("shed", pre, 1, hide), A, C, base + low, y1, u, u + L / 12, 1, 0, n); wall(B, ("slab", pre, 1, hide), A, C, y0, base + low, u, u + L / 12, .2, 0, n)
            if shop.any(): fronts(B, pre, hide, A + n[:, [0, 2]] * .06, C + n[:, [0, 2]] * .06, d, L, n, base, shop, rng, toward)
            ring_wall(B, A, C, n, L, y1, .7, far); cap(m, ("shed", "VIS", 1, far), ring[:-1], y1 + .02, 12)
        else:
            row = int(rng.integers(10, WALL_ROWS)) if shop.any() or P.area > 400 else int(rng.integers(0, 10)); u = rng.random() + np.r_[0, np.cumsum(L)[:-1]] / WALL_U; y = base; e = 1 / (WALL_ROWS * 256)
            wall(B, ("slab", pre, 1, hide), A, C, y0, base + .02, 0, L / 4, 1, .8, n)
            for f in range(floors):
                if f == 0 and shop.any():
                    fronts(B, pre, hide, A, C, d, L, n, base, shop, rng, toward); s = ~shop; top = base + SHOP_H
                    if s.any(): wall(B, ("walls", pre, 1, hide), A[s], C[s], y, top, u[s], (u + L / WALL_U)[s], (row + 1) / WALL_ROWS - e, row / WALL_ROWS + e, n[s])
                    y = top; continue
                wall(B, ("walls", pre, 1, hide), A, C, y, y + STOREY, u, u + L / WALL_U, (row + 1) / WALL_ROWS - e, row / WALL_ROWS + e, n); y += STOREY; u = u + .37
            if shop.any() or not tiled_roof(B, P, y, rng, far):
                ring_wall(B, A, C, n, L, y, .6, far); cap(m, ("clay" if rng.random() < .3 and not shop.any() else "slab", "VIS", 1, far), ring[:-1], y + .02)
    B.flush(); print(f"buildings: {len(feet)}; heights from {dict(stats)}")
    return feet, info


def ring_wall(B, A, C, n, L, y, h, far):
    """Parapet, seen from both sides."""
    for s in (1, -1): wall(B, ("slab", "VIS", 1, min(far, 700)), *((A, C) if s > 0 else (C, A)), y, y + h, 0, L / 4, .2, 0, n * s)


def from_box(B, mid, d, a, b, y0, y1, far, key="slab", pre="VIS"):
    r = np.array([-d[1], d[0]]); q = np.array([mid - d * a - r * b, mid + d * a - r * b, mid + d * a + r * b, mid - d * a + r * b]); C = np.roll(q, -1, 0); e = C - q; L = np.hypot(*e.T); n = np.c_[e[:, 1], np.zeros(4), -e[:, 0]] / L[:, None]
    wall(B, (key, pre, 1, far), q, C, y0, y1, 0, L / 4, (y1 - y0) / 4, 0, n); o = np.zeros((1, 2)); B.add((key, "VIS", 1, far), *(at(q[i:i + 1], y1) for i in range(4)), [o, o + [1, 0], o + 1, o + [0, 1]], np.array([[0, 1.0, 0]]))


def fronts(B, pre, hide, A, C, d, L, n, base, which, rng, busy):
    """Shop fronts, 6 m each, along the chosen sides. Lettered ones only where the side is on a street with shops."""
    w = np.flatnonzero(which); k = np.maximum(1, np.round(L[w] / SHOP_W)).astype(int); i = np.repeat(w, k); j = np.concatenate([np.arange(v) for v in k]); K = np.repeat(k, k)
    cell = np.where(busy[i] & (rng.random(len(i)) < .55), rng.integers(0, 24, len(i)), rng.integers(24, 30, len(i))); e = 1.5 / 4096
    u, v = cell % SHOPS[0] / SHOPS[0], cell // SHOPS[0] / SHOPS[1]
    wall(B, ("shops", pre, 1, hide), A[i] + d[i] * (j / K)[:, None], A[i] + d[i] * ((j + 1) / K)[:, None], base, base + SHOP_H, u + 1 / SHOPS[0] - e, u + e, v + 1 / SHOPS[1] - e, v + e, n[i])


def canopy(B, m, P, A, C, L, n, base, t, high):
    """Open roof on columns: petrol stations and covered yards."""
    y = base + high; key = ("paint", "VIS", 1, 700); wall(B, key, A, C, y, y + high * .18, 0, 1, 1, 0, n); ring = shapely.get_coordinates(P.exterior)[:-1]; cap(m, ("slab", "VIS", 1, 700), ring, y + high * .18)
    tri = mapbox_earcut.triangulate_float64(ring, np.array([len(ring)], "u4")).reshape(-1, 3); m.add(("slab", "VIS", 1, 300), at(ring, y), np.tile([0, -1.0, 0], (len(ring), 1)), ring / 4, tri)
    inner = P.buffer(-1.6)
    if inner.is_empty: return
    inner = max(shapely.get_parts(inner), key=lambda p: p.area); q = shapely.get_coordinates(inner.minimum_rotated_rectangle.exterior)[:4] if inner.area > 4 else np.array([[inner.centroid.x, inner.centroid.y]])
    if len(q) == 4:
        q = np.array([a + (b - a) * f for a, b in zip(q, np.roll(q, -1, 0)) for f in (0, .5)]) if P.area > 250 else q
    for c in q:
        if P.contains(shapely.Point(c)): from_box(B, c, np.array([1.0, 0]), .18, .18, base - .5, y, 500, "paint")
    if t.get("amenity") == "fuel" or t.get("fuel"):
        c = np.array([P.centroid.x, P.centroid.y]); d = (C - A)[np.argmax(L)] / L.max()
        for f in (-4, 4): from_box(B, c + d * f, d, .5, .3, base - .3, base + 1.9, 300, "metal")


def named_places(data, info, main_pts, box, special):
    """Real places from OpenStreetMap matched to the wall that faces the closest street: (text, colours, middle of the wall, direction, normal, sill height, width)."""
    E = json.loads((data / "osm_places.json").read_text(encoding="utf8"))["elements"]; pts = [(e.get("center") or e) for e in E]; x, z = network.project([p["lon"] for p in pts], [p["lat"] for p in pts]); P = np.c_[x, z]
    reach = cKDTree(main_pts); tree = shapely.STRtree([i[0] for i in info]); known = fronts_.survey.facts("buildings"); done = {n for n, i in enumerate(info) if known.get(str(i[3]), {}).get("facade") or str(i[3]) in fronts_.shopfront.survey()}; used, out = set(), list(SURVEYED_SIGNS)  # those have their sign from the photo
    for e, p in zip(E, P):
        t = e["tags"]
        if not (box[0] < p[0] < box[2] and box[1] < p[1] < box[3]) or t.get("leisure") == "park" or t.get("historic") == "aircraft" or t.get("tourism") in ("artwork", "information", "attraction") or t.get("man_made") or t.get("amenity") in ("parking", "bus_station", "toilets", "bench", "atm", "fountain", "taxi"): continue
        k = tree.query_nearest(shapely.Point(p), max_distance=28, return_distance=False)
        if not len(k) or info[k[0]][3] in special: continue
        F, base, h, number, _ = info[k[0]]; r = shapely.get_coordinates(F.exterior); a, b = r[:-1], r[1:]; L = np.hypot(*(b - a).T); mid = (a + b) / 2; n = np.c_[(b - a)[:, 1], -(b - a)[:, 0]] / np.maximum(L, 1e-6)[:, None]
        if k[0] in done: continue
        s = reach.query(mid + n * 5)[0] + np.where(L < 3.5, 60, 0) + .4 * np.hypot(*(mid - p).T); order = [i for i in np.argsort(s) if (k[0], i) not in used and s[i] < 90]
        if not order: continue
        i = order[0]; used.add((k[0], i)); big = t.get("shop") in ("supermarket", "mall", "department_store") or t.get("amenity") in ("hospital", "university", "school") or F.area > 2500; w = min(L[i] * .8, 11 if big else 6.5)
        out.append((t["name"].strip()[:44], *colours(t["name"], t), mid[i], (a - b)[i] / L[i], n[i], base + (max(3.7, min(h - 1.6, 7)) if big else 2.55 if h < 4.5 else 2.75), w, number))
    return out


if __name__ == "__main__":
    class Seen(list):
        def add(self, *a): self.append(a)
    L_ = shapely.Polygon([(0, 0), (20, 0), (20, 8), (9, 8), (9, 22), (0, 22)]); m = Seen(); top = hip_roof(m, L_, 3.0); v, n, _, t = m[0][1:]; t = v[t]; flat = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 1] / 2
    assert (n[:, 1] > 0).all() and (flat > 0).all() and abs(flat.sum() - L_.buffer(.5, join_style="mitre").area) < .01 and v[:, 1].min() > 2.8 and 4.5 < top < 6, (flat.min(), flat.sum(), top)
    steep = n[:, 1] < .999; assert np.allclose(n[steep][:, 1], 1 / np.hypot(1, .42), atol=.01) and np.abs(flat[~steep[::3]]).sum() < .12 * flat.sum(), (np.unique(n[:, 1].round(2)), flat[~steep[::3]].sum()); assert hip_roof(Seen(), shapely.box(0, 0, 60, 60), 0) is None; print("ok")
