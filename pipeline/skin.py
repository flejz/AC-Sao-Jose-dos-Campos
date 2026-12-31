"""Give the models real surfaces: photo grain, relief and reflections instead of flat paint.

Photos are CC0 scans from ambientCG, fetched on first use and kept outside the repository.
Usage: python pipeline/skin.py PHOTO_DIR MODELS_DIR OUT_DIR       (re-skins finished models in seconds; mesh.py does the same while building)
"""
import io, struct, sys, urllib.request, zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

import kn5
from textures import noise

PHOTOS = Path("D:/ac-sjc/tex")
SPAN = 60.0  # metres covered by the large stain maps of the ground
GROUND = {"asphalt": 5, "lot": 6, "walk": 3, "grass": 6, "yard": 6, "plaza": 6, "bike": 6}  # material: metres per texture repeat in the plain model


def photo(name, kind="Color", size=1024):
    f = PHOTOS / name / f"{name}_2K-JPG_{kind}.jpg"
    if not f.exists():
        q = urllib.request.Request(f"https://ambientcg.com/get?file={name}_2K-JPG.zip", headers={"User-Agent": "map-research/1.0"})
        with zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(q, timeout=120).read())) as z:
            f.parent.mkdir(parents=True, exist_ok=True)
            for n in z.namelist():
                if n.endswith(".jpg"): (f.parent / Path(n).name).write_bytes(z.read(n))
    return np.asarray(Image.open(f).convert("RGB").resize((size, size), Image.LANCZOS), float)


def dds(rgb, alpha=None):
    """Compressed texture with all its smaller copies; cut-outs keep their covered area, so that far trees do not go bald."""
    img = Image.fromarray(np.clip(rgb if alpha is None else np.dstack([rgb, alpha]), 0, 255).astype("u1")); kind = "DXT1" if alpha is None else "DXT5"
    w, h = img.size; levels, area = [], None if alpha is None else (np.asarray(alpha) > 127).mean()
    while True:
        a = img.resize((max(w >> len(levels), 4), max(h >> len(levels), 4)), Image.BOX)
        if alpha is not None:
            p = np.asarray(a).astype(float); cut = np.quantile(p[..., 3], 1 - area) if 0 < area < 1 else 127; p[..., 3] = np.clip(p[..., 3] * 128 / max(cut, 8), 0, 255); a = Image.fromarray(p.astype("u1"))
        b = io.BytesIO(); a.save(b, "DDS", pixel_format=kind); levels.append(b.getvalue()[128:])
        if max(w >> len(levels), h >> len(levels)) < 4: break
    b = io.BytesIO(); img.save(b, "DDS", pixel_format=kind); head = bytearray(b.getvalue()[:128])
    struct.pack_into("<I", head, 8, struct.unpack_from("<I", head, 8)[0] | 0x20000); struct.pack_into("<2I", head, 20, len(levels[0]), 0); struct.pack_into("<I", head, 28, len(levels)); struct.pack_into("<I", head, 108, 0x401008)
    return bytes(head) + b"".join(levels)


def relief(height, strength):
    gy, gx = np.gradient(np.pad(height, 1, mode="wrap")); n = np.dstack([-gx[1:-1, 1:-1] * strength, -gy[1:-1, 1:-1] * strength, np.ones(height.shape)])
    return (n / np.linalg.norm(n, axis=2, keepdims=True) * .5 + .5) * 255


def tone(a, mean, keep=1.0):
    """Move a photo to a mean colour, keeping its grain."""
    return np.clip((a - a.mean((0, 1))) * keep + np.array(mean, float), 0, 255)


def stains(base, spread, seed, n=2048):
    return np.clip(base + noise(n, [(3, spread * .25), (14, spread * .4), (60, spread * .6), (170, spread * .6)], seed), 0, 255)


