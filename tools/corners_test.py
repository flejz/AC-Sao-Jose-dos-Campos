"""The kerb gets a radius at a street corner, and the median of a dual carriageway is not paved over. Run: python tools/corners_test.py"""
import sys
from pathlib import Path

import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import mesh

two = shapely.union_all([shapely.box(-7, -60, 0, 60), shapely.box(6, -60, 13, 60), shapely.box(-60, -3.5, 60, 3.5)]); more = mesh.corners(two, shapely.Point(3, 0).buffer(16), shapely.box(0, -12, 6, -10))
assert more.contains(shapely.Point(-7.5, 4)), "the corner of the side street is not rounded"
assert not more.intersects(shapely.Point(3, 10).buffer(1)), "the median is paved over"
assert more.contains(shapely.Point(3, -11)), "a turning path across the median is not paved"
print("corners ok")
