"""Pack a finished build for other players: tools/release.py AREA VERSION [OUT]

Writes zip files of less than 1.9 GB each (GitHub takes 2), made to be unpacked on top of the game's folder, all of them. Before that it refuses files
that are not ours to share, private things, and a build without traffic. Afterwards it unpacks them into an empty folder and compares every byte."""
import hashlib, os, re, shutil, sys, zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(REPO / "pipeline")); WORK = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")); LIMIT = 1.9e9
OK = re.compile(r"content/tracks/sjc_\w+/.*\.(kn5|ini|png|json|ai|txt|zip|bin|lua)$|extension/lua/new-modes/sjc_\w+_traffic/.*\.(lua|ini|txt|wav|kn5)$")
TEXT = """São José dos Campos (centro) para Assetto Corsa, versão {v}

INSTALAR: abra TODOS os arquivos .zip na pasta do jogo (a que tem acs.exe, por exemplo
C:/Program Files (x86)/Steam/steamapps/common/assettocorsa) e aceite juntar as pastas.
Precisa do Custom Shaders Patch. No Content Manager: pista "São José dos Campos", modo "city traffic".

INSTALL: unpack ALL the .zip files into the folder of the game (the one with acs.exe) and let the folders merge.
Needs the Custom Shaders Patch. In Content Manager pick the track, then the mode "city traffic".

Made from open data: map (c) OpenStreetMap contributors (ODbL). Full credits and licences:
https://github.com/flejz/AC-Sao-Jose-dos-Campos
Shop names and logos belong to their owners. Not affiliated with Kunos Simulazioni or the city.
"""


def digest(f):
    h = hashlib.sha256()
    with open(f, "rb") as s:
        while b := s.read(1 << 22): h.update(b)
    return h.hexdigest()


def look(job):
    """One file: its digest, and the private words in it."""
    f, words = job; b = Path(f).read_bytes(); low = b.lower() if len(b) < 5e7 else b; return hashlib.sha256(b).hexdigest(), [w for w in words if w.encode() in low or w.encode("utf-16-le") in low]


def pack(job):
    name, files, text = job
    with zipfile.ZipFile(name, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        z.writestr("SJC-README.txt", text)
        for f, inside in files: z.write(f, inside)
    return Path(name).stat().st_size


def split(files, size, limit=LIMIT):
    """Largest first, each into the emptiest part; as few parts as hold them unpacked."""
    n = int(sum(size) // limit) + 1
    while True:
        parts, full = [[] for _ in range(n)], [0] * n
        for f, s in sorted(zip(files, size), key=lambda q: -q[1]): i = full.index(min(full)); parts[i].append(f); full[i] += s
        if max(full) < limit: return parts
        n += 1


def main(area, version, out):
    from export import VARIANTS
    build = WORK / "build" / area; track = VARIANTS[area][0]; roots = build / "dist", build / "own"; part = [(roots[0], f"content/tracks/{track}"), (roots[1], f"extension/lua/new-modes/{track}_traffic")]
    files = [(f, f.relative_to(r).as_posix()) for r, p in part for f in sorted((r / p).rglob("*")) if f.is_file()]; names = {n for _, n in files}
    for need in (f"content/tracks/{track}/models.ini", f"extension/lua/new-modes/{track}_traffic/mode.lua", f"extension/lua/new-modes/{track}_traffic/streets.txt"): assert need in names, f"not complete: {need}"
    odd = [n for n in names if not OK.match(n) or "_ref" in n]; assert not odd, f"should not be in it: {odd}"
    words = [os.environ.get("USERNAME", "").lower() or "\0none", "sao_motorista", "sp_transito"] + [t.read_text(encoding="utf-8-sig").strip().lower() for t in WORK.glob("mapillary-token*")]
    with ProcessPoolExecutor(3) as pool: seen = list(pool.map(look, [(str(f), words) for f, _ in files]))
    bad = [n for (_, n), (_, w) in zip(files, seen) if w]; assert not bad, f"private words in {bad}"
    other = {digest(f) for f in (WORK / "ref/sp").rglob("*") if f.is_file() and f.stat().st_size} if (WORK / "ref/sp").is_dir() else set(); same = [n for (_, n), (h, _) in zip(files, seen) if h in other]; assert not same, f"from the São Paulo release: {same}"
    shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True); parts = split(files, [f.stat().st_size for f, _ in files]); jobs = [(str(out / f"sjc-centro-{version}-parte{i}de{len(parts)}.zip"), p, TEXT.format(v=version)) for i, p in enumerate(parts, 1)]
    with ProcessPoolExecutor(3) as pool: sizes = list(pool.map(pack, jobs))
    empty = out / "unpacked"
    for name, *_ in jobs:
        with zipfile.ZipFile(name) as z: z.extractall(empty)
    wrong = [n for (_, n), (h, _) in zip(files, seen) if digest(empty / n) != h]; extra = {f.relative_to(empty).as_posix() for f in empty.rglob("*") if f.is_file()} - names - {"SJC-README.txt"}; assert not wrong and not extra, (wrong, extra); shutil.rmtree(empty)
    print(f"{len(files)} files, unpacked and compared; " + ", ".join(f"{Path(j[0]).name} {s / 1e9:.2f} GB" for j, s in zip(jobs, sizes)))


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        p = split(list("abcdef"), [9, 8, 3, 3, 2, 1], 11); assert sorted(sum(p, [])) == list("abcdef") and len(p) == 3
        assert OK.match("content/tracks/sjc_centro/ai/fast_lane.ai") and not OK.match("content/tracks/sjc_centro/photo.jpg") and not OK.match("extension/lua/new-modes/sjc_centro_livre/cena.lua") and not OK.match("content/driver/sp_sem_motorista.kn5"); print("ok")
    else: main(sys.argv[1], sys.argv[2], Path(sys.argv[3] if len(sys.argv) > 3 else WORK / "release"))
