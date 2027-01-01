-- City traffic on a lane map (streets.txt, written by pipeline/streets.py). Plain Lua without any call to the game, so that tools/drive_test.py can run it too.
--
-- How a driver decides, every step:
--   1. keep a distance to whoever is ahead: the Intelligent Driver Model of Treiber, Hennecke and Helbing (2000)
--   2. stop at red, and at yellow when there is room to
--   3. where lanes share space (a "zone"), wait until the way is free and give way to the busier road
--      beside a bus or truck in a tight bend: stay behind it, it needs part of the lane next to it
--   4. do not enter a crossing without room to leave it again, and never stop on a zebra
-- The position of a vehicle is its front bumper, in metres along its lane. Lists are per vehicle, index i.
local Engine = {}
local min, max, sqrt, floor, huge = math.min, math.max, math.sqrt, math.floor, math.huge

-- Traffic lights: one clock for the whole city, in seconds. The lamps of the track count the same way (CLOCK in pipeline/export.py).
Engine.PERIOD = 90
local GREEN, YELLOW = {{0, 46}, {52, 84}}, 4
function Engine.light(phase, t)
  local from, to = GREEN[phase][1], GREEN[phase][2]; t = t % Engine.PERIOD
  return t >= from and t < to and 'green' or t >= to and t < to + YELLOW and 'yellow' or 'red'
end

function Engine.read(text)
  local map = {}
  for name, body in text:gmatch('([%w_]+) = ([^\n]*)') do local t, n = {}, 0; for w in body:gmatch('%S+') do n = n + 1; t[n] = tonumber(w) end; map[name] = t end
  return map
end

