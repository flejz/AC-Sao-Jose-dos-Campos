"""Strips laid on the ground (mesh.drape) keep their outline exactly and face up: python tools/drape_test.py"""
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import Delaunay

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import mesh


class Catch:
    def add(self, key, v, n, uv, t): self.v, self.t = v, t


P = np.stack(np.meshgrid(np.arange(0, 40, 7.), np.arange(0, 40, 7.)), -1).reshape(-1, 2) + np.random.default_rng(1).uniform(-1, 1, (36, 2)); T = Delaunay(P).simplices; y = .2 * P[:, 0] + .1 * P[:, 1]
tris, got, strip = shapely.polygons(P[T]), Catch(), shapely.LineString([(5, 5), (18, 20), (30, 22)]).buffer(.8)
mesh.drape("bike", strip, tris, shapely.STRtree(tris), np.c_[P[:, 0], y, P[:, 1]], T, np.tile([0, 1., 0], (36, 1)), got, up=.02)
q = got.v[got.t]; g = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
assert abs(g[:, 1].sum() / 2 - strip.area) < 1e-6 and (g[:, 1] > 0).all(), "outline or direction lost"
assert np.allclose(got.v[:, 1], .2 * got.v[:, 0] + .1 * got.v[:, 2] + .02), "not lying on the ground"
print("drape ok")
