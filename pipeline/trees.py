"""Trees for the tree system of the Custom Shaders Patch: models with three levels of detail, and where they stand.

The broad-leaved trees are CC0 scans from Poly Haven with millions of triangles. Their crown is split into bunches; some bunches are drawn
into a sheet from three sides and every bunch of the crown is then replaced by those pictures, on the thinned out real branches.
Palms are modelled leaf by leaf. Needs: pip install xxhash.

Usage: python pipeline/trees.py forge WORK_DIR BLENDER [KIND ...]      makes WORK_DIR/trees/KIND.zip
"""
import io, json, struct, subprocess, sys, urllib.request, zipfile
from pathlib import Path

import numpy as np
import xxhash
from PIL import Image
from scipy.cluster.vq import kmeans2
from scipy.ndimage import gaussian_filter

from skin import dds, photo, tone
from treefile import POINT, load

CELL, COLS, ROWS = 512, 8, 3
CLEAR = .27  # share of the height kept free of leaves: trees of streets and squares are pruned so that people and lorries pass below
# kind: scan, height of the model in metres, width factor, (bunches near, middle, far), picture tint, triangles of the wood
SCANS = {"sibipiruna": ("jacaranda_tree", 11.0, 1.0, 420, (.76, .87, .58), (2600, 1000, 400)),
         "street": ("tree_small_02", 8.0, 1.05, 340, (.96, .97, .64), (1800, 700, 350)),
         "oiti": ("island_tree_01", 8.0, .92, 420, (.67, .84, .58), (1800, 700, 400)),
         "ficus": ("island_tree_02", 7.0, 1.0, 420, (.73, .87, .58), (1800, 700, 400)),
         "ipe": ("jacaranda_tree", 10.0, .85, 300, (1.95, .74, 1.4), (2600, 1000, 400))}  # in flower, without green leaves
SCANS |= {f"{k}_alta": SCANS[k] for k in ("sibipiruna", "street")}  # the same trees pruned high, for the edge of the road
# kind: height, trunk radius at the foot and under the crown, leaves, leaf length, droop, leaflets of one side, ring marks
PALMS = {"imperial": (16.0, .34, .2, 26, 3.9, .75, 1.0), "jeriva": (9.0, .16, .11, 22, 3.4, 1.25, 1.35)}


