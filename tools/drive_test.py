"""Drive our traffic outside the game and look for trouble: vehicles inside each other, run red lights, jumps, endless waits.

Usage: python tools/drive_test.py D:/ac-sjc/build/centro [X,Z] [SECONDS] [VEHICLES] [SEED]
"""
import re, sys, time
from pathlib import Path

import numpy as np
from lupa import luajit21 as lj

SHAPE = b"""function(text, x, z, target, here, seed)
  package.path = here .. '/?.lua;' .. package.path
  local Engine, models = require('engine'), require('vehicles'); local E = Engine.new(Engine.read(text), models, target + 40, seed)
  E.camera(x, z, 0, 1); E.fill(target, true); local T = {Engine = Engine, E = E, models = models}; local t = 0
  function T.run(seconds, dt) local c = os.clock(); for _ = 1, math.floor(seconds / dt + .5) do t = t + dt; E.step(dt, t); E.fill(target) end; return os.clock() - c end
  -- a parked player's car on the busiest kind of place: an ordinary lane near the middle
  function T.park() local M = E.map; local best, d; for l = 1, #M.length do if M.inside[l] == 0 and M.length[l] > 40 then local k = math.floor((M.first[l] + M.first[l + 1]) / 2); local q = (M.x[k] - x) ^ 2 + (M.z[k] - z) ^ 2; if not d or q < d then best, d = k, q end end end
    for i = 1, E.count do if E.active[i] then local a, _, b = E.pose(i); if (a - M.x[best]) ^ 2 + (b - M.z[best]) ^ 2 < 900 then E.remove(i) end end end
    E.player({x = M.x[best], z = M.z[best], dx = M.tx[best], dz = M.tz[best], vx = 0, vz = 0, length = 4.4, width = 1.8}); return M.x[best], M.z[best], M.tx[best], M.tz[best] end
  function T.state() local out = {}; for i = 1, E.count do if E.active[i] then local a, b, c, d, e, f = E.pose(i); local m = models[E.model[i]]
    out[#out + 1] = string.format('%d %d %.3f %.3f %.3f %.4f %.4f %.3f %.2f %.2f %.2f %d %.1f', i, E.born[i], a, b, c, d, f, E.v[i], m.length, m.width, m.nose + m.axles / 2, E.lane[i], E.still[i]) end end; return table.concat(out, '\\n') end
  return T
end"""


def boxes(R):
    """Corners of every vehicle, a little smaller than it is: touching paint is not a crash."""
    d = R[:, 5:7] / np.hypot(*R[:, 5:7].T)[:, None]; r = np.c_[-d[:, 1], d[:, 0]]; c = R[:, [2, 4]] + d * (R[:, 10] - R[:, 8] / 2)[:, None]; a, b = d * (R[:, 8] / 2 - .1)[:, None], r * (R[:, 9] / 2 - .1)[:, None]
    return c, np.stack([c + a + b, c + a - b, c - a - b, c - a + b], 1), d, r


def overlaps(R):
    c, K, d, r = boxes(R); i, j = np.triu_indices(len(R), 1); near = (np.hypot(*(c[i] - c[j]).T) < 13) & (np.abs(R[i, 3] - R[j, 3]) < 2.5); i, j = i[near], j[near]; hit = np.ones(len(i), bool)
    for axis in (d[i], r[i], d[j], r[j]):
        p, q = (K[i] * axis[:, None]).sum(2), (K[j] * axis[:, None]).sum(2); hit &= (p.max(1) > q.min(1)) & (q.max(1) > p.min(1))
    return [(int(a), int(b)) for a, b in zip(i[hit], j[hit])]


