-- The game side of our traffic: draws the vehicles of engine.lua, with lights, wheels and sound, and tells the engine where the player is.
-- It never moves or steers the player's car.
local Engine, models = require('engine'), require('vehicles')
local settings = ac.INIConfig.scriptSettings():mapSection('SETTINGS', {VEHICLES = 140, COLLISIONS = true, SOUND = true})
local E = Engine.new(Engine.read(io.load(__dirname .. '/streets.txt')), models, settings.VEHICLES + 20, os.time())
local sim, me = ac.getSim(), ac.getCar(0)
-- The lamps of the track publish the time of their 90 s round as a condition from 0 to 1, so that drivers and lamps agree.
local round = ac.TrackCondition('SJC_CLOCK', 0, -1)
local function clock() local v = round:get(); return v >= 0 and v * Engine.PERIOD or sim.gameTime end

-- ---------- models ----------
local root = ac.findNodes('carsRoot:yes')
local all, spare, shown = {}, {}, {}  -- every loaded model; loaded models nobody uses now, by file; the model of each vehicle
local NEAR, ROLL, FAR = 35, 60, 110  -- metres: the finest level ends, wheels stop rolling and the still ones of the body show, the coarsest level starts. Only this script switches them, never distances stored in a file.
local LAMPS = {brake = {car = 'brake_?', bus = 'freio', light = rgb(3, .3, .2)}, tail = {car = 'tail_?', bus = 'lanterna', light = rgb(1, .1, .07)}, lamp = {car = 'lamp_?', bus = 'farol', light = rgb(3, 3, 2.7)},
  left = {car = 'turn_left_?', bus = 'seta_e', light = rgb(2, 1, .15)}, right = {car = 'turn_right_?', bus = 'seta_d', light = rgb(2, 1, .15)}}
