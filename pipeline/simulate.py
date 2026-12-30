"""Run the real traffic engine on our lane graph outside the game and look for trouble.

Usage: python pipeline/simulate.py D:/ac-sjc/build/slice ENGINE_DIR [x z] [seconds]
ENGINE_DIR is the São Paulo release's extension/lua/new-modes/sp_transito_livre.
"""
import math, sys, time
from collections import Counter
from pathlib import Path

from lupa import luajit21 as lj

out, engine = Path(sys.argv[1]), Path(sys.argv[2])
x, z = (float(v) for v in sys.argv[3:5]) if len(sys.argv) > 4 else (0.0, 0.0)
seconds = float(sys.argv[5]) if len(sys.argv) > 5 else 120
malha = next(p for p in (out / "malha.bin", out) if p.is_file())
lua = lj.LuaRuntime(encoding=None)
lua.execute(f"package.path = '{engine.as_posix()}/?.lua;' .. package.path".encode())
run = lua.eval(b"""function(raw, x, z, seconds, tick)
  local Motor, modelos = require('motor'), require('dados_modelos')
  local G = Motor.ler(raw); local m = Motor.novo(G, modelos, {n = 600, semente = 7})
  m.ajusta{alvo = 160, espaco = 60, ritmo = 1, nervoso = .3, chuva = 0}
  local k, best = 1, 1e18; for q = 1, #G.nx do local d = (G.nx[q] - x) ^ 2 + (G.nz[q] - z) ^ 2; if d < best then k, best = q, d end end
  local px, py, pz, dx, dz = G.nx[k], G.ny[k], G.nz[k], G.tx[k], G.tz[k]
  m.camera(px, py + 1, pz, dx, dz); m.jogador(px, py - 50, pz, dx, dz, 0, 0, 2, .9); m.povoa()
  local N, dt, t = m.N, 1 / 30, 0; local still, red, hits, jumps, worst, sum, cnt = {}, 0, 0, 0, 0, 0, 0; local lx, lz, lg = {}, {}, {}
  local spots = {}
  for i = 1, N do still[i] = 0 end
  while t < seconds do
    m.camera(px, py + 1, pz, dx, dz); m.passo(dt, 36000 + t, 1); t = t + dt
    for i = 1, N do if m.ativo[i] == 1 then
      if m.x[i] ~= m.x[i] then error('position is not a number') end
      if lg[i] == m.ger[i] then local d = math.sqrt((m.x[i] - lx[i]) ^ 2 + (m.z[i] - lz[i]) ^ 2); if d > m.v[i] * dt + .6 then jumps = jumps + 1 end end
      lx[i], lz[i], lg[i] = m.x[i], m.z[i], m.ger[i]
      sum, cnt = sum + m.v[i], cnt + 1
      if m.v[i] < .3 then still[i] = still[i] + dt; if still[i] > worst then worst = still[i] end; if still[i] > 75 and still[i] - dt <= 75 then spots[#spots + 1] = {m.x[i], m.z[i]} end else still[i] = 0 end
    else still[i] = 0 end end
    if math.floor(t) ~= math.floor(t - dt) and math.floor(t) % 5 == 0 then
      for i = 1, N do if m.ativo[i] == 1 then for j = i + 1, N do if m.ativo[j] == 1 then
        local ex, ez = m.x[i] - m.x[j], m.z[i] - m.z[j]; if ex * ex + ez * ez < 1.6 and math.abs(m.y[i] - m.y[j]) < 2 then hits = hits + 1 end end end end end
    end
  end
  local n = 0; for i = 1, N do n = n + m.ativo[i] end
  return n, sum / math.max(cnt, 1) * 3.6, worst, #spots, hits, jumps, px, pz, spots
end""")
t0 = time.time()
n, kmh, worst, stuck, hits, jumps, px, pz, spots = run(malha.read_bytes(), x, z, seconds, None)
print(f"around ({px:.0f}, {pz:.0f}) for {seconds:.0f} s: {n} cars, mean {kmh:.0f} km/h, longest wait {worst:.0f} s, {stuck} waits over 75 s, {hits} overlaps seen, {jumps} jumps ({time.time() - t0:.0f} s to run)")
for _, s in list(spots.items())[:6]:
    print(f"   stuck at ({s[1]:.0f}, {s[2]:.0f})")
