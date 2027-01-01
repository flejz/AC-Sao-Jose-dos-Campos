"""Height of the trees in the centre, 1 m squares: Meta and World Resources Institute, Global Canopy Height (CC BY 4.0).

Usage: python pipeline/fetch_canopy.py D:/ac-sjc/data
"""
import json, os, sys, urllib.request
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

SOURCE = "https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float"; BOX = (-45.917, -23.218, -45.862, -23.155)  # west, south, east, north


if __name__ == "__main__":
    out = Path(sys.argv[1]) / "canopy_height.tif"; lon, lat = (BOX[0] + BOX[2]) / 2, (BOX[1] + BOX[3]) / 2; os.environ["GDAL_DISABLE_READDIR_ON_OPEN"] = "EMPTY_DIR"
    if out.exists(): sys.exit("canopy: cached")
    tiles = json.load(urllib.request.urlopen(urllib.request.Request(f"{SOURCE}/tiles.geojson", headers={"User-Agent": "map-research/1.0"}), timeout=120))["features"]
    for t in tiles:
        r = np.array(t["geometry"]["coordinates"][0])
        if r[:, 0].min() <= lon <= r[:, 0].max() and r[:, 1].min() <= lat <= r[:, 1].max(): break
    else: sys.exit("no tile covers the centre")
    with rasterio.open(f"/vsicurl/{SOURCE}/chm/{t['properties']['tile']}.tif") as d:
        w = from_bounds(*transform_bounds("EPSG:4326", d.crs, *BOX), d.transform).round_offsets().round_lengths(); a = d.read(1, window=w)
        with rasterio.open(out, "w", driver="GTiff", height=a.shape[0], width=a.shape[1], count=1, dtype=a.dtype, crs=d.crs, transform=d.window_transform(w), compress="deflate") as o: o.write(a, 1)
    print(f"canopy: {a.shape[1]} x {a.shape[0]} m, {(a > 3).mean():.0%} under trees")
