"""Turn OSM ways into smooth chains: the one road model that mesh, markings, heights and traffic all share.

A chain is a run of ways that a driver would call one road. It holds dense points (STEP metres apart) and, for each
OSM node on it, the index of its dense point. Coordinates are metres: x east, z south (the game's axes).

Usage: python pipeline/network.py D:/ac-sjc/data D:/ac-sjc/build/slice slice
"""
import re, json, math, pickle, sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from pyproj import Transformer
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree

import survey

LAT0, LON0 = -23.20, -45.875
STEP = 3.0
_TM = Transformer.from_crs("EPSG:4326", f"+proj=tmerc +lat_0={LAT0} +lon_0={LON0} +k=1 +ellps=GRS80 +units=m", always_xy=True)

# south, west, north, east
REGIONS = {"slice": (-23.1960, -45.8930, -23.1690, -45.8310), "routes": (-23.3050, -45.9650, -23.1050, -45.7350),
           "centro": (-23.2128, -45.9105, -23.1700, -45.8720)}  # the centre and the districts around it, in full detail
# areas modelled in full detail from survey/AREA and detail_AREA.json, and where the cars of each stand at the start (x, z)
DETAILED = {"centro": (-1184., -1650.)}
# districts of "routes" where every street is kept whole: the city centre with Vila Adyana and Jardim Esplanada
DISTRICTS = [(-23.2130, -45.9080, -23.1760, -45.8690)]
# districts where all roads with traffic are kept, and other streets only near them: Zona Sul
AVENUES = [(-23.2950, -45.9300, -23.2130, -45.8550)]
# in "routes", roads other than motorways and trunk roads are kept only on these streets, beside a route, in the first area or in a district
ROUTES = re.compile("Zarur|Avenida São João|Geraldo Scavone|Arco da Inovação|João Batista de Souza Soares|Estrada Velha|Sebastião Gualberto|Juscelino Kubitschek|Martins Fontes|Teotônio Vilela|General Motors|Marilise Martins|Edmir Vianna|Mário Covas|Lineu de Moura|Possidônio José|Shishima Hifumi|Everardo Passos|Eduardo Cury|Júlio Prestes|Sete de Setembro|Francisco Vitor|Antônio Galvão Júnior|Tamoios|Dutra|Carvalho Pinto")
ROUTE_REACH = 120.0

RANK = {"motorway": 0, "trunk": 1, "primary": 2, "secondary": 3, "tertiary": 4, "unclassified": 5, "residential": 6, "living_street": 7, "busway": 8}
MAIN = 4  # classes up to this one carry traffic
SIDE_REACH = 90.0  # side streets are kept this far from a main road
# class: lanes per direction when one-way, lane width, right shoulder, left shoulder, default speed limit
DEFAULTS = {"motorway": (2, 3.6, 2.5, 0.8, 110), "trunk": (2, 3.5, 0.6, 0.4, 80), "primary": (2, 3.3, 0.4, 0.3, 60), "secondary": (2, 3.2, 0.4, 0.3, 50),
            "tertiary": (2, 3.3, 1.0, 0.5, 40), "unclassified": (1, 3.0, 1.0, 1.0, 40), "residential": (1, 3.0, 1.2, 1.2, 30), "living_street": (1, 2.8, 0.5, 0.5, 20), "busway": (1, 3.5, 0.3, 0.3, 50)}


def project(lon, lat):
    e, n = _TM.transform(lon, lat)
    return np.asarray(e), -np.asarray(n)


def _int(text, default=None):
    try:
        return int(float(str(text).split(";")[0]))
    except ValueError:
        return default


