---
name: traffic
description: Use when changing the project's own traffic in the São José dos Campos map - how vehicles drive, give way or obey lights, adding a vehicle, or building, testing and installing the traffic mode.
---

# Work on the traffic

**Never read the São Paulo traffic mode** (`sp_transito_livre`, `sjc_*_livre` folders). It has no licence. Ours was written without it, with one exception: on 2 January 2027 the owner of this project asked to look up how it turns its wheels. Only that was read (wheels are nodes the script turns, near and far models are switched by the script), and our code for it is our own. Sources we may use: the script kit that comes with the Custom Shaders Patch (`extension/internal/lua-sdk/ac_new_modes/lib.lua`) and published traffic models.

| File | Job |
|---|---|
| `pipeline/streets.py` | writes lanes, joins, lights and the places where lanes cross, merge or part |
| `traffic/engine.lua` | decides how every vehicle drives; knows nothing of the game |
| `traffic/mode.lua` | shows the vehicles in the game: models, lights, sound, collisions |
| `pipeline/cars.py`, `pipeline/car_models.py`, `pipeline/buses.py` | the vehicles: builder, one entry per car, buses; `cars.py` also writes `traffic/vehicles.lua` with their sizes |
| `pipeline/share.py` | puts the mode together and refuses any file of the São Paulo release |

## Steps

1. Change one thing in the engine.
2. `bash tools/traffic.sh centro build` (about a minute, without the game). `SPOTS="X,Z X,Z"` chooses other places.
3. Read the result and compare it with the numbers from before the change:
   - `jumps` must be 0, and nobody may drive into the parked player.
   - `pairs touched`: a few, for a second at most each. The places are printed.
   - `removed as stuck`: 0 to 4 in five minutes. More means a junction locks up. `longest wait` cannot show it: whoever stands for 60 s out of sight is taken away.
   - `standing on zebras`: under 150 s. Nobody drives onto a zebra without room behind it; the crossings come from the same list that paints them.
   - One run is luck. Try other starting numbers before believing an improvement.
   - wheels: 0 frames backwards, and the front wheels turn into the bend.
   - no mesh with stored distances (`lod_in`, `lod_out`): only `mode.lua` switches near and far models. With stored distances the still wheels of the far model covered the turning ones, and two releases passed every test with wheels that stood still.
   - after a drive, `SJC wheel 1` and `SJC wheel 2` in `Documents/Assetto Corsa/logs/custom_shaders_patch.log` tell what the game itself knows of a wheel near by; the `up` numbers must differ.
4. `bash tools/traffic.sh centro install` once the area itself has been built and installed. The player starts it.

Look for the cause in the map first: two lanes that touch at a join, or a missing light, look like bad driving. Lamps and drivers share one clock, the track condition `SJC_CLOCK`.

## Add a vehicle

Use the `design-car` skill, then run the traffic tests here.

## Collisions

They are on (`COLLISIONS` in `traffic/settings.ini`). A hit reaches the steering wheel. Keep these rules, all checked by `tools/mode_test.py`: a body appears only with 2 m between the two vehicles, lengths included; the nearest vehicles get the 16 bodies; when the player's car is put somewhere else every body leaves in that frame; no position may be anything but a finite number.

"Passes the tests" is not "works in the game". Say which of the two you know.
