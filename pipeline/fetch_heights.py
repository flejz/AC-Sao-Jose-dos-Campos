"""Height above ground of every building footprint, from Google Open Buildings 2.5D Temporal (2023; CC BY 4.0 / ODbL).

Usage: python pipeline/fetch_heights.py D:/ac-sjc/data
Writes building_heights.json: footprint id -> height in metres (90th percentile of the raster inside the footprint).
"""
import json, os, sys, urllib.parse, urllib.request
from pathlib import Path

import numpy as np
import rasterio
import s2sphere as s2
from rasterio.features import rasterize
from rasterio.warp import transform, transform_bounds
from rasterio.windows import from_bounds

BOX = (-46.0, -23.32, -45.75, -23.10)
HOST, BUCKET = "https://storage.googleapis.com/", "open-buildings-temporal-data"


def get(url):
    return json.load(urllib.request.urlopen(url, timeout=60))


def tiles():
    """URLs and projection of the 2023 rasters that touch BOX."""
    w, s, e, n = BOX
    cover = s2.RegionCoverer(); cover.min_level = cover.max_level = 2
    for cell in cover.get_covering(s2.LatLngRect(s2.LatLng.from_degrees(s, w), s2.LatLng.from_degrees(n, e))):
        listing = get(f"{HOST}storage/v1/b/{BUCKET}/o?maxResults=1000&prefix=" + urllib.parse.quote(f"v1/manifests/{cell.to_token()}_", safe=""))
        for name in (i["name"] for i in listing.get("items", []) if "_2023_" in i["name"]):
            manifest = get(f"{HOST}{BUCKET}/" + urllib.parse.quote(name))
            for group in manifest["tilesets"]:
                b = transform_bounds("EPSG:4326", group["crs"], *BOX)
                for src in group["sources"]:
                    a, d = src["affineTransform"], src["dimensions"]
                    x, y = sorted((a["translateX"], a["translateX"] + a["scaleX"] * d["width"])), sorted((a["translateY"], a["translateY"] + a["scaleY"] * d["height"]))
                    if x[0] < b[2] and x[1] > b[0] and y[0] < b[3] and y[1] > b[1]:
                        yield manifest["uriPrefix"].replace("gs://", HOST) + src["uris"][0]


def main(data):
    os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIPLEX="YES", GDAL_NUM_THREADS="4")
    rings = []
    for f in ("osm_buildings.json", "osm_rings.json", "more_buildings.json"):
        rings += [(e["id"], [(q["lon"], q["lat"]) for q in e["geometry"]]) for e in json.loads((data / f).read_text(encoding="utf8"))["elements"] if len(e.get("geometry") or ()) > 3]
    ids = [i for i, _ in rings]; at = np.cumsum([0] + [len(r) for _, r in rings]); P = np.array([q for _, r in rings for q in r])
    out = {}
    for url in tiles():
        with rasterio.open(url) as src:
            x, y = map(np.array, transform("EPSG:4326", src.crs, P[:, 0], P[:, 1]))
            b = transform_bounds("EPSG:4326", src.crs, *BOX)
            lo, hi = (max(b[0], src.bounds.left), max(b[1], src.bounds.bottom)), (min(b[2], src.bounds.right), min(b[3], src.bounds.top))
            window = from_bounds(*lo, *hi, src.transform).round_offsets().round_lengths()
            if window.width < 2 or window.height < 2:
                continue
            names = [d or "" for d in src.descriptions]
            band = names.index("building_height") + 1 if "building_height" in names else 2
            h = src.read(band, window=window); T = src.window_transform(window)
            shapes = [({"type": "Polygon", "coordinates": [list(zip(x[a:c], y[a:c]))]}, k + 1) for k, (a, c) in enumerate(zip(at, at[1:])) if lo[0] < x[a] < hi[0] and lo[1] < y[a] < hi[1]]
            print(url.rsplit("/", 1)[1], names, h.shape, len(shapes), flush=True)
            if not shapes:
                continue
            which = rasterize(shapes, h.shape, transform=T, dtype="int32").ravel(); keep = np.flatnonzero(which)
            keep = keep[np.lexsort((h.ravel()[keep], which[keep]))]; w, v = which[keep], h.ravel()[keep]
            first = np.flatnonzero(np.r_[True, w[1:] != w[:-1]]); count = np.diff(np.r_[first, len(w)])
            for k, q in zip(w[first], v[first + (count * .9).astype(int)]):
                if np.isfinite(q) and q > 0:
                    out[str(ids[k - 1])] = round(max(float(q), out.get(str(ids[k - 1]), 0)), 1)
    (data / "building_heights.json").write_text(json.dumps(out))
    print(len(out), "of", len(ids), "buildings")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
