"""What we know about single streets and buildings from looking at photos. It wins over the map data.

survey/AREA/streets.json    {"OSM way id": {"lanes": "3", "_photo": "...", "_note": "..."}}
survey/AREA/buildings.json  {"building id": {"building:levels": "2", "building:colour": "#c8b090", "_photo": "..."}}
Values are OpenStreetMap tags; null removes a tag. Keys that start with _ say where the fact comes from and are not used.

Run directly to check the files and list what is still unknown: python pipeline/survey.py BUILD_DIR
"""
import json, pickle, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "survey"


def facts(kind):
    out = {}
    for f in sorted(HERE.glob(f"*/{kind}.json")):
        for k, v in json.loads(f.read_text(encoding="utf8")).items():
            assert k not in out, f"{k} is surveyed twice"
            assert v.get("_photo") or v.get("_note"), f"{f.parent.name}/{kind} {k}: say where this comes from"
            out[k] = v
    return out


def things(kind):
    """Single objects placed by hand from photos: boxes (keep clear), boards (over the street), bridges (by street name: girder for a red one set back under the slab; stone for its material; piers "flared" for heads as wide as the deck; rail "bars" to see through or "painted" green; boards with the name, each with the heading of who reads it), kiosks, shelters, verges (grass along the kerb), rails, planters, monuments, flagpoles, cuts (a road dug in below the land, as x, z, depth), walls (what closes a plot towards the street, which the map lacks: line, kind solid, bars or mesh, high, colour, and low for a wall at its foot), vaults (round roofs: box, eaves, crown, colour, posts for an open one), tanks (water towers: x, z, r, high, sign), gone (buildings that no longer stand, by id), canopies (of fuel stations the map lacks or draws as one house with the shop: outline and a brand of stations.py). survey/AREA/things.json."""
    out = [q for f in sorted(HERE.glob("*/things.json")) for q in json.loads(f.read_text(encoding="utf8")).get(kind, [])]
    assert all(q.get("_photo") or q.get("_note") for q in out), f"{kind}: say where each one comes from"; return out


def apply(tags, fact):
    new = {**tags, **{k: v for k, v in (fact or {}).items() if k[0] != "_"}}
    return {k: v for k, v in new.items() if v is not None}


if __name__ == "__main__":
    assert apply({"lanes": "2", "oneway": "yes"}, {"lanes": "3", "oneway": None, "_photo": "1"}) == {"lanes": "3"}
    net = pickle.load(open(Path(sys.argv[1]) / "heights.pkl", "rb")); known = facts("streets"); facts("buildings"); km, done = Counter(), Counter()
    ids = {str(w["id"]) for w in net["ways"]}; print("surveyed streets that are not in this build:", sorted(set(known) - ids))
    for c in net["chains"]:
        d = ((c["xz"][1:] - c["xz"][:-1]) ** 2).sum(1) ** .5
        for i, (w, _) in enumerate(c["owner"]):
            q = net["ways"][w]; n = q["road"]["name"] or q["road"]["kind"]; s = d[c["seg"] == i].sum(); km[n] += s; done[n] += s * (str(q["id"]) in known)
    print(f"streets surveyed: {sum(done.values()) / 1000:.1f} of {sum(km.values()) / 1000:.1f} km"); print("longest not surveyed:", [(n, round(s - done[n])) for n, s in sorted(km.items(), key=lambda e: done[e[0]] - e[1])[:15]])
