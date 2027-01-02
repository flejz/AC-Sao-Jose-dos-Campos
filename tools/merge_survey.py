"""Check survey files written from façade sheets and add them to survey/AREA/buildings.json: tools/merge_survey.py AREA [check] FILE...  With "check" nothing is written."""
import collections, json, os, re, sys
from pathlib import Path

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import detail, landmarks
book = Path(__file__).resolve().parent.parent / "survey" / sys.argv[1] / "buildings.json"; S = json.loads(book.read_text(encoding="utf8")); mine = set(); new, bad, had = 0, [], []; KEYS = {"facade:bare", "building:levels", "facade", "building:colour", "facade:trim", "sign", "sign:back", "sign:colour", "shop:front", "awning", "wall", "wall:kind", "_photo", "_note"}
check = "check" in sys.argv
for g in [a for a in sys.argv[2:] if a != "check"]:
    if any("walls" in t for t in json.loads(Path(g).read_text(encoding="utf8")).values()): sys.exit(f"{g} holds drawn walls: tools/street_draw.py draw and merge are for those; this tool takes facts")
    for i, t in json.loads(Path(g).read_text(encoding="utf8")).items():
        t = {k: str(v) for k, v in t.items() if v not in (None, "")}; colours = [v for k, v in t.items() if k in ("building:colour", "facade:trim", "sign:back", "sign:colour", "awning", "wall")]
        levels = t.get("building:levels", "")
        why = [w for w, wrong in (("a photo that was never fetched: " + t.get("_photo", ""), t.get("_photo") and not (Path(os.environ.get("SJC_WORK", "D:/ac-sjc")) / "photos" / f"{t['_photo']}.jpg").exists()), ("unknown keys " + ", ".join(sorted(set(t) - KEYS)), set(t) - KEYS), ("facade", t.get("facade") not in ("panel", "windows", "bands", "grid", "glass", "blank")), ("shop:front", t.get("shop:front") not in ("glass", "shutter", "open", "none")), ("building:colour", "building:colour" not in t), ("a colour is not #rrggbb", not all(re.fullmatch("#[0-9a-fA-F]{6}", c) for c in colours)), ("wall:kind", t.get("wall:kind", "wall") not in ("wall", "railing", "hedge")), ("_photo", not t.get("_photo")), ("building:levels", not levels.isdigit() or not 0 < int(levels) < 46), ("telephone number in the sign", re.search(r"\d{4,}[- ]?\d{4}", t.get("sign", "")))) if wrong]
        if why: bad.append(f"{Path(g).name} {i}: missing or wrong: {'; '.join(why)}")
        elif int(i) in landmarks.WHAT or i in S: had.append(i)
        else: S[i] = t; new += 1; mine.add(i)
        if not why and t["facade"] == "blank" and levels.isdigit() and int(levels) > 4: print(f"LOOK AGAIN: {i} has {levels} storeys and a blank wall; towers have windows or bands")
traced = {str(i): p.mean(0) for i, _, _, p in detail.traced(os.environ.get("SJC_WORK", "D:/ac-sjc") + "/data")}
for i in S.keys() & traced: S[i]["_at"] = [round(float(c), 1) for c in traced[i]]  # its number can change with a later download, its place does not
place = {**{str(i): p.mean(0) for i, k, _, p in detail.load(os.environ.get("SJC_WORK", "D:/ac-sjc") + "/data", sys.argv[1])["osm"] if k == "way"}, **traced}; fronts = book.with_name("fronts.json"); F = json.loads(fronts.read_text(encoding="utf8")) if fronts.exists() else {}; bare = lambda s: re.sub(r"\W", "", s).lower(); seen = collections.defaultdict(list)
for i, words in [*((i, {t["sign"]}) for i, t in S.items() if t.get("sign") and i not in F), *((i, {k["t"] for w in f["walls"] for k in w["items"] + w.get("standing", []) if k.get("t")}) for i, f in F.items())]: [seen[bare(s)].append(i) for s in words if i in place]
for i, t in S.items():  # the same name on two houses side by side is nearly always one shop given to the wrong neighbour as well
    if i in mine and t.get("sign") and i not in F and i in place: [print(f"LOOK AGAIN: {t['sign']} is on {i} and on {k}, {np.hypot(*(place[i] - place[k])):.0f} m away") for k in sorted(set(seen[bare(t["sign"])])) if k != i and np.hypot(*(place[i] - place[k])) < 60]
check or book.write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf8", newline="\n"); print(f"{new} {'would be ' if check else ''}added, {len(had)} already there or modelled {' '.join(had[:12])}, {len(bad)} refused", *bad[:6], sep="\n  "); print(len(S), "surveyed in all; façades", dict(collections.Counter(t.get("facade") for t in S.values())))
