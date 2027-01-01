"""Put our own traffic mode together: a folder without a single file of the São Paulo release, so that it can be shared with the map.

Usage: python pipeline/share.py BUILD CARS_DIR BUSES_DIR [SAO_PAULO_RELEASE]      writes BUILD/own
"""
import hashlib, re, shutil, sys
from pathlib import Path

import streets, sounds
from export import VARIANTS


def main(build, cars, buses, other=None):
    track, _, name, _ = VARIANTS[build.name]; here = Path(__file__).parent.parent / "traffic"; out = build / "own/extension/lua/new-modes" / f"{track}_traffic"
    shutil.rmtree(build / "own", ignore_errors=True); (out / "cars").mkdir(parents=True); (out / "sounds").mkdir()
    for f in ("engine.lua", "vehicles.lua", "mode.lua", "settings.ini"): shutil.copy(here / f, out)
    for f in re.findall(r"'(\w+)'", "".join(re.findall(r"(?:files|wheels) = \{([^}]*)\}", (here / "vehicles.lua").read_text(encoding="utf8")))):
        for p in [q for q in (cars / f"{f}.kn5", *(buses / f"{f}{t}.kn5" for t in ("", "_b", "_c"))) if q.exists()]: shutil.copy(p, out / "cars")
    shutil.copy(build / "streets.txt", out)
    (out / "manifest.ini").write_text(f"[ABOUT]\nNAME = {name}: city traffic\nAUTHOR = AC-Sao-Jose-dos-Campos contributors\nVERSION = 0.1\nDESCRIPTION = Everyday traffic on the streets of São José dos Campos.\n\n[RULES]\nBASE_MODE=PRACTICE\nPENALTIES=0\nALLOWED_TRACKS={track}\nALLOW_PHYSICS_ALTERATIONS=1\n\n[TWEAKS]\nHIDE_PITCREW=1\n", encoding="utf8")
    return out


def foreign(folder, release):
    """Files that are also in somebody else's release."""
    h = lambda f: hashlib.sha256(f.read_bytes()).hexdigest(); theirs = {h(f) for f in release.rglob("*") if f.is_file() and f.stat().st_size}; return [f for f in folder.rglob("*") if f.is_file() and h(f) in theirs]


if __name__ == "__main__":
    import pickle, subprocess
    build, cars, buses = map(Path, sys.argv[1:4]); streets.write(pickle.load(open(build / "lanes.pkl", "rb"))["lanes"], build / "streets.txt", streets.zebras(build)); out = main(build, cars, buses)
    subprocess.run([sys.executable, Path(__file__).parent / "sounds.py", out / "sounds"], check=True)
    if len(sys.argv) > 4: bad = foreign(out, Path(sys.argv[4])); assert not bad, f"not ours: {bad}"; print("no file of the São Paulo release in it")
    print(f"{out}: {sum(f.stat().st_size for f in out.rglob('*') if f.is_file()) / 1e6:.0f} MB")
