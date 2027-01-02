"""Run traffic/mode.lua without the game: every game function it names must exist in the official script kit, and 60 seconds against a stand-in must pass.

Usage: python tools/mode_test.py MODE_DIR GAME_DIR      (MODE_DIR as written by pipeline/share.py)
"""
import re, sys
from pathlib import Path

from lupa import luajit21 as lj

mode, game = Path(sys.argv[1]), Path(sys.argv[2]); kit = (game / "extension/internal/lua-sdk/ac_new_modes/lib.lua").read_text(encoding="utf8"); code = (mode / "mode.lua").read_text(encoding="utf8")
names = set(re.findall(r"\b((?:ac|physics|mat4x4)(?:\.\w+)+)\(", code)) | {"script.update"}; missing = [n for n in names if f"function {n}(" not in kit]
known = set(re.findall(r"function [\w.]+:(\w+)\(", kit)); missing += [n for n in set(re.findall(r":(\w+)\(", code)) - known - {"mapSection", "set"}]
assert not missing, f"not in the script kit: {missing}"; assert "mapSection" in kit
# The game must never decide itself which level of a moving model shows: with distances stored in the files, still wheels covered the rolling ones.
sys.path.insert(0, str(Path(__file__).parent.parent / "pipeline")); import kn5
def meshes(n): return [n] * (n["type"] != 1) + [m for c in n["children"] for m in meshes(c)]
stored = [f"{f.name}: {m['name']}" for f in sorted((mode / "cars").glob("*.kn5")) for m in meshes(kn5.loads(f.read_bytes())["root"]) if m["lod_in"] or m["lod_out"]]
assert not stored, f"{len(stored)} meshes with stored distances, such as {stored[:3]}"
STAND_IN = r"""
calls = {}
local function object(extra) return setmetatable(extra or {}, {__index = function(t, k) return function(self, ...) calls[k] = (calls[k] or 0) + 1; return self end end}) end
local V = {}; V.__index = V; function V:set(x, y, z) assert(x == x and y == y and z == z, 'not a number'); self.x, self.y, self.z = x, y, z; return self end
function vec3(x, y, z) return setmetatable({x = x or 0, y = y or 0, z = z or 0}, V) end
rgb = vec3
mat4x4 = {look = function(p) return {p.x, p.z} end}
sim = {gameTime = 0, timeHours = 19, cameraPosition = vec3(PX, 50, PZ), cameraLook = vec3(0, 0, 1)}
car = {position = vec3(PX, 50, PZ), look = vec3(0, 0, 1), velocity = vec3(), aabbSize = vec3(1.8, 1.4, 4.4)}
made, touched, lamps = 0, {}, {}
told = {}
ac = {log = function(s) told[#told + 1] = s end, INIConfig = {scriptSettings = function() return {mapSection = function(_, _, d) d.COLLISIONS = true; return d end} end}, getSim = function() return sim end, getCar = function() return car end,
  TrackCondition = function() return {get = function() return sim.gameTime % 90 / 90 end} end, AudioEvent = {fromFile = function(p) local f = assert(io.open(p.filename, 'rb')); f:close(); return object() end}, onRelease = function(f) release_all = f end}
wheels = {}
local function node(name, of) local n = object(); rawset(n, 'on', true); rawset(n, 'of', of); rawset(n, 'getUp', function() return vec3(0, 1, 0) end); rawset(n, 'getWorldTransformationRaw', function() return {up = vec3(0, 1, 0)} end); rawset(n, 'createBoundingSphereNode', function(_, k, r) assert(r > 3); return n.createNode(n, k) end); rawset(n, 'createNode', function(_, k) local w = node(k, n); if k == 'wheel' then wheels[#wheels + 1] = w; rawset(n, 'first', rawget(n, 'first') or w); w.n = (#wheels - 1) % 4 + 1 end; return w end); rawset(n, 'setOrientation', function(_, l, u) n.look, n.up = {l.x, l.y, l.z}, {u.x, u.y, u.z}; return n end); rawset(n, 'loadKN5', function(_, f) local h = assert(io.open(f, 'rb'), f); h:close(); if not f:find('_wheel') then made = made + 1 end; return n end)
  rawset(n, 'findNodes', function(_, k) return node(k, n) end); rawset(n, 'setPosition', function(_, p) n.at = {p.x, p.z}; calls.setPosition = (calls.setPosition or 0) + 1; return n end); rawset(n, 'setVisible', function(_, on) n.on = on; return n end)
  rawset(n, 'findMeshes', function(_, name) local m = object({on = true, name = name, of = n}); rawset(m, 'setVisible', function(_, on) assert(type(on) == 'boolean'); m.on = on; return m end); lamps[#lamps + 1] = m; return m end); return n end
-- lamps lit on vehicles that are too far to have them switched, and lamps lit at all
function lit() local far, all = 0, 0; for _, m in ipairs(lamps) do if m.on and m.of.on then all = all + 1; local p = m.of.at; if p and (p[1] - sim.cameraPosition.x) ^ 2 + (p[2] - sim.cameraPosition.z) ^ 2 > 112 ^ 2 and not ('tail_? lanterna lamp_? farol rims_1 rodas wheel_0 wheel_1'):find(m.name, 1, true) then far = far + 1 end end end; return far, all end
ac.findNodes = function() return node() end
world, closest = {}, 1e9
physics = {Collider = {Box = function(size) return {size.z} end}, RigidBody = function(shape) local b = object({length = shape[1][1]}); local n = 0;
  rawset(b, 'setTransformation', function(_, m) b.at = m; return b end)
  rawset(b, 'setInWorld', function(_, on) world[b] = on or nil; if on then local d = math.sqrt((b.at[1] - car.position.x) ^ 2 + (b.at[2] - car.position.z) ^ 2) - (b.length + 4.4) / 2; closest = math.min(closest, d); assert(d > 1.5, 'a solid body appears at the player') end; return b end)
 rawset(b, 'isSemiDynamic', function() n = n + 1; return not (#touched < 2 and n > 200 and table.insert(touched, b) == nil) end); return b end}
io.load = function(f) local h = assert(io.open(f, 'rb'), f); local s = h:read('*a'); h:close(); return s end
script = {}
"""
lua = lj.LuaRuntime(encoding=None); lua.execute(f"PX, PZ = -1230, -1995; __dirname = '{mode.as_posix()}'; package.path = __dirname .. '/?.lua'".encode()); lua.execute(STAND_IN.encode()); lua.execute(code.encode())
lua.execute(b"for k = 1, 3600 do sim.gameTime = sim.gameTime + 1 / 60; car.position:set(PX + k * .01, 50, PZ); script.update(1 / 60); if k == 1 then ready = made end; if k % 60 == 0 then local far, all = lit(); assert(far == 0, far .. ' lamps stuck on'); most = math.max(most or 0, all) end end")
g = lua.globals(); made = g.made
# Wheels roll and steer: seen from the car, the axle of a rear wheel stays straight across, a front one turns to the side the car turns to, and the top of a rolling wheel moves forwards.
lua.execute(b"""
local rolled, turned, wrong = 0, 0, 0; local was, head = {}, {}
for k = 1, 2400 do sim.gameTime = sim.gameTime + 1 / 60; script.update(1 / 60)
  if k % 120 == 0 then local all = {}; for _, w in ipairs(wheels) do if w.n == 1 and w.of.on and w.of.at then all[#all + 1] = w.of.at end end; local p = all[math.random(#all)]; sim.cameraPosition = vec3(p[1], 50, p[2]) end  -- look at another vehicle every two seconds
  for _, w in ipairs(wheels) do if w.on and w.of.on and w.look then local l, u, g = w.look, w.up, w.n % 2 == 1 and 1 or -1; local ax, ay, az = g * (u[2] * l[3] - u[3] * l[2]), g * (u[3] * l[1] - u[1] * l[3]), g * (u[1] * l[2] - u[2] * l[1])
    assert(math.abs(ax * ax + ay * ay + az * az - 1) < 1e-6 and math.abs(ay) < 1e-6 and ax > .8, 'a wheel lies askew'); assert(w.n < 3 or az == 0 or math.abs(az) < 1e-9, 'a rear wheel steers')
    local fwd = {-az, 0, ax}; local a = math.atan2(u[1] * fwd[1] + u[3] * fwd[3], u[2]); local h = math.atan2(w.of.look[1], w.of.look[3]); local o = was[w]
    if o and o.k == k - 1 then local da, dh = (a - o.a + math.pi) % (2 * math.pi) - math.pi, (h - o.h + math.pi) % (2 * math.pi) - math.pi
      if math.abs(dh) < .05 then if da > 1e-4 then rolled = rolled + 1 elseif da < -1e-4 then wrong = wrong + 1 end
        if w.n < 3 and math.abs(dh) > .004 and da > .01 then local s = -az * dh; turned = turned + (s > 0 and 1 or 0); head[1] = (head[1] or 0) + 1 end end end
    was[w] = {k = k, a = a, h = h}
  end end
  if k % 10 == 0 then for _, m in ipairs(lamps) do if (m.name == 'rims_1' or m.name == 'rodas') and m.of.on and m.of.at then local w = rawget(m.of, 'first'); assert(w.on ~= m.on, 'still and rolling wheels at the same time, or none'); stills = (stills or 0) + (m.on and 1 or 0) end end end
end
wheel_rolled, wheel_wrong, wheel_turned, wheel_bends = rolled, wrong, turned, head[1] or 0; sim.cameraPosition = vec3(PX, 50, PZ)""")
print(f"wheels: {g.wheel_rolled} frames rolling forwards, {g.wheel_wrong} backwards; front wheels point into the bend in {g.wheel_turned} of {g.wheel_bends}"); assert g.wheel_rolled > 5000 and g.wheel_wrong < g.wheel_rolled / 1000 and g.wheel_turned > .9 * g.wheel_bends > 50
print(f"mode runs: {len(names)} game functions all known, {made} models loaded, {len(g.touched)} vehicles hit, {g.calls[b'setPosition']} placements, up to {g.most} lamps lit, {made - g.ready} models loaded while driving")
assert g.most > 20 and made - g.ready < 6; assert len(g.told) == 2, "the log lines about a wheel"; print("  for the log: " + g.told[1].decode())

