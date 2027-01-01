"""Helper of game.sh. "lua" writes the camera script for a list of views; "sheet" puts each game picture next to the real photo."""
import json, math, os, pickle, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageStat

do, book, out = sys.argv[1], json.loads(Path(sys.argv[2]).read_text()), sys.argv[3]
if do in ("lua", "cams"):
    sys.path.insert(0, str(Path(__file__).parent.parent / "pipeline"))
    ch = pickle.load(open(sys.argv[4], "rb"))["chains"]
    P = np.vstack([np.c_[c["xz"], c["y"]] for c in ch]); D = np.vstack([np.gradient(c["xz"], axis=0) for c in ch]); D /= np.maximum(np.hypot(*D.T), 1e-9)[:, None]
    if any("photo" not in b for b in book): import surface; net = pickle.load(open(sys.argv[4], "rb")); surface.settle(net); G = surface.Ground(net)
    for b in book:
        if "photo" not in b: b["y"] = round(float(G([b["x"]], [b["z"]])[0]) + b.get("up", 1.7), 2); continue  # chosen by hand: stay exactly there
        d = np.hypot(P[:, 0] - b["x"], P[:, 1] - b["z"]); a = math.radians(b["heading"])
        d = d + 40 * (np.abs(D @ (math.sin(a), -math.cos(a))) < .85); k = d.argmin()  # positions of photos are up to 15 m off: stand on the street that runs the way the camera looks
        assert d[k] < 25, f"no road near {b}"; off = (b["x"] - P[k, 0]) * -D[k, 1] + (b["z"] - P[k, 1]) * D[k, 0]; keep = max(-3, min(3, off)) - off
        b["x"], b["z"] = round(b["x"] - D[k, 1] * keep, 2), round(b["z"] + D[k, 0] * keep, 2); b["y"] = round(float(P[k, 2]) + b.get("up", 1.5), 2)
    if do == "cams":
        for b in book: a = math.radians(b["heading"]); print(f"{b['x']},{b['y']},{b['z']},{math.sin(a):.4f},{-math.cos(a):.4f},{math.degrees(math.atan(b.get('pitch', 0))):.1f},{b['fov']}")
        sys.exit()
    v = "{" + ",".join("{" + ",".join(f"{k}={b[k]}" for k in ("x", "z", "y", "heading", "fov", "pitch") if k in b) + "}" for b in book) + "}"
    print((Path(__file__).parent / "probe.lua").read_text(encoding="utf8").replace("dofile_views", v).replace("out_folder", json.dumps(out)))
else:
    photos = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")) / "photos"; w, h = 940, 529
    for s in range(0, len(book), 4):
        S = Image.new("RGB", (2 * w + 4, 4 * (h + 4))); d = ImageDraw.Draw(S)
        for r, b in enumerate(book[s:s + 4]):
            for c, f in enumerate((photos / f"{b.get('photo')}.jpg", next((q for q in (Path(out) / f"{s + r + 1}.jpg", Path(out) / f"r{s + r}.png") if q.exists()), Path(out) / "none"))):
                if not f.exists(): print("no picture", f); continue
                m = Image.open(f).convert("RGB").resize((w, h)); S.paste(m, (c * (w + 4), r * (h + 4))); light = ImageStat.Stat(m.crop((0, h // 2, w, h)).convert("L")).mean[0]
                d.text((c * (w + 4) + 6, r * (h + 4) + 5), f"{'game' if c else 'real'} {s + r + 1}   ground light {light:.0f}", fill="yellow", stroke_width=2, stroke_fill="black")
        f = Path(out) / f"sheet{s // 4 + 1}.jpg"; S.save(f, quality=88); print(f)
