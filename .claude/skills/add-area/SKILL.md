---
name: add-area
description: Use when making the São José dos Campos map larger, adding a neighbourhood, district, avenue or park to it, or bringing a new part of the city to the same level of detail as the centre.
---

# Make the map larger

The city is **one connected map**, `centro`. A new district widens it; it is never a track of its own, or nobody could drive there.

1. Back up what is there: `cp -r D:/ac-sjc/build/centro/dist D:/ac-sjc/build/dist-good`.
2. Find the bounds of the streets and parks wanted in `osm_roads.json`, and widen the box `REGIONS["centro"]` in `pipeline/network.py` (south, west, north, east). In `pipeline/fetch_canopy.py` widen `BOX`, with 200 m to spare.
3. Download into a new folder, so that a failed download breaks nothing and a build can go on meanwhile:
   `python pipeline/fetch_detail.py D:/ac-sjc/data-wide centro TOKEN_FILE` and `python pipeline/fetch_canopy.py D:/ac-sjc/data-wide`, then link the other files of `data` there (`cp -l`).
4. Solve the roads alone, in an empty folder (under a minute): `network.py`, `heights.py`, `lanes.py`, `sweep_points.py`, as in `tools/build.sh`. Read the log: crossings on one level without a shared node, steepest lanes, gaps.
5. When the roads are right, move the two new files into `data` and run `bash tools/build.sh centro`.
6. Fix roads first: blocked lanes, bumps, starting places. Then traffic: `SPOTS="X,Z X,Z" bash tools/traffic.sh centro build` with spots in the new part.
7. Then the look, from big to small: landmarks and parks (`add-landmark`), main streets with shops (`survey-street`), and the rest from `tools/coverage.py`.
8. Weigh it (`keep-it-light`) from a place in the new part and from the two old ones.

Only what lies near the camera costs frame rate. What grows with the map is loading time and memory: surveyed fronts each need their own piece of texture.

Never delete or download again `more_buildings.json`: surveys point to its building numbers.
