---
name: build-area
description: Use when building, rebuilding or installing a map area of the São José dos Campos track (centro or the whole city), or after changing anything in pipeline/ or survey/.
---

# Build an area

1. Work on `centro` first (under 2 minutes). Build `routes`, the whole city (10 minutes, about 6 GB of memory), only when the centre looks right.
2. Check that no sim is open: `powershell -c "Get-Process acs,iRacingSim*"`. A build makes driving stutter.
3. `bash tools/build.sh centro`. After changes to buildings, trees or surfaces only: `bash tools/build.sh centro models`.
4. Read what it prints:
   - `starting places, wrong:` must be 0, or the car starts off its lane.
   - `SWEEP blocked by 1WALL`, `1GUIA` or `1CALCADA` apart from turnarounds must not appear. It means something stands in a lane.
   - `SWEEP bump` for lanes must not grow compared with the last build.
5. `python tools/weight.py D:/ac-sjc/build/centro -1184,-1650` shows how many pieces the game must draw. Keep the total under about 1,300: many small pieces make it stutter, triangles hardly matter.
6. Look at it with the `compare-with-photos` skill before installing.
7. `bash tools/game.sh centro install` copies it into the game. It refuses while the game is open. Each area is its own track.

Facts about one street or building belong in `survey/AREA/*.json` with the photo they come from, never in the Python code.
