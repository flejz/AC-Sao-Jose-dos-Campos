"""Draw every texture from scratch, so nothing in the map depends on someone else's images."""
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
    Image.fromarray(a).save(b, "PNG")
    return b.getvalue()


def plain(color, scales, seed, n=512):
    return np.array(color, float)[None, None] + noise(n, scales, seed)[..., None]


def facade(wall, glass, seed, cols=4, rows=4, n=512, wide=0.5, tall=0.5, balcony=False):
    rng = np.random.default_rng(seed)
    img = plain(wall, [(1, 3), (40, 4)], seed, n)
    w, h = n // cols, n // rows
    for r in range(rows):
        img[r * h:r * h + 3] *= 0.86
        for c in range(cols):
            x0, y0 = int((c + (1 - wide) / 2) * w), int((r + 0.22) * h)
            x1, y1 = int(x0 + wide * w), int(y0 + tall * h)
            img[y0 - 3:y1 + 3, x0 - 3:x1 + 3] = np.array(wall) * 0.72
            img[y0:y1, x0:x1] = np.array(glass) * rng.uniform(0.7, 1.35) + np.linspace(18, -12, y1 - y0)[:, None, None]
            img[y0:y1, (x0 + x1) // 2 - 1:(x0 + x1) // 2 + 1] = np.array(wall) * 0.6
            if balcony and c % 2:
                img[y1 - 6:y1 + 14, x0 - 10:x1 + 10] = np.array(wall) * 0.9
    return png(img)


def tree(seed, n=512):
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
    rgb = np.array([62, 88, 38.0])[None, None] + (shade + leaf * 13)[..., None] * np.array([0.8, 1, 0.5])
    rgb[trunk & (alpha == 0)] = [84, 70, 56]
    return png(rgb, np.where(trunk, 255, alpha))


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
        "white.png": png(white), "yellow.png": png(yellow), "metal.png": png(plain((112, 116, 118), [(1, 5)], 9, 128)),
        "tower_a.png": facade((206, 200, 186), (72, 88, 102), 11, balcony=True), "tower_b.png": facade((184, 158, 132), (62, 74, 86), 12, wide=0.6),
        "office.png": facade((120, 132, 142), (66, 92, 116), 13, wide=0.9, tall=0.66), "house_a.png": facade((214, 196, 160), (58, 62, 66), 14, 3, 4, wide=0.34, tall=0.4),
        "house_b.png": facade((176, 190, 188), (58, 62, 66), 15, 3, 4, wide=0.34, tall=0.4), "shed.png": png(plain((176, 178, 176), [(1, 4), (40, 6)], 16) * (0.93 + 0.07 * np.sign(np.sin(x / n * 2 * np.pi * 32)))[..., None]),
        "tree_a.png": tree(21), "tree_b.png": tree(22),
    }
