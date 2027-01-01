"""What is still missing to build the map on this computer, and the command that gets it: python tools/doctor.py"""
import importlib.metadata as meta, os, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent; WORK = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")); GAME = Path(os.environ.get("SJC_GAME", "D:/SteamLibrary/steamapps/common/assettocorsa"))
blender = os.environ.get("SJC_BLENDER") or re.search(r"SJC_BLENDER:-([^}]+)", (ROOT / "tools/env.sh").read_text(encoding="utf8"))[1]; blender = re.sub(r"^/(\w)/", r"\1:/", blender); py = f"{WORK.as_posix()}/venv/Scripts/python.exe"; D = f"{WORK.as_posix()}/data"
wrong = []
for line in (ROOT / "requirements.txt").read_text().split():
    name, version = line.split("==")
    try: have = meta.version(name)
    except meta.PackageNotFoundError: have = None
    if have != version: wrong.append(f"{name} {version}" + (f" (here: {have})" if have else ""))
NEED = [  # what, is it there, how to get it
    ("Python of the project", Path(py).exists(), f"python -m venv {WORK.as_posix()}/venv"),
    ("Python packages" + (": " + ", ".join(wrong) if wrong else ""), not wrong, f"{py} -m pip install -r requirements.txt   (then run this check with {py})"),
    ("Blender", Path(blender).exists(), "install it from blender.org and set SJC_BLENDER to its blender.exe"),
    ("Sculta, for landmarks with depth", bool(shutil.which("sculta")), "https://github.com/wrong-nebula/sculta"),
    ("streets and buildings", all((WORK / "data" / f"osm_{n}.json").exists() for n in ("roads", "buildings", "context", "places", "parking")) and (WORK / "data/more_buildings.json").exists(), f"{py} pipeline/fetch_osm.py {D}"),
    ("building heights", (WORK / "data/building_heights.json").exists(), f"{py} pipeline/fetch_heights.py {D}"),
    ("tree heights", (WORK / "data/canopy_height.tif").exists(), f"{py} pipeline/fetch_canopy.py {D}"),
    ("objects seen in street photos", (WORK / "data/detail_centro.json").exists(), f"{py} pipeline/fetch_detail.py {D} centro TOKEN_FILE   (free token: mapillary.com/dashboard/developers; keep it out of the repository)"),
    ("tree models", any((WORK / "trees").glob("*.zip")), f"{py} pipeline/trees.py forge {WORK.as_posix()} \"{blender}\""),
    ("bus models", (WORK / "buses/show/sjc_azul.kn5").exists(), f"{py} pipeline/buses.py {WORK.as_posix()}/buses"),
    ("car models", (WORK / "cars/hatch_white.kn5").exists(), f"{py} -X utf8 pipeline/cars.py {WORK.as_posix()}/cars"),
    ("Assetto Corsa", (GAME / "acs.exe").exists(), "set SJC_GAME to its folder"),
    ("Custom Shaders Patch", (GAME / "dwrite.dll").exists(), "install it with Content Manager"),
]
for what, there, how in NEED: print(("ok       " if there else "MISSING  ") + what + ("" if there else f"\n         {how}"))
sys.exit(not all(t for _, t, _ in NEED))