def fetch(work, name):
    """Scan as glTF with 2k pictures, downloaded once."""
    d = work / "tex/trees" / name
    if not (d / f"{name}.gltf").exists():
        get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "map-research/1.0"}), timeout=300).read()
        g = json.loads(get(f"https://api.polyhaven.com/files/{name}"))["gltf"]["2k"]["gltf"]
        for p, f in [*g["include"].items(), (f"{name}.gltf", g)]: (d / p).parent.mkdir(parents=True, exist_ok=True); (d / p).write_bytes(get(f["url"]))
    g = json.loads((d / f"{name}.gltf").read_text()); raw = np.memmap(d / g["buffers"][0]["uri"], "u1"); parts = {}

    def read(i):
        a = g["accessors"][i]; v = g["bufferViews"][a["bufferView"]]; t, w = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]], {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        if v.get("byteStride", 0) not in (0, w * int(t[2])): raise SystemExit("mixed vertex data is not supported")
        o = v.get("byteOffset", 0) + a.get("byteOffset", 0); return np.frombuffer(raw[o:o + a["count"] * w * int(t[2])].tobytes(), t).reshape(-1, w)

    for p in g["meshes"][0]["primitives"]:
        m = g["materials"][p["material"]]; kind = "leaves" if "leaves" in m["name"] else "twigs" if "branch" in m["name"] else "trunk"
        pic = d / g["images"][g["textures"][m["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"]]["uri"]
        parts[kind] = {"pos": read(p["attributes"]["POSITION"]), "uv": read(p["attributes"]["TEXCOORD_0"]), "tri": read(p["indices"]).reshape(-1, 3).astype(int), "pic": pic}
    return parts


def scatter(part, tris, n, rng):
    """Random points on triangles with the colour of the scan there."""
    A, B, C = (part["pos"][part["tri"][tris, k]].astype(float) for k in range(3)); area = np.linalg.norm(np.cross(B - A, C - A), axis=1)
    k = rng.choice(len(tris), n, p=area / area.sum()); w = rng.random((n, 2)); w[w.sum(1) > 1] = 1 - w[w.sum(1) > 1]; f = lambda a, b, c: a[k] + (b - a)[k] * w[:, :1] + (c - a)[k] * w[:, 1:]
    uv = f(*(part["uv"][part["tri"][tris, j]].astype(float) for j in range(3))) % 1; img = part["img"]; s = img.shape[0]; c = img[(uv[:, 1] * s).astype(int) % s, (uv[:, 0] * s).astype(int) % s]
    nn = np.cross(B - A, C - A)[k]; return f(A, B, C), c, nn / np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12)


def splat(a, b, depth, colour, size):
    """Picture of a cloud of points seen along the depth axis; a and b run from -1 to 1."""
    n = size * 2; x, y = ((a + 1) / 2 * n).astype(int), ((1 - b) / 2 * n).astype(int); ok = (x >= 0) & (x < n) & (y >= 0) & (y < n); x, y, d, c = x[ok], y[ok], depth[ok], colour[ok]
    o = np.argsort(d); img, hit = np.zeros((n, n, 3)), np.zeros((n, n)); img[y[o], x[o]] = c[o]; hit[y[o], x[o]] = 1
    img, hit = (v.reshape(size, 2, size, 2, -1).sum((1, 3)) for v in (img, hit)); return img / np.maximum(hit, 1), hit[..., 0] / 4


def finish(rgb, a):
    """Spread the leaf colour under the cut-out, so that edges do not turn dark, and make the cut-out crisp."""
    solid = a > .3; w = gaussian_filter(solid.astype(float), 8) + 1e-4; mean = rgb[solid].mean(0); fill = np.dstack([(gaussian_filter(rgb[..., k] * solid, 8) + 1e-4 * mean[k]) / w for k in range(3)])
    return np.where(solid[..., None], rgb, fill), np.clip(a * 1.7, 0, 1) * 255


def bunches(leaf, twig, k, rng):
    """Split the crown into bunches: middle, spread and outward direction of each, and the triangles they own."""
    mid = leaf["pos"][leaf["tri"]].mean(1); s = mid[rng.choice(len(mid), 70000)]; C, _ = kmeans2(s, k, minit="++", seed=3, iter=12)
    from scipy.spatial import cKDTree
    T = cKDTree(C); own = T.query(mid, workers=-1)[1]; n = np.bincount(own, minlength=k); ok = n > .15 * np.median(n[n > 0]); rms = np.array([np.sqrt(((mid[own == i] - C[i]) ** 2).sum(1).mean()) if ok[i] else 0 for i in range(k)])
    return C, rms, ok, own, T.query(twig["pos"][twig["tri"]].mean(1), workers=-1)[1]


def cards(C, rad, out, cell, view, flip, rng, tilt=.3):
    """Square pictures: middle, half size, outward direction, picture number and side (0 across, 1 facing, 2 from above)."""
    n = len(C); up = np.tile([0, 1.0, 0], (n, 1)) + rng.normal(0, tilt, (n, 3)); up /= np.linalg.norm(up, axis=1, keepdims=True); o = out - (out * up).sum(1, keepdims=True) * up; o /= np.linalg.norm(o, axis=1, keepdims=True); t = np.cross(up, o)
    X = np.where((view == 1)[:, None], t, o); Y = np.where((view == 2)[:, None], t, up); X = X * rad[:, None]; Y = Y * rad[:, None]; P = np.stack([C - X - Y, C + X - Y, C + X + Y, C - X + Y], 1)
    u = np.array([0, 1, 1, 0.0])[None].repeat(n, 0); e = .004; u = np.where((flip & (view == 1))[:, None], 1 - u, u).clip(e, 1 - e); v = np.array([1, 1, 0, 0.0]).clip(e, 1 - e)[None]
    return P, np.stack([(cell[:, None] % COLS + u) / COLS, (cell[:, None] // COLS + v) / ROWS], 2)


def quads(P, uv, N, ao):
    """Four corners each to a list of points and triangles."""
    n = len(P); i = np.arange(n)[:, None] * 4; return P.reshape(-1, 3), N.reshape(-1, 3), uv.reshape(-1, 2), ao.reshape(-1), np.vstack([i + [0, 1, 2], i + [0, 2, 3]])


def thick(part, H, n):
    """Triangles of the largest connected pieces."""
    from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
    P, tri = part["pos"], part["tri"]; _, inv = np.unique((P / H * 4e4).round().astype(int), axis=0, return_inverse=True); e = inv.ravel()[tri]; m = e.max() + 1; _, lab = connected_components(coo_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 2]])), (m, m)), directed=False)
    own = lab[e[:, 0]]; A, B, C = (P[tri[:, j]] for j in range(3)); area = np.bincount(own, np.linalg.norm(np.cross(B - A, C - A), axis=1)); return tri[np.isin(own, np.argsort(-area)[:n])]


