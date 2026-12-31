"""Solid parts modelled with Sculta (https://github.com/wrong-nebula/sculta, MIT), as triangles per material. Needs the `sculta` program on the PATH.

Scripts are Z-up in metres. The material names are the colours of landmarks.COLOURS, so parts need no textures of their own.
"""
import hashlib, json, struct, subprocess, tempfile
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

KEEP = Path(tempfile.gettempdir()) / "sjc-sculta"


def solid(script):
    """{material: (points, normals, triangles)} with x along, y away from the viewer, z up."""
    KEEP.mkdir(exist_ok=True); f = KEEP / (hashlib.md5(script.encode()).hexdigest() + ".glb")
    if not f.exists():
        s = f.with_suffix(".sculta"); s.write_text(script, encoding="utf8"); r = subprocess.run(["sculta", "eval", "--scene", "--out", str(f), str(s)], capture_output=True, text=True, timeout=120)
        if r.returncode or not f.exists(): raise SystemExit(f"sculta: {(r.stdout + r.stderr)[-900:]}\n{s}")
    raw = f.read_bytes(); n = struct.unpack("<I", raw[12:16])[0]; g = json.loads(raw[20:20 + n]); data = raw[28 + n:]; parts = {}

    def read(i):
        a = g["accessors"][i]; v = g["bufferViews"][a["bufferView"]]; k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]; t = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "<u1"}[a["componentType"]]
        assert v.get("byteStride", np.dtype(t).itemsize * k) == np.dtype(t).itemsize * k
        return np.frombuffer(data, t, a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)

    def walk(i, M):
        q = g["nodes"][i]
        if "matrix" in q: M = M @ np.array(q["matrix"], float).reshape(4, 4).T
        else:
            L = np.eye(4); L[:3, :3] = Rotation.from_quat(q.get("rotation", (0, 0, 0, 1))).as_matrix() * np.array(q.get("scale", (1, 1, 1))); L[:3, 3] = q.get("translation", (0, 0, 0)); M = M @ L
        for p in g["meshes"][q["mesh"]]["primitives"] if "mesh" in q else ():
            V = read(p["attributes"]["POSITION"]) @ M[:3, :3].T + M[:3, 3]; T = read(p["indices"]).reshape(-1, 3).astype(int); W = V[T].reshape(-1, 3); N = np.cross(W[1::3] - W[::3], W[2::3] - W[::3]); a = np.linalg.norm(N, axis=1); ok = a > 1e-9; N = (N[ok] / a[ok, None]).repeat(3, 0); W = W.reshape(-1, 3, 3)[ok].reshape(-1, 3)
            up = lambda v: np.c_[v[:, 0], -v[:, 2], v[:, 1]]  # the file is Y-up
            parts.setdefault(g["materials"][p["material"]]["name"] if "material" in p else "white", []).append((up(W), up(N)))
        for c in q.get("children", ()): walk(c, M)

    for i in g["scenes"][g.get("scene", 0)]["nodes"]: walk(i, np.eye(4))
    out = {}
    for k, v in parts.items():
        q, t = np.unique(np.round(np.hstack([np.vstack([p[0] for p in v]), np.vstack([p[1] for p in v])]), 4), axis=0, return_inverse=True); out[k] = (q[:, :3], q[:, 3:], t.reshape(-1, 3))  # corners with the same direction are stored once
    return out


if __name__ == "__main__":
    p = solid('a = box(2, 1, 3, at=(0, 0, 1.5)) | mat("yellow")\nb = box(1, 1, 1, at=(0, 5, .5)) | mat("dark")'); v, n, t = p["yellow"]
    assert len(v) == 24 and np.allclose(v.min(0), (-1, -.5, 0)) and np.allclose(v.max(0), (1, .5, 3)) and len(t) == 12 and np.allclose(p["dark"][0].mean(0), (0, 5, .5), atol=.01); print("ok")