def share(n, *cuts):
    """Mask of four materials: each argument is the share of ground taken by the second, third and fourth."""
    out = np.zeros((n, n, 4)); left = np.ones((n, n))
    for k, c in enumerate(cuts, 1):
        v = noise(n, [(4, .35), (20, .7), (50, 1)], 70 + k + int(c * 1000)); e = np.quantile(v, 1 - c) if c else 9e9
        m = np.clip((v - e) * 3 + .5, 0, 1) * left * (c > 0); out[..., k] = m; left = left - m
    out[..., 0] = left
    return out * 255


def mosaic(n=1024):
    """Pedra portuguesa: small light and dark stones laid in slanting stripes as around the city squares."""
    rng = np.random.default_rng(17); k = 96; c = n / k; y, x = np.mgrid[0:n, 0:n]; i, j = np.meshgrid(np.arange(k), np.arange(k)); P = np.c_[((i + .5 + rng.uniform(-.3, .3, i.shape)) * c).ravel(), ((j + .5 + rng.uniform(-.3, .3, i.shape)) * c).ravel()]
    from scipy.spatial import cKDTree
    d, s = cKDTree(P % n, boxsize=n).query(np.c_[x.ravel(), y.ravel()], k=2); gap = (d[:, 1] - d[:, 0]).reshape(n, n); s = s[:, 0].reshape(n, n)
    dark = np.sin((P[:, 0] + P[:, 1]) / n * 8 * np.pi) > 0; col = np.where(dark[:, None], (74, 74, 76), (188, 182, 170)) + rng.normal(0, 9, (len(P), 1))
    return np.clip(col[s] * np.clip(.45 + gap / 2.2, 0, 1)[..., None], 0, 255)


@lru_cache(None)
def ground():
    """Textures and settings of the ground: a large stain map, a mask, four photo materials and their relief."""
    stone = mosaic(); old, soil, cement, slab, grass = photo("Asphalt031"), photo("Ground111"), photo("Concrete042A"), photo("Concrete047A"), photo("Grass004")
    fresh = tone(old, (84, 84, 86), .75); worn = tone(old, (126, 124, 121)); y, x = np.mgrid[0:1024, 0:1024]
    slabs = tone(slab, (168, 162, 152)); joint = (x % 128 < 3) | (y % 128 < 3); slabs = slabs * (1 + .1 * (np.random.default_rng(3).random((8, 8)) - .5).repeat(128, 0).repeat(128, 1))[..., None]; slabs[joint] *= .55
    dry = tone(grass, (148, 136, 84)); green = tone(grass, (104, 118, 62)); red = tone(soil, (158, 112, 84))
    T = {"d_worn": worn, "d_fresh": fresh, "d_cement": tone(cement, (150, 147, 140), 1.4), "d_soil": red, "d_slabs": slabs, "d_green": green, "d_dry": dry, "d_mosaic": stone, "d_red": tone(old, (150, 74, 58), .8)}
    T |= {"n_asphalt": photo("Asphalt031", "NormalDX"), "n_grass": photo("Grass004", "NormalDX"), "n_soil": photo("Ground111", "NormalDX"), "n_walk": photo("Concrete047A", "NormalDX")}
    road = stains(98, 11, 61); cracks = np.abs(noise(2048, [(9, 1), (3, .35)], 62)); road *= 1 - .3 * np.clip(1 - cracks / .035, 0, 1) * (noise(2048, [(90, 1)], 63) > .3)
    T |= {"m_road": np.dstack([road] * 3), "m_walk": np.dstack([stains(112, 14, 64)] * 3), "m_land": stains(122, 18, 65)[..., None] * (1.02, 1, .92)}
    out = {f"{k}.dds": dds(v) for k, v in T.items()}
    for k, c in (("asphalt", (.16, .015, 0)), ("lot", (.3, .2, 0)), ("walk", (.3, .006, .012)), ("grass", (.35, .04, .1)), ("yard", (.3, .05, .07)), ("plaza", (.12, .02, 0)), ("bike", (.1, 0, 0))):
        a = share(1024, *c); out[f"k_{k}.dds"] = dds(a[..., :3], np.maximum(a[..., 3], 1))
    layers = {"asphalt": ("m_road", "d_worn d_fresh d_cement d_soil", "n_asphalt", .25, .03), "lot": ("m_road", "d_worn d_fresh d_cement d_soil", "n_asphalt", .2, .03), "walk": ("m_walk", "d_slabs d_cement d_soil d_green", "n_walk", .08, .02),
              "grass": ("m_land", "d_green d_dry d_soil d_fresh", "n_grass", .02, .01), "yard": ("m_land", "d_cement d_soil d_dry d_green", "n_soil", .04, .01)}
    layers |= {"plaza": ("m_walk", "d_mosaic d_cement d_soil d_green", "n_walk", .1, .02), "bike": ("m_road", "d_red d_red d_cement d_soil", "n_asphalt", .15, .02)}
    layers["grass"] = ("m_land", "d_green d_dry d_soil d_dry", "n_grass", .02, .01)
    mats = {}
    for k, (big, four, rel, shine, fres) in layers.items():
        p = dict(ksAmbient=.26, ksDiffuse=.26, ksSpecular=0, ksSpecularEXP=18, ksAlphaRef=0, ksEmissive=0, multR=.244 if k != "walk" else .25, multG=.278, multB=.189, multA=.21, magicMult=1.5, fresnelC=fres, fresnelEXP=5, fresnelMaxLevel=.35, tarmacSpecularMultiplier=shine, detailNMMult=24)
        mats[k] = ("ksMultilayer_fresnel_nm", p, [("txDiffuse", big), ("txMask", f"k_{k}"), *zip(("txDetailR", "txDetailG", "txDetailB", "txDetailA"), four.split()), ("txDetailNM", rel)])
    return out, mats


