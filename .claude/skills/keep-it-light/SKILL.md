---
name: keep-it-light
description: Use when the São José dos Campos map is slow, stutters or drops frames (fps), before and after adding many objects, vehicles or textures, after making the map larger, or when a build runs out of memory.
---

# Keep the map light

What costs time, in order of weight:

1. **Pieces.** Every separate mesh in view costs the processor the same, large or small. Stutter came from here. Keep `tools/weight.py` at about 1,300 or fewer pieces from any street.
2. **Shadow casters** within some 250 m. Small and flat things should not cast a shadow; those far away cost little, as the game draws shadows near the camera only.
3. **Texture memory.** Loading it causes hitches.
4. **Triangles.** Hardly matter: 25 % more triangles with 15 % fewer pieces is a good trade.

## Measure

`python tools/weight.py D:/ac-sjc/build/centro/models -1230,-2010 -1130,-1350 -836,-1900 -1943,484`, before and after: one run weighs all the places. Frame rate itself can only be measured in the game: see `photograph-in-game`.

## What worked

- Join everything in a block that shares a material into one mesh.
- Give each block its own facade sheet. A sheet shared across town draws every block that uses it.
- Beyond 320 m (`NEAR` in `pipeline/mesh.py`) all walls and painted shop fronts come from one small picture (`far_walls`), which holds as many pixels a metre as a 4K screen shows there: about 25 % fewer pieces and 40 % fewer shadow casters than without it. A new sheet that does not repeat across a wall belongs in `PAIRED`. A tile needs some ten sheets near by and one far away. More or smaller sheets for each block did not help: the count went up.
- Three levels of detail for trees and vehicles, with the last one a handful of triangles.
- Materials with the same picture and nearly the same shade belong in one (`SAME` in `pipeline/mesh.py`).
- Traffic is light by day: a car is one or two pieces beyond 60 m, six when near. At night its lamps add two more.
- Hide small things beyond the distance where they are a few pixels tall.

## Memory while building

No model file may pass 2 GB; the build stops before it writes one. Spread its sheets over more files there (`city1`, `citya` and so on).

The centre needs about 13 GB free. If a build dies without a message, memory ran out: close programs, or put `SJC_JOBS=1` in front of the build command (about 8 GB). Free large pictures as soon as they are packed.

An optimisation must not change the look. Compare pictures from `tools/look.sh` before and after.