def grow(kind, work, blender):
    """Model of one scanned tree: pictures and three levels of (wood, leaves)."""
    scan, H, wide, k, tint, wood = SCANS[kind]; rng = np.random.default_rng(7); S = fetch(work, scan)
    base = S["trunk"]["pos"]; low = base[base[:, 1] < base[:, 1].min() + .04 * np.ptp(base[:, 1])]; foot = np.r_[np.median(low[:, 0]), max(0, base[:, 1].min()), np.median(low[:, 2])]; f = H / (S["leaves"]["pos"][:, 1].max() - foot[1])
    for p in S.values(): p["pos"] = (p["pos"] - foot) * [f * wide, f, f * wide]; p["img"] = np.asarray(Image.open(p["pic"]).convert("RGB"), float)
    if kind == "ipe": S["leaves"]["img"] = S["leaves"]["img"].max(2, keepdims=True).repeat(3, 2)  # the colour of the flowers comes from the tint alone
    C, rms, ok, own, mine = bunches(S["leaves"], S["twigs"], k, rng); axis = np.median(C[ok], 0); out = (C - axis) * [1, 0, 1] + rng.normal(0, .02 * H, C.shape) * [1, 0, 1]; out /= np.linalg.norm(out, axis=1, keepdims=True)
    size = np.bincount(own, minlength=k); far_ = np.linalg.norm((C - axis) * [1, 1.4, 1], axis=1); good = np.flatnonzero(ok & (size > np.median(size[ok])) & (far_ > np.median(far_[ok]))); pick = rng.choice(good, COLS, replace=False)
    sheet, alpha = np.zeros((ROWS * CELL, COLS * CELL, 3)), np.zeros((ROWS * CELL, COLS * CELL)); half = np.zeros(COLS)
    for j, i in enumerate(pick):
        p, c, n = scatter(S["leaves"], np.flatnonzero(own == i), 2600000, rng); lit = c.max(1) > 26; p, c, n = p[lit], c[lit] * tint, n[lit]
        if (mine == i).any(): q, d, m = scatter(S["twigs"], np.flatnonzero(mine == i), 500000, rng); p, c, n = np.vstack([p, q]), np.vstack([c, d * .8]), np.vstack([n, m])
        o = out[i]; t = np.cross([0, 1.0, 0], o); r = p - C[i]; L = np.c_[r @ o, r[:, 1], r @ t]; half[j] = h = np.quantile(np.abs(L).max(1), .985); L /= h; shade = .72 + .28 * np.clip(L[:, 1] * .5 + .5, 0, 1)  # lower leaves sit in the shade of the bunch
        for v, (a, b, z, w) in enumerate(((L[:, 0], L[:, 1], L[:, 2], n @ t), (L[:, 2], L[:, 1], L[:, 0], n @ o), (L[:, 0], L[:, 2], L[:, 1], n[:, 1]))):
            img, al = splat(a, b, z, c * (shade * (.7 + .3 * np.abs(w)) * (.8 + .2 * np.clip(z * .5 + .5, 0, 1)))[:, None], CELL); img, al = finish(img, al); sheet[v * CELL:(v + 1) * CELL, j * CELL:(j + 1) * CELL] = img; alpha[v * CELL:(v + 1) * CELL, j * CELL:(j + 1) * CELL] = al
    # wood: the trunk and the thick branches only, thin ones are in the pictures
    woods = {}; tw = S["twigs"]
    for name, part, tri, share in (("trunk", S["trunk"], thick(S["trunk"], H, 12), .6), ("twigs", tw, thick(tw, H, 90), .4)):
        a, b = work / f"tex/trees/{kind}_{name}_in.npz", work / f"tex/trees/{kind}_{name}.npz"; np.savez(a, pos=part["pos"].astype("f4"), uv=part["uv"], tri=tri.astype("i4"))
        r = subprocess.run([str(blender), "-b", "--factory-startup", "-P", str(Path(__file__).with_name("thin_wood.py")), "--", str(a), str(b), *(str(int(c * share)) for c in wood)], capture_output=True, text=True)
        if not b.exists(): raise SystemExit(r.stdout[-1500:] + r.stderr[-1500:])
        woods[name] = dict(np.load(b)); a.unlink(); b.unlink()
    use = np.flatnonzero(ok & (C[:, 1] - 1.3 * rms > (.46 if kind.endswith("_alta") or kind == "ipe" else CLEAR) * H)); near = np.abs(rms[use, None] / rms[pick][None] - 1) + rng.random((len(use), COLS)) * .5; rep = near.argmin(1); rad = half[rep] * rms[use] / rms[pick][rep]; lods = []
    edge = np.linalg.norm((C[use] - axis) / np.maximum(np.quantile(np.abs(C[use] - axis), .97, 0), 1e-6), axis=1); order = rng.permutation(len(use))
    for lod, (part, sides, big) in enumerate(((1, (0, 1, 2), 1.18), (.75, (0, 1), 1.3), (.4, (1, 0), 1.65))):
        s = np.sort(order[:int(len(use) * part)]); i = np.concatenate([s] * len(sides)); v = np.repeat(sides, len(s)); P, uv = cards(C[use][i], rad[i] * big, out[use][i], rep[i] + v * COLS, v, rng.random(len(i)) < .5, np.random.default_rng(9 + lod))
        N = P - axis * [1, .75, 1]; N /= np.linalg.norm(N, axis=2, keepdims=True); d = np.linalg.norm((P - axis) / np.maximum(np.quantile(np.abs(C[use] - axis), .97, 0), 1e-6), axis=2); ao = np.clip(70 + 150 * d + 40 * (P[..., 1] - axis[1]) / H, 60, 255)
        lods.append([(name, *(woods[name][f"{q}_{lod}"] for q in ("pos", "nrm")), woods[name][f"uv_{lod}"], np.full(len(woods[name][f"pos_{lod}"]), 170.0), None) for name in ("trunk", "twigs")] + [("leaves", *quads(P, uv, N, ao))])
    pics = {"leaves": dds(sheet, alpha)} | {n: dds(np.asarray(Image.fromarray(np.clip(S[n]["img"] * .85, 0, 255).astype("u1")).resize((1024, 1024), Image.LANCZOS), float)) for n in ("trunk", "twigs")}
    return H, lods, pics, sheet, alpha


