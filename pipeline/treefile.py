"""Read the tree files and tree lists of the Custom Shaders Patch. Only needs numpy, so that Blender can use it too."""
import struct, zipfile

import numpy as np

POINT = np.dtype([("p", "<f4", 3), ("n", "<f4", 3), ("uv", "<f4", 2), ("t", "u1", 3), ("part", "u1"), ("uv2", "<f2", 2), ("ao", "u1", 4)])


def load(path):
    """Read a tree file back: height, width, [(picture, points, triangles)] per level, and the pictures. Reads files of other makers too."""
    with zipfile.ZipFile(path) as z:
        ini = {l.split("=")[0].strip() + str(k if l.startswith(("MODEL", "DIST")) else ""): l.split("=")[1].strip() for k, s in enumerate(z.read("tree.ini").decode().split("[")) for l in s.splitlines() if "=" in l}; lods = []
        for m in (v for k, v in ini.items() if k.startswith("MODEL")):
            d = z.read(m); _, fixed, n = struct.unpack_from("<IBI", d); o, names, parts = 9, [], []
            for _ in range(n):
                o += 4; l, o = (struct.unpack_from("<I", d, o)[0], o + 4) if fixed and d[o + 1:o + 4] == b"\0\0\0" else (d[o], o + 1); names.append(d[o:o + l].decode()); o += l
            while o < len(d):
                a, b, c = struct.unpack_from("<3i", d, o)
                if a == -1: o += 8 + b; continue
                o += 12; tri = np.frombuffer(d, "<u2", c, o).reshape(-1, 3); o += 2 * c; k, = struct.unpack_from("<i", d, o); parts.append((names[a], np.frombuffer(d, POINT, k, o + 4), tri)); o += 4 + 44 * k
            if o != len(d): raise SystemExit(f"{path}: {m} does not end where it should")
            lods.append(parts)
        return float(ini["HEIGHT"]), float(ini["WIDTH"]), lods, {n: z.read(n) for n in z.namelist() if n.endswith((".dds", ".png"))}


def rows(path):
    """Trees of a list: file name, x, y, z, turn in degrees, size and width factor."""
    for l in open(path, encoding="utf8"):
        if not l.startswith("tree:"): continue
        name, pos, *more = l[5:].split(";"); more = dict(x.strip().split("=") for x in more)
        yield name.strip(), *map(float, pos.replace("pos=", "").split(",")), *(float(more.get(k, d)) for k, d in (("angle", 0), ("size", 1), ("width", 1)))