local function load(kind, file)
  local node = root:createBoundingSphereNode('sjc_vehicle', models[kind].length / 2 + 2); local d = {node = node, file = file, bus = models[kind].bus, level = {}, wheels = {}, fine = {}, spin = 0, steer = 0, was = {}}
  if d.bus then
    for n, tail in ipairs({'', '_b', '_c'}) do d.level[n] = node:createNode('level', false); d.level[n]:loadKN5(__dirname .. '/cars/' .. file .. tail .. '.kn5') end
  else local body = node:loadKN5(__dirname .. '/cars/' .. file .. '.kn5'); for n = 1, 3 do d.level[n] = body:findNodes('level_' .. n - 1) end end
  d.still = node:findMeshes(d.bus and 'rodas' or 'rims_1')
  -- Each wheel hangs on a node made here. Left front, right front, left rear, right rear.
  for n = 1, 4 do local m, rear = models[kind], n > 2; local w = node:createNode('wheel', false); w:loadKN5(__dirname .. '/cars/' .. m.wheels[rear and 2 or 1] .. '.kn5'); d.fine[n] = {w:findMeshes('wheel_0'), w:findMeshes('wheel_1')}
    w:setPosition(vec3((n % 2 == 1 and 1 or -1) * (rear and m.track_rear or m.track), m.wheel, (rear and -.5 or .5) * m.axles)); d.wheels[n] = w end
  for name, l in pairs(LAMPS) do  -- a lamp is a lit patch over the painted one: shown when it is on
    d[name] = node:findMeshes(d.bus and l.bus or l.car); if d.bus then d[name]:ensureUniqueMaterials():setMaterialProperty('ksEmissive', l.light) end; d[name]:setVisible(false)
  end
  all[#all + 1] = d; return d
end
local function switch(d, name, on) on = on and true or false; if d.was[name] ~= on then d.was[name] = on; d[name]:setVisible(on) end end
local function take(i)
  local kind = E.model[i]; local files = models[kind].files; local file = files[math.random(#files)]
  for _, f in ipairs(files) do if spare[f] and #spare[f] > 0 and not (spare[file] and #spare[file] > 0) then file = f end end  -- rather another colour than loading a model on the way
  local s = spare[file]
  local d = s and table.remove(s) or load(kind, file); d.born = E.born[i]; for name in pairs(LAMPS) do switch(d, name, false) end; d.node:setVisible(true):clearMotion(); shown[i] = d; return d
end
local function give_back(i) local d = shown[i]; d.node:setVisible(false); local s = spare[d.file]; if not s then s = {}; spare[d.file] = s end; s[#s + 1] = d; shown[i] = nil end

-- All models now, as loading one while driving makes the picture hang for a moment: every colour once, and of each kind as many as are ever likely to be out at the same time.
do local total = 0; for _, m in ipairs(models) do total = total + m.share end
  for kind, m in ipairs(models) do local usual = m.share / total * (settings.VEHICLES + 20)
    for n = 1, math.max(#m.files, math.ceil(usual + 2.5 * math.sqrt(usual))) do local f = m.files[(n - 1) % #m.files + 1]; local d = load(kind, f); d.node:setVisible(false); local s = spare[f] or {}; spare[f] = s; s[#s + 1] = d end
  end
end

-- ---------- collisions ----------
local player = {}
-- A few solid boxes follow the nearest vehicles. They stand still for the physics until something touches them; from then on the box moves the vehicle.
local bodies = {}
if settings.COLLISIONS then for n = 1, 16 do bodies[n] = {} end end
local function release(b) if b.body then b.body:setInWorld(false):dispose() end; b.body, b.i, b.hit = nil, nil, nil end
local function finite(v) return v == v and math.abs(v) < 1e6 end
local pos, look, up = vec3(), vec3(), vec3(0, 1, 0)
local last = vec3(1e9, 0, 0)
-- near: {i, d = metres to the middle of the player's car}, nearest first
local function collisions(near, dt)
  local p, v = me.position, me.velocity; local moved = math.sqrt((p.x - last.x) ^ 2 + (p.z - last.z) ^ 2); last:set(p.x, p.y, p.z)
  if moved > 1 + 2 * dt * math.sqrt(v.x * v.x + v.z * v.z) then for _, b in ipairs(bodies) do release(b) end; return end  -- put somewhere else, perhaps into another vehicle
  local rank, has = {}, {}; for n, c in ipairs(near) do rank[c.i] = n end
  for _, b in ipairs(bodies) do if b.i then
    if not E.active[b.i] or E.born[b.i] ~= b.born or not b.hit and not rank[b.i] then release(b) else has[b.i] = true end
  end end
  for n, c in ipairs(near) do local i = c.i; local m = models[E.model[i]]
    if n > #bodies then break end
    if not has[i] and not E.wreck[i] and c.d > (m.length + player.length) / 2 + 2 then  -- never appear where the player's car is, however long the vehicle
      local free; for _, b in ipairs(bodies) do if not b.i then free = b; break elseif not b.hit and (not free or rank[b.i] > rank[free.i]) then free = b end end
      if not free or free.i and rank[free.i] < n then break end
      if free.i then has[free.i] = nil; release(free) end
      local low, tall = m.length > 6 and .3 or .16, m.height or m.bus and 3.2 or m.length > 6 and 3 or 1.45; local middle = m.nose + m.axles / 2 - m.length / 2
      free.i, free.born, free.fresh = i, E.born[i], true; has[i] = true
      free.body = physics.RigidBody({physics.Collider.Box(vec3(m.width, tall - low, m.length), vec3(0, (tall + low) / 2, middle))}, m.bus and 11000 or m.length > 6 and 5500 or 1150, vec3(0, tall * .4, middle), true, false)
    end
  end
  for _, b in ipairs(bodies) do if b.i then
    if not b.hit and not b.fresh and not b.body:isSemiDynamic() then b.hit = true; E.stop_for_good(b.i) end
    if not b.hit then
      local x, y, z, dx, dy, dz = E.pose(b.i)
      if finite(x) and finite(y) and finite(z) then b.body:setTransformation(mat4x4.look(pos:set(x, y, z), look:set(dx, dy, dz), up), not b.fresh); if b.fresh then b.body:setInWorld(true); b.body:setSemiDynamic(true, true); b.fresh = nil end end
    end
  end end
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

-- ---------- wheels ----------
-- spin: how far it has rolled forwards; steer: turned to the left; g: 1 on the left side, -1 on the right, where the same model is turned round. x to the left, y up, z ahead.
local function roll(w, spin, steer, g)
  local s, c, a, b = math.sin(steer), math.cos(steer), math.sin(spin), math.cos(spin); w:setOrientation(look:set(g * s * b, -g * a, g * c * b), pos:set(s * a, b, c * a))
end

-- Twice per session, a second apart: what the game itself knows of a wheel near by, for custom_shaders_patch.log. The numbers must differ when the vehicle moves.
local told, tell_at, tell_of = 0, 5, nil
local function tell(i, d)
  if told > 1 or sim.gameTime < tell_at or told == 1 and d ~= tell_of or E.v[i] < 1 then return end
  tell_of, told, tell_at = d, told + 1, sim.gameTime + 1; local w = d.wheels[1]; local m, u = w:getWorldTransformationRaw(), w:getUp()
  ac.log(string.format('SJC wheel %d: %s, %.1f m/s, spin %.2f, steer %.2f, up %.2f %.2f %.2f, world up %.2f %.2f %.2f, nodes %d, tyres %d and %d, still wheels %d', told, d.file, E.v[i], d.spin, d.steer, u.x, u.y, u.z, m.up.x, m.up.y, m.up.z, #w, #d.fine[1][1], #d.fine[1][2], #d.still))
end

-- ---------- every frame ----------
local started = false
function script.update(dt)
  if sim.isPaused or sim.isReplayActive then return end
  local c, l = sim.cameraPosition, sim.cameraLook; E.camera(c.x, c.z, l.x, l.z)
  player.x, player.z, player.dx, player.dz, player.vx, player.vz, player.length, player.width = me.position.x, me.position.z, me.look.x, me.look.z, me.velocity.x, me.velocity.z, math.max(me.aabbSize.z, 3.5), math.max(me.aabbSize.x, 1.6)
  E.player(player)
  if not started then started = true; E.fill(settings.VEHICLES, true) else E.fill(settings.VEHICLES) end
  local now, frame = clock(), dt; dt = math.min(dt, .1); if dt > .05 then E.step(dt / 2, now); dt = dt / 2 end; E.step(dt, now)
  local night, blink, near, close = sim.timeHours < 6 or sim.timeHours >= 18, sim.gameTime % .8 < .4, {}, {}
  for i = 1, E.count do
    local d = shown[i]; if d and (not E.active[i] or d.born ~= E.born[i]) then give_back(i); d = nil end
    if E.active[i] then
      d = d or take(i); local x, y, z, dx, dy, dz = E.pose(i); local solid = E.wreck[i] and body_of(i)
      if solid then d.node:setTransformationFrom(solid) else d.node:setPosition(pos:set(x, y, z)):setOrientation(look:set(dx, dy, dz), up) end
      local far = math.sqrt((x - c.x) ^ 2 + (z - c.z) ^ 2); local to_me = math.sqrt((x - me.position.x) ^ 2 + (z - me.position.z) ^ 2)
      if to_me < 45 then near[#near + 1] = {i = i, d = to_me} end; if far < 80 then close[#close + 1] = {i = i, d = far} end
      local n, rolls = far < NEAR and 1 or far < FAR and 2 or 3, far < ROLL
      if d.n ~= n then d.n = n; for k = 1, 3 do d.level[k]:setVisible(k == n) end; for k = 1, 4 do d.fine[k][1]:setVisible(n == 1); d.fine[k][2]:setVisible(n > 1) end end
      local turn = far < 110 and E.turning(i) or 0
      if d.roll ~= rolls then d.roll = rolls; d.still:setVisible(not rolls); for k = 1, 4 do d.wheels[k]:setVisible(rolls) end end
      if d.roll then
        d.spin = (d.spin + E.v[i] * frame / models[E.model[i]].wheel) % (2 * math.pi); if not E.wreck[i] then d.steer = d.steer + (E.steer(i) - d.steer) * math.min(1, 8 * frame) end
        for k = 1, 4 do roll(d.wheels[k], d.spin, k < 3 and d.steer or 0, k % 2 == 1 and 1 or -1) end; if told < 2 then tell(i, d) end
      end
      switch(d, 'brake', far < 110 and (E.a[i] < -.6 or E.v[i] < .2)); switch(d, 'left', far < 110 and blink and (turn == 1 or E.wreck[i])); switch(d, 'right', far < 110 and blink and (turn == -1 or E.wreck[i]))
      switch(d, 'tail', night); switch(d, 'lamp', night)
      if E.wreck[i] and far > 60 and not E.in_sight(x, z, 250) then E.remove(i) end
    end
  end
  local function nearest(a, b) return a.d < b.d end
  if #bodies > 0 then table.sort(near, nearest); collisions(near, frame) end
  table.sort(close, nearest); sounds(close)
end
ac.onRelease(function() for _, b in ipairs(bodies) do release(b) end; for _, v in ipairs(voices) do v.car:dispose(); v.bus:dispose() end; for _, d in ipairs(all) do d.node:dispose() end end)
