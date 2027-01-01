-- The game side of our traffic: draws the vehicles of engine.lua, with lights, wheels and sound, and tells the engine where the player is.
-- It never moves or steers the player's car.
local Engine, models = require('engine'), require('vehicles')
local settings = ac.INIConfig.scriptSettings():mapSection('SETTINGS', {VEHICLES = 140, COLLISIONS = false, SOUND = true})
local E = Engine.new(Engine.read(io.load(__dirname .. '/streets.txt')), models, settings.VEHICLES + 20, os.time())
local sim, me = ac.getSim(), ac.getCar(0)
-- The lamps of the track publish the time of their 90 s round as a condition from 0 to 1, so that drivers and lamps agree.
local round = ac.TrackCondition('SJC_CLOCK', 0, -1)
local function clock() local v = round:get(); return v >= 0 and v * Engine.PERIOD or sim.gameTime end

-- ---------- models ----------
local root = ac.findNodes('dynamicRoot:yes'):createNode('sjc_traffic', false)
local spare, shown = {}, {}  -- loaded models nobody uses now, by file; the model of each vehicle
local RIGHT = vec3(1, 0, 0)
local function load(kind, file)
  local node = root:createNode('vehicle', false); local d = {node = node, file = file, bus = models[kind].bus, level = {}, wheels = {}, spin = 0}
  if d.bus then
    for n, tail in ipairs({'', '_b', '_c'}) do d.level[n] = node:createNode('level', false); d.level[n]:loadKN5(__dirname .. '/cars/' .. file .. tail .. '.kn5') end
  else node:loadKN5(__dirname .. '/cars/' .. file .. '.kn5') end
  for n, w in ipairs({'LF', 'RF', 'LR', 'RR'}) do d.wheels[n] = node:findNodes('WHEEL_' .. w) end
  if not d.bus then d.brake, d.tail, d.lamp, d.left, d.right = node:findMeshes('brake_?'), node:findMeshes('tail_?'), node:findMeshes('lamp_?'), node:findMeshes('turn_left_?'), node:findMeshes('turn_right_?') end
  return d
