"""Draw the plain textures from scratch; skin.py replaces most of them with photo surfaces."""
import io

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter


def noise(n, scales, seed):
    rng = np.random.default_rng(seed)
    out = np.zeros((n, n))
    for s, a in scales:
        v = gaussian_filter(rng.standard_normal((n, n)), s, mode="wrap")
        out += a * v / v.std()
    return out


def png(rgb, alpha=None):
    a = np.clip(rgb, 0, 255).astype("u1")
    if alpha is not None:
        a = np.dstack([a, np.clip(alpha, 0, 255).astype("u1")])
    b = io.BytesIO()
    Image.fromarray(a).save(b, "PNG", compress_level=1)
    return b.getvalue()


def plain(color, scales, seed, n=512):
    return np.array(color, float)[None, None] + noise(n, scales, seed)[..., None]


def tree(seed, n=512, tint=(62, 88, 38)):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n] / n
    mask = np.zeros((n, n))
    shade = np.zeros((n, n))
    for _ in range(80):
        a, r = rng.uniform(0, 2 * np.pi), np.sqrt(rng.uniform()) * 0.3
        cx, cy, s = 0.5 + np.cos(a) * r * 1.15, 0.36 + np.sin(a) * r * 0.85, rng.uniform(0.05, 0.12)
        d = 1 - ((x - cx) ** 2 + (y - cy) ** 2) / s ** 2
        shade = np.where(d > np.maximum(mask, 0), rng.uniform(-14, 14) + 30 * (0.5 - cy) - 60 * (y - cy), shade)
        mask = np.maximum(mask, d)
    leaf = noise(n, [(2, 1), (5, 0.8)], seed)
    alpha = np.where((mask > 0.02) & (mask + leaf * 0.28 > 0.3), 255, 0)
    trunk = (np.abs(x - 0.5 - 0.02 * np.sin(y * 9)) < 0.016 + 0.012 * y) & (y > 0.45)
    rgb = np.array(tint, float)[None, None] + (shade + leaf * 13)[..., None] * np.array([0.8, 1, 0.5])
    rgb[trunk & (alpha == 0)] = [84, 70, 56]
    return png(rgb, np.where(trunk, 255, alpha))


def leaves(seed, blooms=(), n=256):
    """Small overlapping leaves, lit from above, with flowers strewn over them if there are colours for some."""
    rng = np.random.default_rng(seed); a = np.zeros((n, n, 3)) + (30, 42, 18); y, x = np.mgrid[-9:10, -9:10]
    for i in range(2600 + 260 * len(blooms)):
        w, r, f = rng.uniform(0, np.pi), rng.uniform(3, 6), i >= 2600; u, v = x * np.cos(w) + y * np.sin(w), -x * np.sin(w) + y * np.cos(w); on = np.hypot(u, v * (1.1 if f else 2)) < r; j, k = np.nonzero(on); c = np.array(blooms[i % len(blooms)] if f else (70, 98, 36), float) * rng.uniform(.8, 1.12) if f else np.array((74, 102, 38)) * rng.uniform(.55, 1.35)
        cy, cx = rng.integers(0, n, 2); a[(cy + y[j, k]) % n, (cx + x[j, k]) % n] = c * (1 - .025 * v[j, k])[:, None]
    return a


def make():
    n = 512
    y, x = np.mgrid[0:n, 0:n]
    asphalt = plain((86, 86, 88), [(0.6, 9), (2, 4), (60, 5)], 1, 1024)
    walk = plain((150, 146, 139), [(0.7, 6), (30, 6)], 2)
    walk[(x % 64 < 2) | (y % 64 < 2)] *= 0.78
    grass = plain((92, 104, 52), [(1, 11), (6, 9), (50, 10)], 3) * np.array([1.0, 1.0, 0.9])
    concrete = plain((158, 155, 148), [(0.8, 5), (25, 7)], 4)
    concrete[y % 256 < 3] *= 0.8
    clay = plain((156, 86, 58), [(1, 8), (20, 9)], 5) * (0.86 + 0.18 * np.sin(x / n * 2 * np.pi * 24))[..., None]
    slab = plain((138, 137, 134), [(1, 6), (30, 10)], 6)
    yard = plain((140, 130, 114), [(1, 9), (8, 9), (60, 12)], 10)
    white, yellow = plain((226, 226, 220), [(1, 8), (12, 7)], 7, 128), plain((214, 164, 44), [(1, 8), (12, 7)], 8, 128)
    return {
        "asphalt.png": png(asphalt), "walk.png": png(walk), "grass.png": png(grass), "concrete.png": png(concrete), "clay.png": png(clay), "slab.png": png(slab), "yard.png": png(yard),
        "sand.png": png(plain((196, 172, 136), [(1, 9), (8, 7), (60, 8)], 19)), "hedge.png": png(leaves(31)), "flowers.png": png(leaves(32, ((196, 44, 60), (214, 92, 150), (232, 226, 222), (150, 60, 140)))),
        "white.png": png(white), "yellow.png": png(yellow), "busline.png": png(plain((38, 112, 190), [(1, 8), (12, 7)], 8, 128)), "metal.png": png(plain((112, 116, 118), [(1, 5)], 9, 128)),
        "shed.png": png(plain((176, 178, 176), [(1, 4), (40, 6)], 16) * (0.93 + 0.07 * np.sign(np.sin(x / n * 2 * np.pi * 32)))[..., None]),
        "lot.png": png(plain((104, 102, 100), [(0.8, 7), (3, 5), (50, 9)], 17)), "water.png": png(plain((62, 76, 62), [(3, 3), (30, 5)], 18)), "pool.png": png(plain((86, 176, 196), [(3, 6), (30, 6)], 18)), "court.png": png(plain((132, 96, 74), [(1, 6), (20, 7)], 19)),
        "tree_a.png": tree(21), "tree_b.png": tree(22),
    }
