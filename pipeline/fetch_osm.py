"""Download the OpenStreetMap data the map is built from, with node ids kept so roads connect by topology,
and the buildings missing there from Overture Maps (needs the overturemaps package).

Usage: python pipeline/fetch_osm.py D:/ac-sjc/data
"""
import json, subprocess, sys, time, urllib.parse, urllib.request, zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BBOX = "-23.305,-46.02,-23.105,-45.735"  # south, west, north, east
ROADS = "motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|busway"
QUERIES = {
    "roads": f'(way["highway"~"^({ROADS}|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link)$"]({BBOX});)->.r;.r out body;node(w.r);out body;rel(bw.r)["type"="restriction"];out body;',
    "buildings": f'way["building"]({BBOX});out tags geom;',
    "multi": f'relation["building"]["type"="multipolygon"]({BBOX});out geom;',
    "context": f'(way["natural"~"water|wood|scrub|wetland|grassland"]({BBOX});way["waterway"]({BBOX});way["landuse"]({BBOX});way["leisure"~"park|pitch|garden"]({BBOX});way["railway"="rail"]({BBOX});way["amenity"="fuel"]({BBOX});way["barrier"]({BBOX});node["highway"~"street_lamp|speed_camera|bus_stop"]({BBOX});node["natural"="tree"]({BBOX}););out tags geom;',
    "places": "(" + "".join(f'nwr["name"]["{k}"]({BBOX});' for k in ("shop", "amenity", "tourism", "historic", "leisure", "office", "building", "man_made")) + ");out tags center;",
    "parking": f'(way["amenity"="parking"]["parking"!~"underground|multi-storey|rooftop"]({BBOX}););out tags geom;',
}
HOSTS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]


def fetch(name, query, out):
    path = out / f"osm_{name}.json"
    if path.exists():
        return f"{name}: cached"
    body = urllib.parse.urlencode({"data": f"[out:json][timeout:170];{query}"}).encode()
    error = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(HOSTS[attempt % 2], body, {"User-Agent": "osm-track-builder/1.0"})
            raw = urllib.request.urlopen(req, timeout=180).read()
            data = json.loads(raw)
            if "error" in data.get("remark", "") or not data["elements"]:
                raise RuntimeError(data.get("remark", "empty answer"))
            path.write_bytes(raw)
            return f"{name}: {len(data['elements'])} elements, {len(raw) / 1e6:.1f} MB"
        except Exception as e:  # network errors and busy servers are both worth another host
            error = e
            time.sleep(4 * (attempt + 1))
    raise SystemExit(f"{name}: {error}")


def rings(out):
    """Buildings mapped as several outlines, one element per outline like the plain ones. The first keeps the number of the relation, the next get two digits more.
    ponytail: courtyards are roofed over; cut them out when one can be seen from a street."""
    from shapely import LineString, get_parts, polygonize, union_all
    plain = {e["id"] for e in json.loads((out / "osm_buildings.json").read_text(encoding="utf8"))["elements"]}; found = []
    for e in json.loads((out / "osm_multi.json").read_text(encoding="utf8"))["elements"]:
        L = [LineString([(q["lon"], q["lat"]) for q in m["geometry"]]) for m in e["members"] if m["role"] != "inner" and m["ref"] not in plain and len(m.get("geometry", [])) > 1]
        for n, P in enumerate(sorted(get_parts(union_all(list(polygonize([union_all(L)]).geoms))), key=lambda p: -p.area) if L else []):  # outlines that touch are one building
             found.append({"type": "way", "id": e["id"] * 100 + n if n else e["id"], "tags": {k: v for k, v in e["tags"].items() if k != "type"}, "geometry": [{"lon": x, "lat": y} for x, y in P.exterior.coords]})
    assert len({e["id"] for e in found} | plain) == len(found) + len(plain); (out / "osm_rings.json").write_text(json.dumps({"elements": found}), encoding="utf8"); return f"rings: {len(found)}"


def more_buildings(out):
    """Footprints traced from satellite images (Google, Microsoft) where OpenStreetMap has none, written like the OSM ones."""
    path, raw = out / "more_buildings.json", out / "overture.geojsonseq"
    if path.exists():
        return "more buildings: cached"
    s, w, n, e = BBOX.split(",")
    subprocess.run([sys.executable, "-m", "overturemaps", "download", f"--bbox={w},{s},{e},{n}", "-f", "geojsonseq", "--type=building", "-o", str(raw)], check=True, capture_output=True)
    found = []
    for line in raw.open(encoding="utf8"):
        f = json.loads(line.strip("\x1e \n")); q, g = f["properties"], f["geometry"]
        if q["sources"][0]["dataset"] == "OpenStreetMap" or g["type"] != "Polygon":
            continue
        tags = {"building": "yes", **({"height": str(q["height"])} if q.get("height") else {})}
        found.append({"id": zlib.crc32((f.get("id") or q["id"]).encode()), "tags": tags, "geometry": [{"lon": x, "lat": y} for x, y in g["coordinates"][0]]})
    assert found, "no buildings in the download"
    path.write_text(json.dumps({"elements": found}), encoding="utf8"); raw.unlink()
    return f"more buildings: {len(found)}"


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(2) as pool:
        for line in pool.map(lambda kv: fetch(*kv, out), QUERIES.items()):
            print(line)
    print(rings(out)); print(more_buildings(out))