def road(tags, assumed):
    """Cross-section of a way: lanes each direction, widths and limits. Counts every value OSM does not give."""
    kind = tags["highway"].replace("_link", "")
    link = tags["highway"].endswith("_link")
    n1, width, right, left, limit = DEFAULTS[kind]
    oneway = tags.get("oneway") in ("yes", "1", "true", "-1") or kind == "motorway" and tags.get("oneway") != "no" or tags.get("junction") in ("roundabout", "circular")
    if link:
        n1, limit = 1, min(limit, 60)
    lanes = _int(tags.get("lanes"))
    if lanes is None:
        assumed["lanes"] += 1
        lanes = n1 if oneway else 2
    if oneway:
        fwd, back = max(1, lanes), 0
    else:
        back = _int(tags.get("lanes:backward")) or max(1, lanes // 2)
        fwd = _int(tags.get("lanes:forward")) or max(1, lanes - back)
        if kind != "motorway":
            left = right
    speed = _int(tags.get("maxspeed"))
    if speed is None:
        assumed["maxspeed"] += 1
        speed = limit
    layer = _int(tags.get("layer"), 0)
    bridge, tunnel = tags.get("bridge", "no") != "no", tags.get("tunnel", "no") not in ("no", "building_passage")
    if bridge and layer <= 0:
        layer = 1
    if tunnel and layer >= 0:
        layer = -1
    return {"kind": kind, "link": link, "rank": RANK[kind] + (0.5 if link else 0), "main": RANK[kind] <= MAIN, "name": tags.get("name", ""), "ref": tags.get("ref", ""),
            "oneway": oneway, "fwd": fwd, "back": back, "lane": width if not link else max(width, 3.6), "right": right, "left": left, "limit": speed,
            "layer": layer if bridge or tunnel else 0, "bridge": bridge, "tunnel": tunnel, "roundabout": tags.get("junction") in ("roundabout", "circular"), "surface": tags.get("surface", "asphalt"), "bus": tags.get("bus:paint", "").split()}


def width(r):
    return (r["fwd"] + r["back"]) * r["lane"] + r["right"] + r["left"]


def load(path, region):
    s, w, n, e = REGIONS[region]
    data = json.loads(Path(path).read_text(encoding="utf8"))["elements"]
    ids = [d for d in data if d["type"] == "node"]
    X, Z = project([d["lon"] for d in ids], [d["lat"] for d in ids])
    pos = {d["id"]: (x, z) for d, x, z in zip(ids, X, Z)}
    inside = {d["id"] for d in ids if s <= d["lat"] <= n and w <= d["lon"] <= e}
    tags = {d["id"]: d["tags"] for d in ids if d.get("tags")}
    assumed, ways = Counter(), []; known = survey.facts("streets")
    for d in data:
        if d["type"] == "way": d["tags"] = survey.apply(d["tags"], known.get(str(d["id"])))
        if d["type"] != "way" or d["tags"].get("area") == "yes" or d["tags"].get("access") == "private" or "motorroad:proposed" in d["tags"]:
            continue
        nodes = d["nodes"][::-1] if d["tags"].get("oneway") == "-1" else d["nodes"]
        runs, run = [], []  # the region edge may cut a way into pieces
        for k in nodes:
            if k in inside:
                run.append(k)
            else:
                runs.append(run); run = []
        for r in runs + [run]:
            if len(r) > 1:
                ways.append({"id": d["id"], "nodes": r, "road": None, "tags": d["tags"]})
    for q in ways:
        q["road"] = road(q["tags"], assumed)
        if region in DETAILED and q["road"]["kind"] in ("residential", "unclassified"): q["road"]["main"] = True  # here every street carries traffic
    if region == "routes":
        ways = _corridor(ways, pos)
    near = cKDTree([pos[k] for q in ways if q["road"]["main"] for k in _dense_nodes(q, pos)]) if any(q["road"]["main"] for q in ways) else None
    mains = {k for q in ways if q["road"]["main"] for k in q["nodes"]}
    whole = [_box(a) for a in DISTRICTS] if region != "slice" else []
    keep = []
    for q in ways:
        if q["road"]["main"]:
            keep.append(q); continue
        run = []  # side street: only the parts that reach a main road, cut at SIDE_REACH
        nodes = q["nodes"]
        close = [k in mains or near.query(pos[k])[0] < SIDE_REACH or any(f(pos[k]) for f in whole) for k in nodes]
        for k, c in list(zip(nodes, close)) + [(None, False)]:
            if c:
                run.append(k)
            else:
                if len(run) > 1:
                    keep.append({**q, "nodes": run})
                run = []
    restrictions = []
    for d in data:
        if d["type"] == "relation":
            role = defaultdict(list)
            for m in d["members"]:
                role[m["role"]].append(m["ref"])
            if len(role["from"]) == len(role["to"]) == len(role["via"]) == 1:
                restrictions.append((role["from"][0], role["via"][0], role["to"][0], d["tags"].get("restriction", "")))
    return keep, pos, tags, restrictions, assumed


def _box(area):
    s, w, n, e = area
    (x0, x1), (z1, z0) = project([w, e], [s, n])
    return lambda p: x0 <= p[0] <= x1 and z0 <= p[1] <= z1


def _corridor(ways, pos):
    route = [q["road"]["rank"] < 2 or q["road"]["main"] and bool(ROUTES.search(q["road"]["name"])) for q in ways]
    pts = []
    for q, r in zip(ways, route):
        if r:
            p = np.array([pos[k] for k in q["nodes"]])
            for a, b in zip(p, p[1:]):
                pts.append(np.linspace(a, b, 2 + int(np.hypot(*(b - a)) / 30)))
    tree = cKDTree(np.vstack(pts))
    whole = [_box(a) for a in [REGIONS["slice"], *DISTRICTS, *AVENUES]]
    keep = []
    for q, r in zip(ways, route):
        run = []
        for k in q["nodes"] + [None]:
            if k is not None and (r or tree.query(pos[k])[0] < ROUTE_REACH or any(f(pos[k]) for f in whole)):
                run.append(k)
            else:
                if len(run) > 1:
                    keep.append({**q, "nodes": run})
                run = []
    return keep


def _dense_nodes(q, pos):
    """Node ids are enough for the reach test because OSM nodes on city roads are close; long straights get no extra points."""
    return q["nodes"]


def chains(ways, pos):
    """Join ways end to end where the road plainly continues, then smooth each run. Better roads are placed first and pin the others."""
    ends = defaultdict(list)
    for i, q in enumerate(ways):
        ends[q["nodes"][0]].append((i, 0)); ends[q["nodes"][-1]].append((i, 1))

    def heading(i, end):  # direction leaving the way through this end
        n = ways[i]["nodes"]
        a, b = (n[1], n[0]) if end == 0 else (n[-2], n[-1])
        d = np.subtract(pos[b], pos[a])
        return d / (np.linalg.norm(d) or 1)

    link = {}
    for node, es in ends.items():
        pairs = []
        for a in range(len(es)):
            for b in range(a + 1, len(es)):
                (i, u), (j, v) = es[a], es[b]
                p, q = ways[i]["road"], ways[j]["road"]
                if i == j or p["oneway"] != q["oneway"] or p["link"] != q["link"] or (p["oneway"] and u == v) or p["roundabout"] != q["roundabout"]:
                    continue
                c = -float(heading(i, u) @ heading(j, v))
                if c > 0.8:
                    pairs.append((-(c + (0.3 if p["name"] == q["name"] else 0) - 0.05 * abs(p["rank"] - q["rank"])), es[a], es[b]))
        for _, a, b in sorted(pairs):
            if a not in link and b not in link:
                link[a], link[b] = b, a
    used, out = set(), []
    for i in sorted(range(len(ways)), key=lambda i: ways[i]["road"]["rank"]):
        if i in used:
            continue
        cur, end, guard = i, 0, 0  # walk back to the start
        while (cur, end) in link and guard < len(ways):
            j, v = link[(cur, end)]
            cur, end, guard = j, 1 - v, guard + 1
            if cur == i:
                break
        if ways[cur]["road"]["oneway"] and end == 1:
            raise AssertionError("one-way chain walked against its direction")
        run, e = [], end
        while cur not in used:
            used.add(cur); run.append((cur, e == 1))
            nxt = link.get((cur, 1 - e))
            if nxt is None:
                break
            cur, e = nxt
        nodes, owner = [], []
        for w, rev in run:
            n = ways[w]["nodes"][::-1] if rev else ways[w]["nodes"]
            for k in n[1:] if nodes else n:
                nodes.append(k)
            owner += [(w, rev)] * (len(n) - 1)
        out.append({"nodes": nodes, "owner": owner, "rank": min(ways[w]["road"]["rank"] for w, _ in run)})
    fixed = {}
    for c in sorted(out, key=lambda c: c["rank"]):
        _smooth(c, ways, pos, fixed)
    return out, fixed


def _smooth(c, ways, pos, fixed):
    P = np.array([fixed.get(k, pos[k]) for k in c["nodes"]], float)
    seg = np.maximum(np.hypot(*np.diff(P, axis=0).T), 1e-3)
    s = np.r_[0, np.cumsum(seg)]
    n = max(2, int(round(s[-1] / STEP)) + 1)
    t = np.linspace(0, s[-1], n)
    raw = np.c_[np.interp(t, s, P[:, 0]), np.interp(t, s, P[:, 1])]
    r0 = ways[c["owner"][0][0]]["road"]
    metres = 5.0 if r0["roundabout"] or r0["rank"] > 5 else 9.0 if r0["link"] or r0["rank"] >= 2 else 16.0
    sigma = min(metres, s[-1] / 6) / (t[1] - t[0])
    line = raw + 0
    if n > 4:
        ramp = np.linspace(0, 1, n)[:, None]  # filter the deviation from the chord, so both ends stay put
        chord = raw[0] * (1 - ramp) + raw[-1] * ramp
        line = chord + _odd_filter(raw - chord, sigma)
    idx = np.clip(np.rint(np.interp(s, t, np.arange(n))).astype(int), 0, n - 1)
    pins = [(i, np.subtract(fixed[k], line[i])) for i, k in zip(idx, c["nodes"]) if k in fixed]
    if pins:  # pass exactly through nodes another road already placed
        shift = np.zeros_like(line); weight = np.full(n, 1e-9)
        for i, d in pins:
            w = np.exp(-(((np.arange(n) - i) * (t[1] - t[0])) / 14.0) ** 2)
            shift += w[:, None] * d; weight += w
        line += shift / np.maximum(weight, 1)[:, None]
        for i, d in pins:
            line[i] = raw[i] if i in (0, n - 1) else line[i]
    for i, k in zip(idx, c["nodes"]):
        fixed.setdefault(k, tuple(line[i]))
    c["xz"], c["at"], c["seg"] = line, idx, np.repeat(np.arange(len(c["owner"])), np.diff(idx))
    if len(c["seg"]) < n - 1:
        c["seg"] = np.r_[c["seg"], np.full(n - 1 - len(c["seg"]), len(c["owner"]) - 1)]


def _odd_filter(v, sigma):
    """Gaussian filter that keeps zero ends at zero (odd reflection)."""
    n = len(v)
    big = np.r_[-v[:0:-1], v, -v[-2::-1]]
    return gaussian_filter1d(big, sigma, axis=0, mode="nearest")[n - 1:2 * n - 1]


def fit_widths(ways, ch):
    """Where two carriageways are mapped closer than their assumed widths allow, trust the map and narrow the lanes."""
    pts, dirs, way, chain = [], [], [], []
    for k, c in enumerate(ch):
        d = np.diff(c["xz"], axis=0)
        pts.append((c["xz"][1:] + c["xz"][:-1]) / 2); dirs.append(d / np.maximum(np.hypot(*d.T), 1e-6)[:, None])
        way.append(np.array([w for w, _ in c["owner"]])[c["seg"]]); chain.append(np.full(len(d), k))
    pts, dirs, way, chain = np.vstack(pts), np.vstack(dirs), np.concatenate(way), np.concatenate(chain)
    layer = np.array([q["road"]["layer"] for q in ways])
    half = np.array([width(q["road"]) / 2 for q in ways])
    p = cKDTree(pts).query_pairs(28, output_type="ndarray")
    a, b = p.T
    d = pts[b] - pts[a]
    side = np.abs(d[:, 0] * dirs[a, 1] - d[:, 1] * dirs[a, 0])
    along = np.abs((d * dirs[a]).sum(1))
    ok = (chain[a] != chain[b]) & (np.abs((dirs[a] * dirs[b]).sum(1)) > 0.985) & (along < 2) & (layer[way[a]] == layer[way[b]]) & (side > 5)
    a, b, side = a[ok], b[ok], side[ok]
    ratio = (side - 0.6) / (half[way[a]] + half[way[b]])
    seen = defaultdict(list)
    for i, j, r in zip(way[a], way[b], ratio):
        seen[i].append(r); seen[j].append(r)
    n = 0
    for w, rs in seen.items():
        r = ways[w]["road"]
        length = (way == w).sum()
        k = np.percentile(rs, 25)
        if k < 1 and len(rs) > 0.4 * length:  # a real neighbour along the way, not a passing junction
            r["lane"] = max(2.7, r["lane"] * k); r["left"] = max(0.15, r["left"] * k); r["right"] = max(0.15, r["right"] * k); n += 1
    return n


def build(data_dir, region):
    ways, pos, tags, restrictions, assumed = load(Path(data_dir) / "osm_roads.json", region)
    import detail  # it needs this module
    pos = detail.centre(ways, pos, str(data_dir), region)
    ch, fixed = chains(ways, pos)
    detail.street_widths(ways, ch, str(data_dir), region)
    assumed["narrowed to fit"] = fit_widths(ways, ch)
    return {"ways": ways, "chains": ch, "pos": fixed, "tags": tags, "restrictions": restrictions, "assumed": assumed, "region": region}


def check(net):
    ways, worst = net["ways"], 0.0
    joined = sum(len(c["owner"]) for c in net["chains"]) == sum(len(w["nodes"]) - 1 for w in ways)
    assert joined, "a way was lost or used twice"
    gap = max(np.hypot(*(c["xz"][i] - net["pos"][k])) for c in net["chains"] for i, k in zip(c["at"], c["nodes"]))
    moved = []
    km = Counter()
    for c in net["chains"]:
        d = np.hypot(*np.diff(c["xz"], axis=0).T)
        for i, (w, _) in enumerate(c["owner"]):
            km[ways[w]["road"]["kind"]] += d[c["seg"] == i].sum() / 1000
        assert np.isfinite(c["xz"]).all()
    print(f"{len(ways)} ways, {len(net['chains'])} chains, km:", {k: round(v, 1) for k, v in km.items()})
    print(f"largest gap between roads that share a node: {gap:.2f} m; values assumed: {dict(net['assumed'])}")
    return gap


if __name__ == "__main__":
    data, out, region = sys.argv[1:4]
    net = build(data, region)
    check(net)
    Path(out).mkdir(parents=True, exist_ok=True)
    pickle.dump(net, open(Path(out) / "network.pkl", "wb"))
