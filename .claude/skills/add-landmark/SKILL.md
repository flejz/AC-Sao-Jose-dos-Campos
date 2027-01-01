---
name: add-landmark
description: Use when modelling a well-known or unusually shaped building of the São José dos Campos map, such as a church, mall, market or town hall.
---

# Add a landmark

1. Find its OpenStreetMap building number and footprint in `D:/ac-sjc/data/detail_centro.json` or `osm_buildings.json`.
2. Look at it from several sides: `python tools/photos.py around centro X,Z 55`, and Wikimedia Commons. Note storeys, colours, roof, and the one feature people recognise it by.
3. Write a function in `pipeline/landmarks.py` next to `mario_covas`, with a one-line description, and add its number to `WHAT`. For anything with depth (cut-out windows, columns, cornices, domes), write a Sculta script and put it on the map with `k.place(script, c, e, o, y)`: x runs to the right along the front for someone facing it, y into the building, z up, and material names are the colours in `COLOURS`. `k.outline(P, c, e, o, grow)` gives the footprint for `extrude2d`. `mario_covas` is the example, `sculta spec` the language, and `python tools/landmark.py NAME OUT.png` shows it alone in seconds. For plain shapes use the `Kit` helpers: `plain` block, `bays` repeated windows, `bar` box, `tube`, `cone`, `dome`, `sign`, and `fronts` for the walls that face a street, nearest first.
4. Work from big to small: outline and height, roof, colour, the recognisable feature, then windows and pilasters.
5. Add a view of it with `tools/photos.py pick`, build with `bash tools/build.sh centro models`, and compare. The outline must match the photo before details are added.

If no free photo shows it, say so in the function's description, as `pavilhao` does. Credit Commons authors in `README.md` (Portuguese, the main one) and `README.en.md`; keep the two in step.
