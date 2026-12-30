"""Draw our lanes over the state's 2023-24 aerial photo to check positions and lane counts. For checking only: the photo is not used in the map.

Usage: python pipeline/overlay.py BUILD_DIR x z size_m out.jpg
"""
import io, pickle, sys, urllib.request
import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
import network
URL = "https://www.idesp.sp.gov.br/geoimage/idesp_raster/ORTOFOTOS_SP_2023_2024/ows?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&LAYERS=ORTOFOTOS_SP_2023_2024&STYLES=&FORMAT=image/jpeg&SRS=EPSG:31983&BBOX={},{},{},{}&WIDTH={}&HEIGHT={}"
b, x, z, size, out = sys.argv[1], *map(float, sys.argv[2:5]), sys.argv[5]
T = Transformer.from_crs(network._TM.target_crs, "EPSG:31983", always_xy=True)
e, n = T.transform(x, -z); px = int(min(size * 4, 2400)); h = size / 2
img = Image.open(io.BytesIO(urllib.request.urlopen(URL.format(e - h, n - h, e + h, n + h, px, px), timeout=90).read())).convert("RGB")
d = ImageDraw.Draw(img)
for l in pickle.load(open(f"{b}/lanes.pkl", "rb"))["lanes"]:
    E, N = T.transform(l["p"][:, 0], -l["p"][:, 1])
    d.line(list(zip((E - e + h) * px / size, (n + h - N) * px / size)), fill=(255, 150, 0) if l["connector"] else (0, 255, 255), width=2)
img.resize((1000, 1000)).save(out)
