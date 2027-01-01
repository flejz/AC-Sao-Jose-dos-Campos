---
name: add-landmark
description: Use when modelling a place people of São José dos Campos know - a church, mall, market, pub, town hall, park, square or cemetery - or when somebody says one is missing, wrong or not in its place on the map.
---

# Add a landmark

1. Find its OpenStreetMap number and footprint in `D:/ac-sjc/data/detail_centro.json`, `osm_buildings.json` or `osm_rings.json` (buildings mapped as several outlines, under the number of their relation). A mapped building that does not show on the map is a fault of the loader: look there first.
2. Look at it from several sides: `python -X utf8 tools/walk.py NAME X,Z 55` puts every photo that sees the place on one sheet; also the categories of Wikimedia Commons, the best source for what stands inside parks (one request every 4 s, or it refuses). A tower apart from its building: two photos from different places give its spot where the two sight lines cross. Note storeys, colours, roof, and the one feature people recognise it by.
3. Write a function in `pipeline/landmarks.py` next to `mario_covas`, with a one-line description, and add its number to `WHAT`. For anything with depth (cut-out windows, columns, cornices, domes), write a Sculta script and put it on the map with `k.place(script, c, e, o, y)`: x runs to the right along the front for someone facing it, y into the building, z up, and material names are the colours in `COLOURS`. `k.outline(P, c, e, o, grow)` gives the footprint for `extrude2d`. `mario_covas` is the example, `sculta spec` the language, and `python tools/landmark.py NAME OUT.png` shows it alone in seconds. For plain shapes use the `Kit` helpers: `plain` block, `bays` repeated windows, `bar` box, `tube`, `cone`, `dome`, `sign`, and `fronts` for the walls that face a street, nearest first.
4. Work from big to small: outline and height, roof, colour, the recognisable feature, then windows and pilasters.
5. `python tools/try_landmarks.py [NAME...]` runs the functions on flat ground in seconds and names the ones that fail, such as a Sculta list of more than 512 parts. Run it before any build.
6. Test only the blocks around it, in half a minute: `python -u pipeline/mesh.py DATA OUT city "X0,Z0,X1,Z1"`, where OUT holds `heights.pkl`, `lanes.pkl` and `shapes.pkl` of the last build. Draw it with `pipeline/render.py`. Look at painted signs: a swapped left and right shows them mirrored.
7. Add a view of it with `tools/photos.py pick`, build with `bash tools/build.sh centro models`, and compare. The outline must match the photo before details are added.

A place that is more than a building (tables on a pavement, a cemetery with its wall and tombs) goes in `pipeline/places.py`. `boxes` there draws thousands of small blocks at once. What stands in a park (exhibits, play equipment, fences, masts, bandstands) is drawn by `pipeline/grounds.py` from its map tags; old pavilions with rows of windows and a clay roof are one line each in `pipeline/aranha.py`. `hip_roof` in `pipeline/buildings.py` roofs a plan of any shape. Petrol stations need no model: `pipeline/stations.py` draws canopy, pumps and price board in the colours of the brand from the map tags; add a brand to its `BRANDS`.

If no free photo shows it, say so in the function's description, as `pavilhao` does. Credit Commons authors in `README.md` (Portuguese, the main one) and `README.en.md`; keep the two in step.