def frond(n=512):
    """One palm leaf from above: stem along the middle and narrow leaflets that point to the tip, with folds and light along each."""
    rng = np.random.default_rng(43); s = 3; from PIL import ImageDraw; img = Image.new("RGBA", (2048 * s // 2, n * s // 2 * 2)); W, H = img.size; d = ImageDraw.Draw(img); mid = H / 2
    for layer in range(2):
        for x in np.linspace(.07 * W, .97 * W, 92):
            L = H * .49 * np.clip(np.sin(np.clip(x / W * 1.08, 0, 1) ** .62 * np.pi), .05, 1) ** .55
            for sg in (1, -1):
                a = np.radians(rng.normal(60 - 34 * (x / W) ** 2, 5)); l = L * rng.uniform(.86, 1.02); tip = np.r_[x + l * np.cos(a), mid + sg * min(l * np.sin(a), mid - 4)]; w = H * .0125; g = rng.uniform(.75, 1.15) * (.75 if layer == 0 else 1); q = np.r_[x, mid]; e = (tip - q) / np.linalg.norm(tip - q); nn = np.r_[-e[1], e[0]] * w; m = q + (tip - q) * .35
                for side, c in ((1, (92, 124, 50)), (-1, (72, 102, 40))): d.polygon([tuple(q), tuple(m + nn * side), tuple(tip)], fill=(*(int(min(255, v * g)) for v in c), 255))
    d.line((0, mid, W * .97, mid), fill=(150, 152, 84, 255), width=int(H * .012)); a = np.asarray(img.resize((2048, n), Image.LANCZOS), float); rgb = a[..., :3].copy(); rgb[a[..., 3] < 80] = (80, 110, 44); return rgb, np.clip(a[..., 3] * 1.5, 0, 255)


def palm(kind):
    """Palm: ringed trunk, green shaft, and a full crown of leaves that arch down, each folded along its stem."""
    H, r0, r1, count, L, droop, lean = PALMS[kind]; royal = kind == "imperial"; lods = []; top = H - 1.6; crown = np.r_[0, top, 0]
    for lod, (sides, seg, share) in enumerate(((14, 6, 1), (8, 4, 1), (5, 2, .7))):
        rng = np.random.default_rng(3); parts = []

        def tube(prof, name, tile):
            y, r = np.array(prof, float).T; a = np.linspace(0, 2 * np.pi, sides + 1); P = np.stack([r[:, None] * np.cos(a), np.repeat(y[:, None], sides + 1, 1), r[:, None] * np.sin(a)], 2); N = np.stack([np.tile(np.cos(a), (len(y), 1)), np.full(P.shape[:2], .05), np.tile(np.sin(a), (len(y), 1))], 2); uv = np.stack([np.tile(a / (2 * np.pi), (len(y), 1)), np.repeat(-y[:, None] / tile, sides + 1, 1)], 2)
            i = (np.arange(len(y) - 1)[:, None] * (sides + 1) + np.arange(sides)).ravel(); t = np.vstack([np.c_[i, i + 1, i + sides + 2], np.c_[i, i + sides + 2, i + sides + 1]]); parts.append((name, P.reshape(-1, 3), N.reshape(-1, 3), uv.reshape(-1, 2), np.full(P.shape[0] * P.shape[1], 190.0), t))

        shaft = top - (1.9 if royal else .5); tube([(-.2, r0 * 1.25), (.5, r0), (shaft * .45, r0 * (1.02 if royal else .85)), (shaft, r1)], "trunk", 1.2)
        if royal: tube([(shaft, r1 * 1.15), (shaft + .5, r1 * 1.2), (top, r1 * .55)], "shaft", 1.0)
        V, NN, UV, AO, T = [], [], [], [], []; n = int(count * share)
        for j in range(n):
            f = j * 2.39996; rise = np.interp(j / n, [0, 1], [1.35, -.35 if royal else -.1]) + rng.normal(0, .08); l = L * rng.uniform(.88, 1.06) * (1 if j > 2 else .8); d = np.r_[np.cos(f), 0, np.sin(f)]; side = np.r_[-np.sin(f), 0, np.cos(f)]; s = np.linspace(0, 1, seg + 1); ang = rise - droop * lean * s ** 1.4; dx, dy = np.cos(ang), np.sin(ang); step = l / seg
            x = np.r_[0, np.cumsum((dx[1:] + dx[:-1]) / 2 * step)]; y = np.r_[0, np.cumsum((dy[1:] + dy[:-1]) / 2 * step)]; stem = crown + x[:, None] * d + y[:, None] * [0, 1, 0]; nn = -dy[:, None] * d + dx[:, None] * np.r_[0, 1, 0]; w = l * .25; twist = rng.normal(0, .25); base = len(V) and sum(map(len, V))
            for sg in (-1, 1):  # two halves, folded like a roof
                e = stem + sg * w * (np.cos(.55 + sg * twist) * side - sg * 0) - w * np.sin(.55 + sg * twist) * nn; o = sum(map(len, V)); V.append(np.vstack([stem, e])); m = nn * .8 + sg * side * .45 + [0, .3, 0]; m /= np.linalg.norm(m, axis=1, keepdims=True); NN.append(np.vstack([m, m])); UV.append(np.vstack([np.c_[s, np.full(seg + 1, .5)], np.c_[s, np.full(seg + 1, .5 + sg * .49)]])); AO.append(np.tile(np.interp(s, [0, .5, 1], [120, 215, 255]), 2)); i = np.arange(seg) + o; T.append(np.vstack([np.c_[i, i + 1, i + seg + 2], np.c_[i, i + seg + 2, i + seg + 1]]))
        parts.append(("leaves", np.vstack(V), np.vstack(NN), np.vstack(UV), np.concatenate(AO), np.vstack(T))); lods.append(parts)
    y = np.arange(1024)[:, None, None]; ring = 1 - .28 * np.exp(-((y % 128 - 64) / 7.0) ** 2); bark = tone(photo("Concrete042A") * .5 + photo("Bark012") * .5, (158, 150, 138) if royal else (128, 116, 100), .9) * ring; leaf = frond()
    return H, lods, {"trunk": dds(bark), "leaves": dds(*leaf)} | ({"shaft": dds(tone(photo("Concrete042A"), (104, 138, 66), .5))} if royal else {}), leaf[0], leaf[1]


def save(path, H, lods, pics, far, shade):
    """Tree file of the patch: a zip with its models, pictures and settings. Points are stored as shares of one box common to all levels."""
    wide = max(np.abs(part[1][:, [0, 2]]).max() for l in lods for part in l); names = sorted(pics); flat = dds(np.full((8, 8, 3), (128, 128, 255.0))); files = {f"{n}.dds": pics[n] for n in names} | {"flat.dds": flat}; order = list(files)
    ini = f"[BASIC]\nHEIGHT={H}\nWIDTH={2 * wide:.3f}\nDISTANCE=4000\n\n[SHADING]\n" + "".join(f"{k}={v}\n" for k, v in shade.items()) + "\n[NORMALS]\nBOOST=0.6\nSPHERE=0.8\n\n[LEAVES]\nMULT=20\nOFFSET=0\n\n[FAKE_SHADOW]\nSIZE=1\nOPACITY=0.6\n"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for i, l in enumerate(lods):
            b = io.BytesIO(); b.write(struct.pack("<IBI", 1, 0, len(order)))
            for n in order: b.write(struct.pack("<I", xxhash.xxh32(files[n]).intdigest() or 1) + struct.pack("<I", len(n)) + n.encode())
            for name, P, N, uv, ao, tri in l:
                v = np.zeros(len(P), POINT); v["p"] = P / [wide, H, wide]; v["n"] = N; v["uv"] = uv; v["ao"] = 255; v["ao"][:, 0] = ao; v["ao"][:, 3] = 0
                if tri is None: v, tri = np.unique(v, return_inverse=True); tri = tri.reshape(-1, 3)
                A, B, D = (v["p"][tri[:, k]] * [wide, H, wide] for k in range(3)); g = np.cross(B - A, D - A); turn = (g * v["n"][tri[:, 0]]).sum(1) > 0; tri[turn] = tri[turn][:, [0, 2, 1]]
                Q = v["uv"]; du, dv = Q[tri[:, 1]] - Q[tri[:, 0]], Q[tri[:, 2]] - Q[tri[:, 0]]; A, B, D = (v["p"][tri[:, k]] * [wide, H, wide] for k in range(3)); T = (B - A) * dv[:, 1:] - (D - A) * du[:, 1:]; T *= np.where(du[:, 0] * dv[:, 1] - du[:, 1] * dv[:, 0] < 0, -1, 1)[:, None]
                t = np.zeros((len(v), 3)); [np.add.at(t, tri[:, k], T) for k in range(3)]; t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12); v["t"] = np.clip(t * 127.5 + 127.5, 0, 255)
                if len(v) > 65535: raise SystemExit(f"{name}: too many points for one part")
                b.write(struct.pack("<3i", order.index(f"{name}.dds"), order.index("flat.dds"), tri.size) + tri.astype("<u2").tobytes() + struct.pack("<i", len(v)) + v.tobytes())
            low = np.vstack([p[1] for p in l if p[0] == "trunk"]); low = low[low[:, 1] < .06 * H]; b.write(struct.pack("<iif", -1, 4, float(np.abs(low[:, [0, 2]]).max(0).min() / wide)))
            z.writestr(f"lod{i}.mesh", b.getvalue()); ini += f"\n[LOD_{i}]\nMODEL=lod{i}.mesh\nDISTANCE={far[i]}\n"
        z.writestr("tree.ini", ini)
        for n in order: z.writestr(n, files[n])


if __name__ == "__main__":
    work, blender, *kinds = map(Path, sys.argv[2:]); (work / "trees").mkdir(exist_ok=True)
    for k in map(str, kinds or [*SCANS, *PALMS]):
        H, lods, pics, sheet, alpha = palm(k) if k in PALMS else grow(k, work, blender)
        Image.fromarray(np.dstack([np.clip(sheet, 0, 255), alpha]).astype("u1")).save(work / f"trees/{k}.png")
        save(work / f"trees/{k}.zip", H, lods, pics, (25, 70, 160), dict(SPECULAR=.06, SUBSCATTERING=.6, REFLECTIVITY=.04, BRIGHTNESS=1, USE_AO_CHANNEL=.6))
        h, w, back, _ = load(work / f"trees/{k}.zip"); print(f"{k}: {h} m high, {w:.1f} m wide, triangles {[sum(len(t) for *_, t in l) for l in back]}")
