
-- added by tools/game.sh for a test run only. It must never move the car: that jerks the steering wheel. It shows each view of the list with a free camera, saves a picture and measures the frame rate
local V, OUT = dofile_views, out_folder
local up, t, k, n, sum, low, cam = script.update, -10, 0, 0, 0, 999, nil
function script.update(dt)
  up(dt); t = t + dt
  if k == 0 and t > 0 then pcall(ac.setAppsHidden, true); k, t = 1, 99 end
  if k == 0 or k > #V + 1 then return end
  if t > 90 then
    local v = V[k]; if not v then return end
    cam = cam or ac.grabCamera('test views'); if not cam then return end
    local y = v.y
    local a = math.rad(v.heading); local look = vec3(math.sin(a), v.pitch or 0, -math.cos(a)):normalize(); local side = vec3():setCrossNormalized(look, vec3(0, 1, 0))
    cam.transform.position:set(vec3(v.x, y, v.z)); cam.transform.look:set(look); cam.transform.side:set(side); cam.transform.up:set(vec3():setCrossNormalized(side, look)); cam.fov = v.fov; cam.ownShare = 1
    t, n, sum, low = 0, 0, 0, 999
  elseif t > 5 and t < 8 then n, sum, low = n + 1, sum + dt, math.min(low, 1 / dt)
  elseif t > 8 and t < 50 then ac.makeScreenshot(OUT .. k .. '.jpg', ac.ScreenshotFormat.JPG, function(e) ac.log('SJCSHOT ' .. k .. ' ' .. tostring(e)) end); ac.log(string.format('SJCFPS %d %.0f %.0f', k, n / sum, low)); t = 60
  elseif t > 61.5 and t < 90 then k = k + 1; t = 99; if k > #V then ac.log('SJCDONE'); k = 1e9 end end
end
