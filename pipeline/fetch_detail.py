"""Everything mapped or seen inside one area, for the places that are modelled in full detail.

OpenStreetMap: every tagged point and line. Mapillary: poles, lamps, crossings, signs and lights its computer vision found in street photos,
with positions (CC BY-SA 4.0). The token is read from TOKEN_FILE and sent only to Mapillary.
Usage: python pipeline/fetch_detail.py D:/ac-sjc/data centro TOKEN_FILE
"""
import json, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import network

def ask(q):
    raw = urllib.request.urlopen(urllib.request.Request("https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "map-research/1.0"}), timeout=120).read(); assert json.loads(raw)["elements"], "empty answer"
    return raw


if __name__ == "__main__":
    out, area = Path(sys.argv[1]), sys.argv[2]; s, w, n, e = network.REGIONS[area]; f = out / f"detail_{area}.json"
    q = f'[out:json][timeout:90][bbox:{s},{w},{n},{e}];(node[~"."~"."];way;relation[type=multipolygon];);out tags geom;'
    osm = json.loads(ask(q))["elements"]; (out / "ponds.json").write_bytes(ask(f"[out:json][timeout:60];relation[natural=water][water=pond]({s},{w},{n},{e});out geom;"))  # "tags geom" above leaves out the members of relations
    token = Path(sys.argv[3]).read_text(encoding="utf-8-sig").strip(); seen = {}

    def cell(b):
        u = "https://graph.mapillary.com/map_features?" + urllib.parse.urlencode({"fields": "id,object_value,geometry,last_seen_at", "limit": 2000, "bbox": ",".join(map(str, b))})
        for _ in range(3):
            try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": "OAuth " + token, "User-Agent": "map-research/1.0"}), timeout=60))["data"]
            except Exception as x: err = type(x).__name__  # never print the request, it holds the token
        raise SystemExit(f"Mapillary: {err}")

    X, Y = np.arange(w, e, .0035), np.arange(s, n, .0032)
    for got in ThreadPoolExecutor(4).map(cell, [(x, y, min(x + .0035, e), min(y + .0032, n)) for x in X for y in Y]):
        for i in got: seen[i["id"]] = (i["object_value"], *i["geometry"]["coordinates"], i["last_seen_at"][:10] if isinstance(i["last_seen_at"], str) else i["last_seen_at"])
    f.write_text(json.dumps({"osm": osm, "seen": list(seen.values())}), encoding="utf8"); print(f"{area}: {len(osm)} mapped elements, {len(seen)} objects seen in photos")
