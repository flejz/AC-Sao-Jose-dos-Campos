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
STAND_IN = r"""
calls = {}
local function object(extra) return setmetatable(extra or {}, {__index = function(t, k) return function(self, ...) calls[k] = (calls[k] or 0) + 1; return self end end}) end
local V = {}; V.__index = V; function V:set(x, y, z) assert(x == x and y == y and z == z, 'not a number'); self.x, self.y, self.z = x, y, z; return self end
function vec3(x, y, z) return setmetatable({x = x or 0, y = y or 0, z = z or 0}, V) end
rgb = vec3
mat4x4 = {look = function() return {} end}
sim = {gameTime = 0, timeHours = 19, cameraPosition = vec3(PX, 50, PZ), cameraLook = vec3(0, 0, 1)}
car = {position = vec3(PX, 50, PZ), look = vec3(0, 0, 1), velocity = vec3(), aabbSize = vec3(1.8, 1.4, 4.4)}
made, touched, lamps = 0, {}, {}
ac = {INIConfig = {scriptSettings = function() return {mapSection = function(_, _, d) d.COLLISIONS = true; return d end} end}, getSim = function() return sim end, getCar = function() return car end,
  TrackCondition = function() return {get = function() return sim.gameTime % 90 / 90 end} end, AudioEvent = {fromFile = function(p) local f = assert(io.open(p.filename, 'rb')); f:close(); return object() end}, onRelease = function(f) release_all = f end}
local function node() local n = object(); rawset(n, 'on', true); rawset(n, 'createNode', function() return node() end); rawset(n, 'loadKN5', function(_, f) local h = assert(io.open(f, 'rb'), f); h:close(); made = made + 1; return n end)
  rawset(n, 'findNodes', function() return object() end); rawset(n, 'setPosition', function(_, p) n.at = {p.x, p.z}; calls.setPosition = (calls.setPosition or 0) + 1; return n end); rawset(n, 'setVisible', function(_, on) n.on = on; return n end)
  rawset(n, 'findMeshes', function(_, name) local m = object({on = true, name = name, of = n}); rawset(m, 'setVisible', function(_, on) assert(type(on) == 'boolean'); m.on = on; return m end); lamps[#lamps + 1] = m; return m end); return n end
-- lamps lit on vehicles that are too far to have them switched, and lamps lit at all
function lit() local far, all = 0, 0; for _, m in ipairs(lamps) do if m.on and m.of.on then all = all + 1; local p = m.of.at; if p and (p[1] - sim.cameraPosition.x) ^ 2 + (p[2] - sim.cameraPosition.z) ^ 2 > 112 ^ 2 and not ('tail_? lanterna lamp_? farol'):find(m.name, 1, true) then far = far + 1 end end end; return far, all end
ac.findNodes = function() return node() end
physics = {Collider = {Box = function() return {} end}, RigidBody = function() local b = object(); local n = 0; rawset(b, 'isSemiDynamic', function() n = n + 1; return not (#touched < 2 and n > 200 and table.insert(touched, b) == nil) end); return b end}
io.load = function(f) local h = assert(io.open(f, 'rb'), f); local s = h:read('*a'); h:close(); return s end
script = {}
"""
lua = lj.LuaRuntime(encoding=None); lua.execute(f"PX, PZ = -1230, -1995; __dirname = '{mode.as_posix()}'; package.path = __dirname .. '/?.lua'".encode()); lua.execute(STAND_IN.encode()); lua.execute(code.encode())
lua.execute(b"for k = 1, 3600 do sim.gameTime = sim.gameTime + 1 / 60; car.position:set(PX + k * .01, 50, PZ); script.update(1 / 60); if k == 1 then ready = made end; if k % 60 == 0 then local far, all = lit(); assert(far == 0, far .. ' lamps stuck on'); most = math.max(most or 0, all) end end; release_all()")
g = lua.globals(); print(f"mode runs: {len(names)} game functions all known, {g.made} models loaded, {len(g.touched)} vehicles hit, {g.calls[b'setPosition']} placements, up to {g.most} lamps lit, {g.made - g.ready} models loaded while driving")
assert g.most > 20 and g.made - g.ready < 60; len(g.touched) and g.made > 20
