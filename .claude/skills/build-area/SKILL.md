---
name: build-area
description: Use when building, rebuilding, testing or installing the São José dos Campos track, after any change in pipeline/ or survey/, or when something blocks a street, floats or has a gap.
---

# Build an area

1. New computer: `python tools/doctor.py` says what is missing. Work on `centro` first (a few minutes, about 13 GB of free memory; `SJC_JOBS=1 bash tools/build.sh centro models` needs about 8 GB and takes 11 minutes, longer the first time). Build `routes`, the whole city (10 minutes, about 6 GB of memory), only when the centre looks right.
2. Check that no sim is open: `powershell -c "Get-Process acs,iRacingSim*"`. A build makes driving stutter.
3. `bash tools/build.sh centro`. After changes to buildings, trees or surfaces only: `bash tools/build.sh centro models`.
4. Read what it prints:
   - `starting places, wrong:` must be 0, or the car starts off its lane.
   - `SWEEP blocked by 1WALL`, `1GUIA` or `1CALCADA` apart from turnarounds must not appear. It means something stands in a lane.
   - `SWEEP bump` for lanes must not grow compared with the last build.
5. `python tools/weight.py D:/ac-sjc/build/centro -1184,-1650` shows how many pieces the game must draw. Keep the total at about 1,300 or fewer: see `keep-it-light`.
6. Look at it with the `compare-with-photos` skill before installing. The checks find blocked roads, not ugly or missing buildings.
7. `bash tools/game.sh centro install` copies it into the game. It refuses while the game is open. Each area is its own track. Our traffic is a separate step: see `traffic`.

Do not edit `pipeline/` or `survey/` while a build runs: its parts would read different versions. To go on working, copy `pipeline survey tools traffic assets` to another folder and build from there.

Somebody says a street is blocked: `tools/check_road_clear.py` finds what stands on the asphalt. Draw the whole street as well (`tools/look.sh`, one place every 80 m, both ways): an empty plot or a missing wall is no obstacle, yet looks like a fault.

A bridge with a hump, or a street that climbs to cross a big road: look at a photo from the big road. If it runs between walls or banks, it is dug in and the streets above are level. Add it to `cuts` in `survey/AREA/things.json` (x, z, depth every 60 to 120 m); walls and banks follow. Try road changes in a copy first, in seconds instead of a full build: put `network.pkl` in another folder, then `heights.py`, `lanes.py`, `sweep_points.py`, `mesh.py DATA FOLDER land` and `sweep.py` on that folder.

Facts about one street or building belong in `survey/AREA/*.json` with the photo they come from, never in the Python code.