def standing(R, Z):
    """How many vehicles stand on a zebra crossing; Z: middle, height, direction and half width of each."""
    R = R[R[:, 7] < .3]
    if not len(R) or not len(Z): return 0
    c, K, d, r = boxes(R); i, j = np.nonzero((np.hypot(c[:, 0, None] - Z[:, 0], c[:, 1, None] - Z[:, 2]) < 14) & (np.abs(R[:, 3, None] - Z[:, 1]) < 2)); hit = np.ones(len(i), bool); u = Z[j, 3:5]; v = np.c_[-u[:, 1], u[:, 0]]; m = Z[j][:, [0, 2]]; own = np.stack([m + u * a * 1.5 + v * b * Z[j, 5:6] for a in (1, -1) for b in (1, -1)], 1)
    for axis in (d[i], r[i], u, v): p, q = (K[i] * axis[:, None]).sum(2), (own * axis[:, None]).sum(2); hit &= (p.max(1) > q.min(1)) & (q.max(1) > p.min(1))
    return len(set(i[hit]))


def drive(build, x, z, seconds=180, target=160, seed=7):
    here = Path(__file__).parent.parent / "traffic"; lua = lj.LuaRuntime(encoding=None); T = lua.eval(SHAPE)((Path(build) / "streets.txt").read_bytes(), x, z, target, here.as_posix().encode(), seed); Z = np.array([float(v) for v in re.search(r"(?m)^zebra = (.*)$", (Path(build) / "streets.txt").read_text())[1].split()]).reshape(-1, 6); blocked = 0
    dt, busy, hits, jumps, V, last, waits, where = 1 / 30, 0, {}, 0, [], {}, 0, []
    for n in range(int(seconds * 5)):
        busy += T.run(.2, dt); R = np.array([line.split() for line in T.state().decode().split("\n")], float); assert np.isfinite(R).all()
        for a, b in overlaps(R):
            key = (R[a, 0], R[a, 1], R[b, 0], R[b, 1]); hits[key] = hits.get(key, 0) + .2
            if hits[key] == .2: where.append((R[a, 2], R[a, 4], int(R[a, 11]), int(R[b, 11])))
        blocked += standing(R, Z) * .2
        now = {(r[0], r[1]): r for r in R}; jumps += sum(np.hypot(r[2] - last[k][2], r[4] - last[k][4]) > max(r[7], last[k][7]) * .2 + .5 for k, r in now.items() if k in last); last = now; V.append(R[:, 7].mean()); waits = max(waits, R[:, 12].max())
    E = T.E; ms = busy / (seconds / dt) * 1000
    print(f"({x:.0f}, {z:.0f}) {seconds:.0f} s: {len(R)} vehicles, mean {np.mean(V) * 3.6:.0f} km/h, {len(hits)} pairs touched for {sum(hits.values()):.0f} s, {E.ran_red} red lights run, {blocked:.0f} s standing on zebras, {jumps} jumps, longest wait {waits:.0f} s, {E.removed_stuck} removed as stuck, {ms:.2f} ms a step", flush=True)
    for w in where[:8]: print("   touched at (%.0f, %.0f), lanes %d and %d" % w)
    return hits


def parked(build, x, z, seconds=120):
    """The player's car stands in a lane: nobody may drive into it."""
    here = Path(__file__).parent.parent / "traffic"; T = lj.LuaRuntime(encoding=None).eval(SHAPE)((Path(build) / "streets.txt").read_bytes(), x, z, 160, here.as_posix().encode(), 7); a, b, dx, dz = T.park(); me = [0, 0, a, 0, b, dx, dz, 0, 4.4, 1.8, 2.2, 0, 0]; closest, queue = 99, 0
    for _ in range(seconds * 5):
        T.run(.2, 1 / 30); R = np.array([line.split() for line in T.state().decode().split("\n")], float); R = R[np.hypot(R[:, 2] - a, R[:, 4] - b) < 30]
        if not len(R): continue
        me[3] = R[0, 3]; assert not [h for h in overlaps(np.vstack([me, R])) if h[0] == 0], "somebody drove into the player"; queue = max(queue, int((R[:, 7] < .3).sum()))
    print(f"({x:.0f}, {z:.0f}) player parked in a lane for {seconds} s: not touched, up to {queue} vehicles waiting near it")


if __name__ == "__main__":
    spot = tuple(map(float, sys.argv[2].split(","))) if len(sys.argv) > 2 else (-1215, -1743); drive(sys.argv[1], *spot, *(float(v) if k == 0 else int(v) for k, v in enumerate(sys.argv[3:6]))); parked(sys.argv[1], *spot)