-- models: list of {length, width, axles (distance between them), nose (front bumper to front axle), share, pull (m/s²), pace (factor on speed)}
function Engine.new(M, models, count, seed)
  math.randomseed(seed or 1)
  local E = {map = M, count = count, active = {}, born = {}, model = {}, lane = {}, s = {}, v = {}, a = {}, still = {}, wreck = {}, ran_red = 0, removed_stuck = 0}
  local active, lane, S, V, A, still, born = E.active, E.lane, E.s, E.v, E.a, E.still, E.born
  local ahead, behind, len, nose, axles, wide, pace, reach, pull = {}, {}, {}, {}, {}, {}, {}, {}, {}  -- planned lanes, lanes left behind, and what the driver is like
  local held, barrier, leader, red = {}, {}, {}, {}  -- waits at a zone; distance to a red light; who is ahead; stands in the queue of a red light
  for i = 1, count do active[i], born[i], ahead[i], behind[i], held[i], still[i], V[i], A[i], S[i] = false, 0, {}, {}, false, 0, 0, 0, 0 end
  local L, first, X, Y, Z, TX, TZ, SP = M.length, M.first, M.x, M.y, M.z, M.tx, M.tz, M.speed
  local total = 0; for _, m in ipairs(models) do total = total + m.share end

  -- who is on, or about to enter, each lane: pairs of vehicle and the position of its front on that lane
  local who, busy = {}, {}; for l = 1, #L do who[l] = {n = 0} end
  local function note(l, i, p) local w = who[l]; if w.n == 0 then busy[#busy + 1] = l end; w[w.n + 1], w[w.n + 2] = i, p; w.n = w.n + 2 end

  local function point(l, p)
    local n = first[l + 1] - first[l] - 1; local f = min(max(p / L[l], 0), 1) * n; local k = min(floor(f), n - 1); f = f - k; k = first[l] + k
    local h = L[l] / n; local f2, f3 = f * f, f * f * f; local a, b, c, d = 2 * f3 - 3 * f2 + 1, (f3 - 2 * f2 + f) * h, 3 * f2 - 2 * f3, (f3 - f2) * h
    return a * X[k] + b * TX[k] + c * X[k + 1] + d * TX[k + 1], Y[k] + (Y[k + 1] - Y[k]) * f, a * Z[k] + b * TZ[k] + c * Z[k + 1] + d * TZ[k + 1]
  end
  local function speed(l, p)
    local n = first[l + 1] - first[l] - 1; local f = min(max(p / L[l], 0), 1) * n; local k = min(floor(f), n - 1); f = f - k; k = first[l] + k
    return SP[k] + (SP[k + 1] - SP[k]) * f
  end
  local function along(i, d)  -- the point d metres from the front of vehicle i: behind it, or ahead when negative
    local l, p = lane[i], S[i] - d; local b = behind[i]; local k = 0
    while p < 0 and b[k + 1] do k = k + 1; l = b[k]; p = p + L[l] end
    local h = ahead[i]; k = 1
    while p > L[l] and h[k + 1] do p = p - L[l]; k = k + 1; l = h[k] end
    return point(l, p)
  end
  E.along = along
  -- middle between the axles, and the direction the vehicle points to
  function E.pose(i)
    local x1, y1, z1 = along(i, nose[i]); local x0, y0, z0 = along(i, nose[i] + axles[i]); local dx, dy, dz = x1 - x0, y1 - y0, z1 - z0; local d = sqrt(dx * dx + dy * dy + dz * dz)
    if d < .1 then return x1, y1, z1, 0, 0, 1 end
    return (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, dx / d, dy / d, dz / d
  end

  -- how far the front wheels are turned: angle from where the vehicle points to where its lane goes at the front axle, left positive
  function E.steer(i)
    local _, _, _, dx, _, dz = E.pose(i); local x1, _, z1 = along(i, nose[i] - .5); local x0, _, z0 = along(i, nose[i] + .5); local tx, tz = x1 - x0, z1 - z0
    if tx * tx + tz * tz < .01 then return 0 end
    return max(-.6, min(.6, math.atan2(tx * dz - tz * dx, tx * dx + tz * dz)))
  end

  local function choose(l)
    local r, a, b = math.random(), M.next_first[l], M.next_first[l + 1] - 1
    for k = a, b do r = r - M.next_share[k]; if r <= 0 then return M.next_lane[k] end end
    return M.next_lane[b]
  end

  -- places to appear: points of ordinary lanes, by squares of 50 m
  local CELL, cells = 50, {}
  for l = 1, #L do if M.inside[l] == 0 and L[l] > 16 then for p = 14, L[l] - 2, 8 do
    local x, _, z = point(l, p); local key = floor(x / CELL) * 100000 + floor(z / CELL); local c = cells[key]; if not c then c = {}; cells[key] = c end
    c[#c + 1] = l; c[#c + 1] = p
  end end end
  local eye = {x = 0, z = 0, dx = 0, dz = 1}; local me
  function E.camera(x, z, dx, dz) eye.x, eye.z, eye.dx, eye.dz = x, z, dx, dz end
  -- the player's car: middle, direction, size and velocity; nil when there is none
  function E.player(p) me = p end
  local function in_sight(x, z, far) local dx, dz = x - eye.x, z - eye.z; local d = sqrt(dx * dx + dz * dz); return d < 45 or d < far and (dx * eye.dx + dz * eye.dz) > .35 * d, d end

  E.far = 480  -- metres around the camera that are kept busy
  function E.add(anywhere)
    local i; for k = 1, count do if not active[k] then i = k; break end end; if not i then return end
    local turn, d = math.random() * 2 * math.pi, sqrt(math.random()) * E.far; local x, z = eye.x + math.cos(turn) * d, eye.z + math.sin(turn) * d
    local c = cells[floor(x / CELL) * 100000 + floor(z / CELL)]; if not c then return end
    local k = math.random(#c / 2) * 2 - 1; local l, p = c[k], c[k + 1]; x, _, z = point(l, p)
    if not anywhere then local seen = in_sight(x, z, 250); if seen then return end end
    if M.stop[l] > 0 and L[l] - p < 35 then return end  -- it would meet a red light at full speed
    if me and (x - me.x) ^ 2 + (z - me.z) ^ 2 < 40 ^ 2 then return end
    local r, kind = math.random() * total, #models; for n, m in ipairs(models) do r = r - m.share; if r <= 0 then kind = n; break end end
    local m = models[kind]; if p < m.length + 1 then return end
    for k = 1, count do if active[k] then local qx, _, qz = along(k, len[k] / 2); if (qx - x) ^ 2 + (qz - z) ^ 2 < (9 + (len[k] + m.length) / 2) ^ 2 then return end end end
    E.wreck[i] = nil; red[i], leader[i] = false, 0; active[i], born[i], E.model[i], lane[i], S[i], still[i], held[i] = true, born[i] + 1, kind, l, p, 0, false
    len[i], nose[i], axles[i], wide[i], pull[i] = m.length, m.nose, m.axles, m.width, (m.pull or 1.6) * (.85 + .3 * math.random())
    pace[i] = (m.pace or 1) * (.85 + .25 * math.random()); reach[i] = 1.1 + .6 * math.random(); V[i], A[i] = speed(l, p) * pace[i] * .8, 0
    ahead[i] = {l}; behind[i] = {}
    return i
  end
  E.leader = leader
  function E.remove(i) active[i] = false end
  E.in_sight = in_sight
  -- a vehicle that was hit stays where it is, and the others wait behind it
  function E.stop_for_good(i) E.wreck[i] = true; V[i], A[i] = 0, 0 end
  -- which way vehicle i is about to turn: 1 left, -1 right, 0 straight on
  function E.turning(i)
    local off = -S[i]
    for _, l in ipairs(ahead[i]) do
      if off > 30 then return 0 end
      if M.inside[l] == 1 then local a, b = first[l], first[l + 1] - 1; local c = TZ[a] * TX[b] - TX[a] * TZ[b]; if c > .5 then return 1 elseif c < -.5 then return -1 end end
      off = off + L[l]
    end
    return 0
  end

  -- Zones ahead of one driver, nearest first: distance to its start and end, kind, and whether the way is free
  local z0, z1, zk, zfree = {}, {}, {}, {}

  function E.step(dt, clock)
    for k = #busy, 1, -1 do who[busy[k]].n = 0; busy[k] = nil end
    for i = 1, count do if active[i] then  -- plan the lanes ahead, and tell everybody where this vehicle is and will be
      local h, v = ahead[i], V[i]; local look = min(95, max(32, v * v / 3.5 + 22)); local off, k = -S[i], 1; barrier[i] = huge
      while true do
        local l = h[k]; if not l then l = choose(h[k - 1]); h[k] = l end
        note(l, i, -off)
        local phase = M.stop[l]; local line = off + L[l] - .6
        if phase > 0 and line > 0 then
          local lamp = Engine.light(phase, clock)
          if lamp == 'red' and v * v / (2 * line) < 7 or lamp == 'yellow' and v * v / (2 * line) < 3 then barrier[i] = line; break end
        end
        off = off + L[l]; k = k + 1; if off > look then break end
      end
      local b, p = behind[i], S[i]
      for k = 1, #b do p = p + L[b[k]]; if p - len[i] > L[b[k]] then for q = #b, k, -1 do b[q] = nil end break end; note(b[k], i, p) end
    end end

    for i = 1, count do if active[i] and not E.wreck[i] then
      local v, h = V[i], ahead[i]; local look = min(95, max(32, v * v / 3.5 + 22)); local want = max(1.5, speed(lane[i], S[i] + v * .4) * pace[i])
      -- whoever is ahead on the planned lanes
      local gap, vl, who_ahead = huge, 0, 0; local off = -S[i]; local nz = 0
      for k = 1, #h do local l = h[k]; if off > look then break end
        local w = who[l]
        for q = 1, w.n, 2 do local o, p = w[q], w[q + 1]; if o ~= i and p > 0 and (p + off > 0 or p + off == 0 and o > i) then local g = off + p - len[o]; if g < gap then gap, vl, who_ahead = g, V[o], o end end end
        off = off + L[l]
      end
      local room = vl < 2 and gap or huge; room = min(room, barrier[i])
      -- zones
      off = -S[i]; local patience = still[i]
      for k = 1, #h do local l = h[k]; if off > look or off > barrier[i] then break end
        for q = M.zone_first[l], M.zone_first[l + 1] - 1 do local d0, d1 = off + M.zone_from[q], off + M.zone_to[q]
          if d1 > 0 and d0 < look and M.zone_kind[q] == 5 then nz = nz + 1; z0[nz], z1[nz], zk[nz], zfree[nz] = d0, d1, 5, true
          elseif d1 > 0 and d0 < look then
            local beside = M.zone_kind[q] == 4; local kind, rank, b0, b1 = beside and 1 or M.zone_kind[q], M.zone_rank[q], M.zone_other_from[q], M.zone_other_to[q]; local free = true; local w = who[M.zone_lane[q]]
            local leave = (sqrt(v * v + 3 * max(0, kind == 2 and d0 + 3 or d1 + len[i])) - v) / 1.5  -- seconds until this vehicle is through, or has merged: who comes behind then keeps its distance
            for e = 1, w.n, 2 do local o, p = w[e], w[e + 1]
              if o ~= i and (not beside or len[i] > 6.5 or len[o] > 6.5) then local vo, rear = V[o], p - len[o]
                if p > b0 and rear < b1 then  -- it is in there
                  if kind == 1 then if d0 > 0 then free = false end
                  elseif d0 > 0 or p - b0 > -d0 or p - b0 == -d0 and o > i then local g = d0 + rear - b0; if g < gap then gap, vl, who_ahead = g, vo, o end end
                elseif p <= b0 and kind < 3 and d0 > 0 then local d = b0 - p
                  if d < vo * vo / 7 and rank > 0 and d < 6 then free = false  -- it cannot stop any more
                  elseif (rank < 0 or rank == 0 and (d < d0 - .5 or d <= d0 + .5 and o < i)) and not held[o] and patience < 40 then
                    local arrive, gone = d / max(vo, 3), (b1 - p + len[o]) / max(vo, 3)
                    if arrive < leave + (patience > 12 and -.5 or 1) and gone > d0 / max(v, 1) - .5 then free = false end
                  end
                end
              end
            end
            if kind == 1 and not beside and d0 > 0 and room < d1 + len[i] + .5 then free = false end
            nz = nz + 1; z0[nz], z1[nz], zk[nz], zfree[nz] = d0, d1, beside and 4 or kind, free
          end
        end
        off = off + L[l]
      end
      -- a zebra: only with room for the whole vehicle behind it, also once whoever is ahead has braked
      local before_red = false
      for n = 1, nz do if zk[n] == 5 and z0[n] > 0 then local need = z1[n] + len[i]
        if barrier[i] - .8 < need then zfree[n] = false; before_red = before_red or z0[n] < 9 elseif gap + vl * vl / 4.4 - 2.6 < need then zfree[n] = false end
      end end
      -- the first zone that is not free: wait where the vehicle blocks no other crossing
      local halt = barrier[i]; held[i] = false
      for n = 1, nz do if not zfree[n] then
        local at = z0[n]; for q = n - 1, 1, -1 do if (zk[q] == 1 and z1[q] + len[i] > at or zk[q] == 5 and z0[q] > .2 and z1[q] + len[i] > at - .8) and z0[q] < at then at = z0[q] end end
        if at <= .2 then at = z0[n] end
        if v * v / (2 * max(at, .1)) < 6 then if at < halt then halt = at; held[i] = v < .5 end; break end
      end end
      -- the player's car: the first point of the planned way that it covers, or soon will
      if me then local px, pz = me.x, me.z; local x, _, z = along(i, 0)
        if (x - px) ^ 2 + (z - pz) ^ 2 < 70 ^ 2 then
          local vp = sqrt(me.vx * me.vx + me.vz * me.vz); local front = me.length / 2 + (v < 3 and vp * 2.5 or vp * .3); local back = me.length / 2; local side = (me.width + wide[i]) / 2 + .35
          for d = .5, min(look, 50), 1.5 do local qx, _, qz = along(i, -d); local ex, ez = qx - px, qz - pz; local f, r = ex * me.dx + ez * me.dz, ex * me.dz - ez * me.dx
            if f < front and f > -back and r < side and r > -side then
              local g = d - .5; if g < gap then local ax, _, az = along(i, -d - 1); gap = g; vl = max(0, me.vx * (ax - qx) + me.vz * (az - qz)) end; break
            end
          end
        end
      end
      leader[i] = gap < 9 and who_ahead or 0; red[i] = barrier[i] < 9 or before_red or leader[i] > 0 and red[leader[i]] or false
      -- Intelligent Driver Model, once for the vehicle ahead and once for the place to stop
      local p, calm = pull[i], 2.2; local acc = p * (1 - (v / want) ^ 4); if v > want then acc = max(acc, -calm) end
      if gap < huge then local g = max(gap, .1); local s = 2 + max(0, v * reach[i] + v * (v - vl) / (2 * sqrt(p * calm))); acc = min(acc, p * (1 - (v / want) ^ 4 - (s / g) ^ 2)) end
      if halt < huge then local g = max(halt, .1); local s = .6 + max(0, v * .6 + v * v / (2 * sqrt(p * calm))); acc = min(acc, p * (1 - (s / g) ^ 2)) end
      A[i] = max(-8, min(p, acc))
    end end

    for i = 1, count do if active[i] then
      local v = max(0, V[i] + A[i] * dt); local move = (V[i] + v) / 2 * dt; V[i] = v; S[i] = S[i] + move
      still[i] = red[i] and 0 or v < .3 and still[i] + dt or v > 2 and 0 or still[i]
      local h, b = ahead[i], behind[i]
      while S[i] > L[lane[i]] do
        local l = lane[i]; if M.stop[l] > 0 and Engine.light(M.stop[l], clock) == 'red' then E.ran_red = E.ran_red + 1 end
        S[i] = S[i] - L[l]; table.insert(b, 1, l); table.remove(h, 1); if not h[1] then h[1] = choose(l) end; lane[i] = h[1]
      end
      local x, _, z = along(i, 0); local seen, d = in_sight(x, z, 200)
      if d > E.far + 60 then active[i] = false elseif still[i] > 60 and not seen then active[i] = false; E.removed_stuck = E.removed_stuck + 1 end
    end end
  end
  -- keep `target` vehicles around the camera; anywhere: also in plain sight, for the start
  function E.fill(target, anywhere) local n = 0; for i = 1, count do if active[i] then n = n + 1 end end
    for _ = 1, anywhere and target * 40 or 4 do if n >= target then break end; if E.add(anywhere) then n = n + 1 end end; return n end
  return E
end

return Engine