end
local function take(i)
  local kind = E.model[i]; local files = models[kind].files; local file = files[math.random(#files)]; local s = spare[file]
  local d = s and table.remove(s) or load(kind, file); d.born, d.was = E.born[i], {}; d.node:setVisible(true); shown[i] = d; return d
end
local function give_back(i) local d = shown[i]; d.node:setVisible(false); local s = spare[d.file]; if not s then s = {}; spare[d.file] = s end; s[#s + 1] = d; shown[i] = nil end
local function switch(d, name, on) if d[name] and d.was[name] ~= on then d.was[name] = on; d[name]:setVisible(on) end end

-- ---------- collisions ----------
-- A few solid boxes follow the nearest vehicles. They stand still for the physics until something touches them; from then on the box moves the vehicle.
local bodies = {}
if settings.COLLISIONS then for n = 1, 10 do bodies[n] = {} end end
local function release(b) if b.body then b.body:setInWorld(false):dispose() end; b.body, b.i, b.hit = nil, nil, nil end
local function finite(v) return v == v and math.abs(v) < 1e6 end
local pos, look, up = vec3(), vec3(), vec3(0, 1, 0)
local function collisions(near)
  local has = {}
  for _, b in ipairs(bodies) do if b.i then
    local gone = not E.active[b.i] or E.born[b.i] ~= b.born
    if gone or not b.hit and not near[b.i] then release(b) else has[b.i] = true end
  end end
  for _, b in ipairs(bodies) do if not b.i then for i, d in pairs(near) do
    if not has[i] and d > 7 then  -- never appear right beside the player
      local m = models[E.model[i]]; local tall = m.bus and 3.2 or m.length > 6 and 3 or 1.45; local middle = m.nose + m.axles / 2 - m.length / 2
      b.i, b.born = i, E.born[i]; has[i] = true
      b.body = physics.RigidBody({physics.Collider.Box(vec3(m.width, tall - .3, m.length), vec3(0, tall / 2 + .15, middle))}, m.bus and 11000 or m.length > 6 and 5500 or 1150, vec3(0, tall * .4, middle), true, false); b.fresh = true; break
    end
  end end end
  for _, b in ipairs(bodies) do if b.i then
    if not b.hit and not b.fresh and not b.body:isSemiDynamic() then b.hit = true; E.stop_for_good(b.i) end
    if not b.hit then
      local x, y, z, dx, dy, dz = E.pose(b.i)
      if finite(x) and finite(y) and finite(z) then b.body:setTransformation(mat4x4.look(pos:set(x, y, z), look:set(dx, dy, dz), up), not b.fresh); if b.fresh then b.body:setInWorld(true); b.body:setSemiDynamic(true, true); b.fresh = nil end end
    end
  end end
  return has
end
local function body_of(i) for _, b in ipairs(bodies) do if b.i == i and b.hit then return b.body end end end

-- ---------- sound ----------
local voices = {}
if settings.SOUND then for n = 1, 8 do
  local v = {}; for _, k in ipairs({'car', 'bus'}) do
    v[k] = ac.AudioEvent.fromFile({filename = __dirname .. '/sounds/' .. k .. '.wav', use3D = true, loop = true, minDistance = 4, maxDistance = 90, dopplerEffect = 1}, false); v[k].cameraInteriorMultiplier, v[k].volume = .35, 0; v[k]:start() end; voices[n] = v
end end
local speed = vec3()
local function sounds(close)
  for n, v in ipairs(voices) do local c = close[n]; local m = c and models[E.model[c.i]]; local kind = m and ((m.bus or m.length > 6) and 'bus' or 'car')
    for _, k in ipairs({'car', 'bus'}) do
      if k == kind then
        local i = c.i; local x, y, z, dx, dy, dz = E.pose(i); local s = E.v[i]; v[k]:setPosition(pos:set(x, y + .6, z), look:set(dx, dy, dz), up, speed:set(dx * s, dy * s, dz * s))
        v[k].pitch = .75 + (s % 9) / 9 * .5 + math.max(E.a[i], 0) * .05; v[k].volume = .22 + math.min(s, 15) * .02 + math.max(E.a[i], 0) * .08
      else v[k].volume = 0 end
    end
  end
end

-- ---------- every frame ----------
local started = false
local player = {}
function script.update(dt)
  if sim.isPaused or sim.isReplayActive then return end
  local c, l = sim.cameraPosition, sim.cameraLook; E.camera(c.x, c.z, l.x, l.z)
  player.x, player.z, player.dx, player.dz, player.vx, player.vz, player.length, player.width = me.position.x, me.position.z, me.look.x, me.look.z, me.velocity.x, me.velocity.z, math.max(me.aabbSize.z, 3.5), math.max(me.aabbSize.x, 1.6)
  E.player(player)
  if not started then started = true; E.fill(settings.VEHICLES, true) else E.fill(settings.VEHICLES) end
  local now = clock(); dt = math.min(dt, .1); if dt > .05 then E.step(dt / 2, now); dt = dt / 2 end; E.step(dt, now)
  local night, blink, near, close = sim.timeHours < 6 or sim.timeHours >= 18, sim.gameTime % .8 < .4, {}, {}
  for i = 1, E.count do
    local d = shown[i]; if d and (not E.active[i] or d.born ~= E.born[i]) then give_back(i); d = nil end
    if E.active[i] then
      d = d or take(i); local x, y, z, dx, dy, dz = E.pose(i); local solid = E.wreck[i] and body_of(i)
      if solid then d.node:setTransformationFrom(solid) else d.node:setPosition(pos:set(x, y, z)):setOrientation(look:set(dx, dy, dz), up) end
      local far = math.sqrt((x - c.x) ^ 2 + (z - c.z) ^ 2); local to_me = math.sqrt((x - me.position.x) ^ 2 + (z - me.position.z) ^ 2)
      if to_me < 35 then near[i] = to_me end; if far < 80 then close[#close + 1] = {i = i, d = far} end
      if d.bus then local n = far < 35 and 1 or far < 110 and 2 or 3; if d.n ~= n then d.n = n; for k = 1, 3 do d.level[k]:setVisible(k == n) end end end
      if far < 90 then
        d.spin = (d.spin + E.v[i] * dt / models[E.model[i]].wheel) % (2 * math.pi); for k = 1, 4 do d.wheels[k]:setRotation(RIGHT, d.spin) end
        local turn = E.turning(i); switch(d, 'brake', E.a[i] < -.6 or E.v[i] < .2); switch(d, 'left', blink and (turn == 1 or E.wreck[i] == true)); switch(d, 'right', blink and (turn == -1 or E.wreck[i] == true))
      end
      switch(d, 'tail', night); switch(d, 'lamp', night)
      if E.wreck[i] and far > 60 and not E.in_sight(x, z, 250) then E.remove(i) end
    end
  end
  if #bodies > 0 then collisions(near) end
  table.sort(close, function(a, b) return a.d < b.d end); sounds(close)
end
ac.onRelease(function() for _, b in ipairs(bodies) do release(b) end; for _, v in ipairs(voices) do v.car:dispose(); v.bus:dispose() end; root:dispose() end)