# The player is dropped into moving traffic 60 times: every solid body must be gone in that very frame, and none may come back where the car stands. "touched" is over by now.
lua.execute(b"""
local function count() local n = 0; for _ in pairs(world) do n = n + 1 end; return n end
for k = 1, 1800 do sim.gameTime = sim.gameTime + 1 / 60; script.update(1 / 60) end  -- the traffic gathers round the camera again
most_bodies, closest = 0, 1e9; local places = {}; for _, m in ipairs(lamps) do local p = m.of.at; if p and m.of.on then places[#places + 1] = {p[1], p[2]} end end
for hop = 1, 60 do local p = places[math.random(#places)]; while (p[1] + 5 - car.position.x) ^ 2 + (p[2] - car.position.z) ^ 2 < 4 do p = places[math.random(#places)] end; car.position:set(p[1] + 5, 50, p[2])
  for k = 1, 120 do sim.gameTime = sim.gameTime + 1 / 60; script.update(1 / 60); if k == 1 then assert(count() == 0, 'bodies left after the player was moved') end end
  most_bodies = math.max(most_bodies, count())
end
release_all(); assert(count() == 0, 'bodies left at the end')""")
assert 3 < g.most_bodies <= 16 and g.closest < 6, (g.most_bodies, g.closest); print(f"solid bodies: up to {g.most_bodies} at once, the nearest appeared with {g.closest:.1f} m between it and the player; all gone whenever the player is moved")
