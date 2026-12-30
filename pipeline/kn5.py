"""Read and write Assetto Corsa KN5 models (version 5 and 6).

A model is a dict: version, extra, textures [(active, name, bytes)], materials [dict], root node.
Self-check: python pipeline/kn5.py file.kn5 ...   (parses, rewrites, compares byte for byte)
"""
import struct, sys
from pathlib import Path

VERTEX = 44  # position 3f, normal 3f, uv 2f, tangent 3f


class _Reader:
    def __init__(self, data):
        self.b, self.p = data, 0

    def take(self, n):
        if self.p + n > len(self.b):
            raise ValueError("truncated kn5")
        self.p += n
        return self.b[self.p - n:self.p]

    def get(self, fmt):
        v = struct.unpack("<" + fmt, self.take(struct.calcsize("<" + fmt)))
        return v[0] if len(v) == 1 else v

    def text(self):
        return self.take(self.get("i")).decode("utf8")


def _text(s):
    raw = s.encode("utf8")
    return struct.pack("<i", len(raw)) + raw


def loads(data):
    r = _Reader(data)
    if r.take(6) != b"sc6969":
        raise ValueError("not a kn5 file")
    m = {"version": r.get("i")}
    m["extra"] = r.get("i") if m["version"] > 5 else None
    m["textures"] = [(r.get("i"), r.text(), r.take(r.get("i"))) for _ in range(r.get("i"))]
    m["materials"] = []
    for _ in range(r.get("i")):
        mat = {"name": r.text(), "shader": r.text(), "blend": r.get("B"), "alpha_test": r.get("B"), "depth": r.get("i")}
        mat["props"] = [(r.text(), r.get("10f")) for _ in range(r.get("i"))]
        mat["samples"] = [(r.text(), r.get("i"), r.text()) for _ in range(r.get("i"))]
        m["materials"].append(mat)
    m["root"] = _node(r)
    if r.p != len(data):
        raise ValueError(f"{len(data) - r.p} bytes left over")
    return m


def _node(r):
    n = {"type": r.get("i"), "name": r.text()}
    kids = r.get("i")
    n["active"] = r.get("B")
    if n["type"] == 1:
        n["matrix"] = r.get("16f")
    elif n["type"] == 2:
        n["flags"] = r.get("3B")  # cast shadows, visible, transparent
        n["vertices"] = r.take(r.get("i") * VERTEX)
        n["indices"] = r.take(r.get("i") * 2)
        # material, layer, lod in, lod out, bounding sphere centre and radius, renderable
        n["material"], n["layer"], n["lod_in"], n["lod_out"] = r.get("iiff")
        n["sphere"], n["renderable"] = r.get("4f"), r.get("B")
    else:
        raise ValueError(f"node type {n['type']} not supported")
    n["children"] = [_node(r) for _ in range(kids)]
    return n


def dumps(m):
    out = [b"sc6969", struct.pack("<i", m["version"])]
    if m["version"] > 5:
        out.append(struct.pack("<i", m["extra"] or 0))
    out.append(struct.pack("<i", len(m["textures"])))
    for active, name, data in m["textures"]:
        out += [struct.pack("<i", active), _text(name), struct.pack("<i", len(data)), data]
    out.append(struct.pack("<i", len(m["materials"])))
    for mat in m["materials"]:
        out += [_text(mat["name"]), _text(mat["shader"]), struct.pack("<BBi", mat["blend"], mat["alpha_test"], mat["depth"]), struct.pack("<i", len(mat["props"]))]
        out += [_text(k) + struct.pack("<10f", *v) for k, v in mat["props"]]
        out.append(struct.pack("<i", len(mat["samples"])))
        out += [_text(k) + struct.pack("<i", slot) + _text(tex) for k, slot, tex in mat["samples"]]
    _write(m["root"], out)
    return b"".join(out)


def _write(n, out):
    out += [struct.pack("<i", n["type"]), _text(n["name"]), struct.pack("<iB", len(n["children"]), n["active"])]
    if n["type"] == 1:
        out.append(struct.pack("<16f", *n["matrix"]))
    else:
        out += [struct.pack("<3Bi", *n["flags"], len(n["vertices"]) // VERTEX), n["vertices"], struct.pack("<i", len(n["indices"]) // 2), n["indices"]]
        out.append(struct.pack("<iiff4fB", n["material"], n["layer"], n["lod_in"], n["lod_out"], *n["sphere"], n["renderable"]))
    for c in n["children"]:
        _write(c, out)


if __name__ == "__main__":
    for f in sys.argv[1:]:
        raw = Path(f).read_bytes()
        assert dumps(loads(raw)) == raw, f
        print("ok", f)