def leaves(seed, bloom=None, n=1024):
    """A tree painted with thousands of photographed leaves, clump by clump from the shaded back to the lit front."""
    rng = np.random.default_rng(seed); sheet = np.dstack([photo("LeafSet024", size=1024), photo("LeafSet024", "Opacity", 1024)[..., 0]]).astype("u1"); cut = []
    for r in range(3):
        for c in range(3): cut.append(Image.fromarray(sheet[r * 341:(r + 1) * 341, c * 341:(c + 1) * 341]))
    bark = Image.fromarray(tone(photo("Bark012", size=n), (104, 90, 74)).astype("u1")).convert("RGBA"); from PIL import ImageDraw
    img = Image.new("RGBA", (n, n)); wood = Image.new("L", (n, n)); d = ImageDraw.Draw(wood); u = n / 1024
    clumps = [(512 + np.cos(a) * r * 370, 370 + np.sin(a) * r * 285, rng.uniform(55, 115)) for a, r in zip(rng.uniform(0, 2 * np.pi, 46), np.sqrt(rng.uniform(0, 1, 46)))]
    d.polygon([(497 * u, 560 * u), (525 * u, 560 * u), (534 * u, n), (488 * u, n)], fill=255)
    for x, y, _ in clumps[::2]: d.line([(510 * u, 690 * u), ((x + 510) / 2 * u, (y + 640) / 2 * u), (x * u, y * u)], fill=255, width=int(rng.uniform(7, 16) * u))
    img.paste(bark, mask=wood); tint = np.array(bloom or (1, 1, 1), float); small = {}
    for depth in range(3):
        for x, y, s in sorted(clumps, key=lambda c: -c[1]):
            for _ in range(400):
                a, r = rng.uniform(0, 2 * np.pi), min(abs(rng.normal(0, .62)), 1.7) * s * (1.05 - .2 * depth); px, py = x + np.cos(a) * r, y + np.sin(a) * r * .8 - depth * 9
                light = np.clip(.42 + .2 * depth - .42 * (py - y) / s - .25 * (y - 370) / 285 + rng.uniform(-.2, .2), .2, 1.15); key = (int(rng.integers(9)), int(rng.integers(12)), int(light * 9))
                if key not in small:
                    q = np.asarray(cut[key[0]].resize((int(15 * u), int(15 * u)), Image.LANCZOS).rotate(key[1] * 30, expand=True)).astype(float); g = q[..., :3].mean(2, keepdims=True)
                    q[..., :3] = np.clip((g * tint * 1.1 if bloom else q[..., :3] * (.5, .5, .4)) * (key[2] + .5) / 9, 0, 255); small[key] = Image.fromarray(q.astype("u1"))
                q = small[key]; img.alpha_composite(q, (int(np.clip(px * u - q.width / 2, 0, n - q.width)), int(np.clip(py * u - q.height / 2, 0, n - q.height))))
    a = np.asarray(img).astype(float); solid = a[..., 3] > 100; w = gaussian_filter(solid.astype(float), 6); fill = np.dstack([gaussian_filter(a[..., k] * solid, 6) / np.maximum(w, 1e-3) for k in range(3)])
    return np.where(solid[..., None], a[..., :3], fill), a[..., 3]


