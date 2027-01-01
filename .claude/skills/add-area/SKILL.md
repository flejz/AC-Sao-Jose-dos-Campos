---
name: add-area
description: Use when starting a new neighbourhood or part of São José dos Campos in full detail, next to the city centre.
---

# Start a new area

Work in an area small enough to build in a few minutes, about 2 by 2.5 km like `centro`. Finish it before the next one.

1. Name it with one lower-case word and add, in `pipeline/network.py`, its box to `REGIONS` (south, west, north, east) and its start to `DETAILED` (x, z on a wide street; x is metres east, z metres south).
2. Add its track and mode names to `VARIANTS` in `pipeline/export.py`. The tools expect the track to be called `sjc_NAME`.
3. Get what is mapped and seen there: `python pipeline/fetch_detail.py D:/ac-sjc/data NAME TOKEN_FILE`. For tree heights, widen `BOX` in `pipeline/fetch_canopy.py` to cover both areas, delete `canopy_height.tif` and run it again.
4. Create `survey/NAME/` with `streets.json` and `buildings.json`, each holding `{}`.
5. `bash tools/build.sh NAME`. Fix roads first: starts, blocked lanes, bumps, lane counts.
6. Choose about ten photo spots with `tools/photos.py pick NAME "X,Z;X,Z"`, then `bash tools/render.sh NAME`.
7. Work from big to small, judging each step by pictures: streets and lights, building heights, trees, landmarks (`add-landmark`), shop fronts (`survey-street`), street furniture.
8. Weigh it (`keep-it-light`), then test the traffic with `SPOTS="X,Z X,Z" bash tools/traffic.sh NAME build`.

Each area is its own track in the game for now. `tools/front.py`, `tools/landmark.py` and `tools/doctor.py` still look only at the centre: give them the area when you first need them there.

These steps come from building the centre; no second area has been made with them yet. Correct this guide as you go.
