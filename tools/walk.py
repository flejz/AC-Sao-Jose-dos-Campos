"""Look at a place from every photo that sees it: tools/walk.py NAME X,Z [RADIUS] [TOWARDS_X,TOWARDS_Z]   writes WORK/photos/walk_NAME.jpg, newest and nearest first, and prints the photo numbers.

With TOWARDS only photos that face that point are taken. Photos are read for facts and never put in the map.
"""
import math, sys
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw

from photos import WORK, fetch, near

name, at, *rest = sys.argv[1:]; x, z = map(float, at.split(",")); r = float(rest[0]) if rest else 40; to = tuple(map(float, rest[1].split(","))) if len(rest) > 1 else None
turn = lambda i: abs((i["computed_compass_angle"] - math.degrees(math.atan2(to[0] - i["x"], i["z"] - to[1])) + 180) % 360 - 180)
c = sorted((i for i in near(x, z, r) if not to or turn(i) < 48 and math.hypot(i["x"] - to[0], i["z"] - to[1]) > 5), key=lambda i: -i["captured_at"]); pick = []
for i in c:
    if all(math.hypot(i["x"] - q["x"], i["z"] - q["z"]) > 7 or abs((i["computed_compass_angle"] - q["computed_compass_angle"] + 180) % 360 - 180) > 30 for q in pick): pick.append(i)
pick = pick[:12]; S = Image.new("RGB", (1920, 545 * math.ceil(len(pick) / 2))); d = ImageDraw.Draw(S)
for n, (i, f) in enumerate(zip(pick, ThreadPoolExecutor(4).map(fetch, [i["id"] for i in pick]))):
    m = Image.open(f).convert("RGB"); m.thumbnail((956, 540)); S.paste(m, (n % 2 * 960, n // 2 * 545)); d.text((n % 2 * 960 + 4, n // 2 * 545 + 4), f"{i['id']} at {i['x']:.0f},{i['z']:.0f} facing {i['computed_compass_angle']:.0f} {__import__('time').strftime('%Y-%m', __import__('time').gmtime(i['captured_at'] / 1000))}", fill="yellow", stroke_width=2, stroke_fill="black")
    print(i["id"], round(i["x"]), round(i["z"]), round(i["computed_compass_angle"]), i["width"], "x", i["height"])
o = WORK / f"photos/walk_{name}.jpg"; S.save(o, quality=88); print(len(c), "photos,", o)