def sprays(bloom=None, n=1024):
    """Four bunches of leaves on twigs, the building blocks of the solid trees."""
    rng = np.random.default_rng(41); sheet = np.dstack([photo("LeafSet024", size=1024), photo("LeafSet024", "Opacity", 1024)[..., 0]]).astype("u1"); cut = [Image.fromarray(sheet[r * 341:(r + 1) * 341, c * 341:(c + 1) * 341]).resize((17, 17), Image.LANCZOS) for r in range(3) for c in range(3)]
    img = Image.new("RGBA", (n, n)); from PIL import ImageDraw
    for k in range(4):
        cell = Image.new("RGBA", (512, 512)); d = ImageDraw.Draw(cell)
        for f in np.arange(9) * 2 * np.pi / 9: d.line((256, 256, 256 + np.cos(f) * 170, 256 + np.sin(f) * 170), fill=(84, 72, 56, 255), width=4)
        for layer in range(4):
            for _ in range(700):
                f, r = rng.uniform(0, 2 * np.pi), 0; r = rng.uniform() ** .7 * (160 + 34 * np.sin(3 * f + k) + 28 * np.sin(7 * f + 2 * k)); q = np.asarray(cut[int(rng.integers(9))].rotate(rng.uniform(0, 360), expand=True)).astype(float); lit = .5 + .2 * layer + rng.uniform(-.12, .12)
                c = np.minimum(q[..., :3], (120, 150, 78)); q[..., :3] = np.clip((c.mean(2, keepdims=True) * np.array(bloom) if bloom else c * (.5, .52, .42)) * lit, 0, 255); q = Image.fromarray(q.astype("u1")); cell.alpha_composite(q, (int(np.clip(256 + np.cos(f) * r - q.width / 2, 0, 511 - q.width)), int(np.clip(256 + np.sin(f) * r - q.height / 2, 0, 511 - q.height))))
        img.paste(cell, (k % 2 * 512, k // 2 * 512))
    a = np.asarray(img).astype(float); solid = a[..., 3] > 100; w = gaussian_filter(solid.astype(float), 6); fill = np.dstack([gaussian_filter(a[..., c] * solid, 6) / np.maximum(w, 1e-3) for c in range(3)])
    return np.where(solid[..., None], a[..., :3], fill), a[..., 3]


def frond(n=512):
    """One palm leaf, stem along the middle, leaflets sloping towards the tip."""
    rng = np.random.default_rng(43); from PIL import ImageDraw
    img = Image.new("RGBA", (n * 2, n)); d = ImageDraw.Draw(img); L = 2 * n
    for x in np.arange(30, L - 20, 9):
        w = np.sin(np.clip(x / L, 0, 1) ** .7 * np.pi) ** .6 * n * .46 + 12
        for sg in (1, -1): c = tuple(int(v * rng.uniform(.7, 1.15)) for v in (74, 104, 44)); d.polygon([(x - 5, n / 2), (x + 5, n / 2), (x + w * .75, n / 2 + sg * w)], fill=(*c, 255))
    d.line((0, n / 2, L - 20, n / 2), fill=(126, 128, 72, 255), width=9); a = np.asarray(img).astype(float); a[a[..., 3] == 0, :3] = (74, 104, 44)
    return a[..., :3], a[..., 3]


def facade(png_bytes, seed):
    """Turn a painted sheet into plaster with grain, windows set back into the wall, and glass that reflects."""
    img = Image.open(io.BytesIO(png_bytes)); a = np.asarray(img.convert("RGB"), float); h, w = a.shape[:2]; lum = a.mean(2)
    glass = gaussian_filter(((a[..., 2] - a[..., 0] > 6) & (lum < 125)).astype(float), 1.6) > .5
    if img.mode == "RGBA": glass = np.asarray(img.getchannel("A")) > 80  # pictures of single walls say themselves where the glass is
    p = photo("Plaster007", size=1024).mean(2); q = photo("Plaster007", "Displacement", 1024).mean(2) / 255; tile = lambda v: np.tile(v, (h // 1024 + 1, w // 1024 + 1))[:h, :w]
    p, q = tile(p / p.mean()), tile(q); wall = ~glass
    a = np.where(wall[..., None], a * (.6 + .4 * p)[..., None], a * .8)
    n = relief(gaussian_filter(wall.astype(float), 1.2) * 1.6 + q * wall * 1.2 + gaussian_filter(lum, 1) / 255 * 1.1, 1.6)
    g = gaussian_filter(glass.astype(float), .8); maps = np.dstack([.06 + .9 * g, .12 + .85 * g, .02 + .95 * g]) * 255
    half = lambda v: np.asarray(Image.fromarray(np.clip(v, 0, 255).astype("u1")).resize((w // 2, h // 2), Image.BOX), float) if h > 4096 else v  # relief and shine need less detail than colour
    return dds(a), dds(half(n)), dds(half(maps))


@lru_cache(None)
def solids():
    """Plain photo materials: roof tiles, concrete, metal sheets."""
    P = {"clay": ("RoofingTiles014B", (158, 94, 66), 1), "concrete": ("Concrete042A", (156, 152, 144), 1.5), "slab": ("Concrete042A", (138, 135, 129), 1.6), "shed": ("CorrugatedSteel005", (168, 171, 172), 1.2), "pole": ("Concrete042A", (160, 156, 148), 1), "kerb": ("Concrete047A", (206, 204, 198), 1.3), "bark": ("Bark012", (112, 98, 82), 1)}
    out, mats = {}, {}
    for k, (name, mean, keep) in P.items():
        out[f"s_{k}.dds"], out[f"sn_{k}.dds"] = dds(tone(photo(name), mean, keep)), dds(photo(name, "NormalDX"))
        mats[k] = ("ksPerPixelNM", dict(ksAmbient=.2, ksDiffuse=.19, ksSpecular=.12 if k == "shed" else .04, ksSpecularEXP=20, ksAlphaRef=0, ksEmissive=0, fresnelC=.02, fresnelEXP=5, fresnelMaxLevel=.2 if k == "shed" else .06, nmObjectSpace=0, isAdditive=0, boh=0), [("txDiffuse", f"s_{k}"), ("txNormal", f"sn_{k}")])
    return out, mats


PALM = None  # painted palm, set by mesh.py
TREES = {"tree_a": (21, None), "tree_b": (22, None), "ipe": (23, (1.25, .55, .95))}


def skin(model):
    """Replace the plain materials of a model in place."""
    T = {n: d for _, n, d in model["textures"]}; scale = {}
    for i, m in enumerate(model["materials"]):
        k = m["name"]
        if k in GROUND: (new, mats), scale[i] = ground(), GROUND[k] / SPAN; shader, p, s = mats[k]
        elif k in solids()[1]: new, mats = solids(); shader, p, s = mats[k]
        elif k in ("walls", "towers", "shops") or k.startswith("surveyed"):
            new = dict(zip((f"f_{k}.dds", f"fn_{k}.dds", f"fm_{k}.dds"), facade(T[f"{k}.png"], 5))) | {"flat.dds": dds(np.full((8, 8, 3), 255.0))}
            shader, p, s = "ksPerPixelMultiMap", dict(ksAmbient=.2, ksDiffuse=.19, ksSpecular=.42, ksSpecularEXP=70, ksAlphaRef=0, ksEmissive=0, fresnelC=.05, fresnelEXP=3.2, fresnelMaxLevel=.6, isAdditive=1, useDetail=0, detailUVMultiplier=1, shadowBiasMult=0, nmObjectSpace=0, sunSpecular=0, sunSpecularEXP=0), [("txDiffuse", f"f_{k}"), ("txNormal", f"fn_{k}"), ("txMaps", f"fm_{k}"), ("txDetail", "flat")]
        elif k == "trees":
            sheet = [leaves(*TREES[n]) for n in ("tree_a", "tree_b")]; a = np.asarray(Image.open(io.BytesIO(PALM)).convert("RGBA").resize((1024, 1024), Image.LANCZOS), float); sheet += [(a[..., :3], a[..., 3]), leaves(*TREES["ipe"])]; c, a = (np.vstack([np.hstack([sheet[0][i], sheet[1][i]]), np.hstack([sheet[2][i], sheet[3][i]])]) for i in (0, 1))
            new = {"l_trees.dds": dds(c, a)}; shader, p, s = "ksTree", dict(ksAmbient=.44, ksDiffuse=.16, ksSpecular=0, ksSpecularEXP=5, ksAlphaRef=.5, ksEmissive=0), [("txDiffuse", "l_trees")]
        elif k in TREES:
            new = {f"l_{k}.dds": dds(*leaves(*TREES[k]))}; shader, p, s = "ksTree", dict(ksAmbient=.44, ksDiffuse=.16, ksSpecular=0, ksSpecularEXP=5, ksAlphaRef=.5, ksEmissive=0), [("txDiffuse", f"l_{k}")]
        elif k in ("spray", "bloom", "frond"):
            new = {f"t_{k}.dds": dds(*(frond() if k == "frond" else sprays((1.25, .55, .95) if k == "bloom" else None)))}; shader, p, s = "ksTree", dict(ksAmbient=.44, ksDiffuse=.2, ksSpecular=0, ksSpecularEXP=5, ksAlphaRef=.5, ksEmissive=0), [("txDiffuse", f"t_{k}")]
        else: continue
        T |= {f"{t}.dds": new[f"{t}.dds"] for _, t in s}
        m |= {"shader": shader, "props": [(n, (float(v), float(v) if n == "detailNMMult" else 0.0, float(v) if n == "detailNMMult" else 0.0) + (0.0,) * 7) for n, v in p.items()], "samples": [(n, j, f"{t}.dds") for j, (n, t) in enumerate(s)]}
    for n in model["root"]["children"]:
        if n["type"] == 2 and n["material"] in scale:
            v = np.frombuffer(n["vertices"], "<f4").reshape(-1, 11).copy(); v[:, 6:8] *= scale[n["material"]]; n["vertices"] = v.tobytes()
    used = {t for m in model["materials"] for _, _, t in m["samples"]}; model["textures"] = [(1, n, T[n]) for n in sorted(used)]
    return model


if __name__ == "__main__":
    PHOTOS, src, out = map(Path, sys.argv[1:4]); out.mkdir(parents=True, exist_ok=True)
    for f in src.glob("*.kn5"):
        m = skin(kn5.loads(f.read_bytes())); (out / f.name).write_bytes(kn5.dumps(m)); print(f.name, sum(len(t[2]) for t in m["textures"]) // 10**6, "MB of textures")
