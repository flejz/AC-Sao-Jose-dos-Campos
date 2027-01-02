---
name: survey-street
description: Use when a street, shop or block of the São José dos Campos map should look like the real one - shop names and signs, wall colours, storeys, awnings, façades - or when somebody says stores are missing, plain or wrong.
---

# Survey the fronts of a block

0. `python tools/coverage.py centro` lists the streets with most buildings that nobody surveyed but a photo shows, with the next command for each.
1. `python tools/facades.py centro X,Z HALF_SIZE NAME` (start with a half size of 100). It cuts the front of every building that is not surveyed yet out of real street photos and writes `D:/ac-sjc/photos/facades_NAME_1.jpg` and following, 12 fronts each, and `facades_NAME.json`.
2. Read each sheet. The number above a picture is the building. The yellow frame is where the map has that wall. It can be up to half a shop off, so when two shops share a frame, take the one that fills most of it and check the order along the street.
3. Write one entry per building in a JSON file, in the form below. Leave a building out when the photo does not show it (tree, bus, reflections). Never guess a sign: leave `sign` out when it cannot be read.
4. `python -X utf8 tools/merge_survey.py centro FILE.json` checks the entries and adds them to `survey/centro/buildings.json`. Then run `python pipeline/survey.py D:/ac-sjc/build/centro`, then `bash tools/build.sh centro models` and the `compare-with-photos` skill.

```json
"655422063": {"building:levels": "3", "facade": "panel", "building:colour": "#e2571e", "facade:trim": "#23306e",
              "sign": "LOJAS CEM", "sign:back": "#23306e", "sign:colour": "#ffffff", "shop:front": "open", "_photo": "971194890496022"}
```

- `building:levels`: storeys, ground floor included. A flat panel above a shop counts as one storey per 3 m.
- `facade`: `panel` flat cladding over the shop, `windows` separate windows, `bands` long window strips, `grid` concrete frame, `glass`, `blank` bare wall.
- `building:colour`: the wall in sunlight. Photos taken against the light are darker than the wall really is.
- `facade:trim`: window frames, slabs or stripes.
- `facade:bare`: compass directions of end walls without windows, such as `"41 221"`; towers often have two. `python -X utf8 tools/towers.py centro NAME` shows every tower without facts whole, from two sides, with the direction each seen wall looks to.
- `"building": "roof", "brand": "Shell"`: the canopy of a fuel station that the map shows as a house. Brands: `pipeline/stations.py`. Where the map has nothing, or canopy and shop as one house: `canopies` in `things.json`.
- `shop:front`: `glass`, `shutter`, `open`, or `none` for houses and offices without a shop.
- `awning`: only when there is one.
- `wall`, `wall:kind`: colour and kind (`wall`, `railing`, `hedge`) of the front wall along the footway, for houses that stand behind one. Every home without a shop gets such a wall with a gate by itself (`street.fences`); these facts make it look right. When only the wall can be seen, still give storeys from the roof behind it, and `blank`.
- `_photo`: the photo number from `facades_NAME.json`. Required.

A street of houses goes quickest with `python -X utf8 tools/street_roll.py TAG PIECE` after the walk of `tools/street_photos.py` (below): one long straightened picture of each side with the building numbers under it. A house set back from the street appears shifted there (up to 8 m for 10 m of set-back), so match by the order of the plots and by house numbers. The keys of its `pho_TAG_PIECE.json` are building numbers with `f` or `b` behind them, for the front or the rear camera. It prints the last five digits only, and two buildings can share them: take the full number from the walk.

A corner nobody can make out: `python -X utf8 tools/walk.py NAME X,Z 40` shows it from every photo that sees it.

## Shops people drive past slowly

Main streets need more than colours and a sign. Draw those walls one by one, a whole street at a time (format: top of `pipeline/shopfront.py`; hundreds of examples in `survey/centro/fronts.json`):

1. `python -X utf8 tools/street_names.py centro PLACES.geojsonseq` lists the streets that still have stores without a front, and saves names of places nearby.
2. `python -X utf8 tools/street_photos.py centro "STREET" TAG > strip.txt` lists every wall in order and draws building numbers on photos taken along the street. No photos along it: leave the simple look. A street in several pieces shows them all in its first line; name the piece as the last argument (0 is the longest). An avenue with two carriageways always has at least two: walk each. The last sheets are photos that look sideways; they show fronts best, but their compass is often wrong, so place them by the order of the shops.
3. Match shops to buildings first, with two aids that use the walk of step 2: `python -X utf8 tools/street_walls.py plan TAG PIECE` draws the street from above with every building number and the metres along it, and `python -X utf8 tools/street_walls.py walls TAG PIECE OUT ID ID…` shows walls seen straight on with a metre scale, ready to copy positions from. For houses, `street_walls.py sheet TAG PIECE` shows two photos of each building that has no facts yet, which is enough for storeys, colour and façade. Photos can sit 9 m off, those of `and_eng` 19 m, so count shops between two corners and use house numbers. A sign on the wrong building is the worst mistake.
4. Write the fronts with `tools/street_items.py` (example at its top). A storey is about 3 m, a door 2.1 m. Left is left as seen from the street. Seen from the other side of the street, left and right along it are reversed. Draw a tower to its full height, or also give it facts in `buildings.json` for the storeys above. Draw side walls of corner buildings when a photo shows them, else add `"rest": "shutter"`. A corner shop may have its sign on the side street only: look which street the photo was taken from. When two photos show different shops, the newer one counts. Garages and car dealers need `inside="cars"`, or the open door shows shelves. An edge that runs to the end of the wall is `None`. Positions are still off, mostly by 6 to 12 m and by up to 29 m on some drives, and each drive and each side of the street has its own error. Before naming any shop, find one building you are sure of on that side (a petrol canopy, a counted corner, a neighbour already surveyed), and run the photo tools with `SHIFT=6` (metres ahead in the direction of travel) until its number sits on it. Draw a name only when two photos put it on the same building: one photo can be 3 to 11 m off, and a frame taken while the car turns a corner points anywhere. Use the newest photos first (`2025-08` beats `2021`); shops change.
5. `python -X utf8 tools/street_draw.py draw centro TAG` shows every wall and every sign that sticks out flat, and reports items that do not fit and walls on a street that have no picture. Compare with the photos, correct, repeat.
6. `python -X utf8 tools/street_draw.py merge centro TAG`, then `bash tools/build.sh centro models`, then `tools/look.sh` with places from `street_draw.py spots`.

Two checks against a sign on the wrong building: house numbers follow the metres (find the sum or difference of number and metres on two sure buildings, then test the others with it), and one neighbour you are sure of shows how far the photos of that street are off.

A corner building needs a picture on both streets. `python -X utf8 tools/corners.py centro 40` lists the walls still missing, longest first, with the best photo of each. Until one is drawn, the build continues the paint, ledges and upper windows of the drawn wall round the corner.

When two walls of a building look nearly the same way, the longer one is taken: add `len` to name the other. `python -X utf8 tools/street_draw.py walls centro ID ID` lists the walls as they get built; the strip of step 2 measures them before the road trims them. An item that reaches an edge is given as `N` (to the edge); 0 at the right or top is refused. Glass has beige blinds by default; showrooms want `curtain=0`.

Rules: never make up a shop name; a sign nobody can read shows its colours and plain bars. Photos are only read, their pixels never go into the map. Logos are a public-domain file in `assets/logos` (add its source to `SOURCES.md`) or a drawing in `pipeline/logos.py`. For one building, `tools/front.py` is quicker.

Long streets are good work for a helper agent: one street each, writing drafts only: `D:/ac-sjc/drafts/fronts_TAG.json` (walls) and `facts_TAG.json` (simple facts, tested with `tools/merge_survey.py centro check FILE`). When the order of the buildings is unclear, draw a plan of the block with building numbers and distances along the street beside the straightened walls of `tools/facades.py centro ids ...`; that settles most doubts.

A building with a tower, dome, unusual outline or that everybody knows is a landmark: use the `add-landmark` skill.

Buildings traced from satellite pictures work like mapped ones. Their number can change with a new download, so the merge keeps their place (`_at`) and `tools/check_floating.py` fails when one is lost.

## How wide the street is

Where the map gives no number of lanes, the build guesses, and a wrong guess makes an avenue a lane. `python -X utf8 tools/lanes.py centro gaps` lists those streets, and `python -X utf8 tools/lanes.py centro OUT.jpg "STREET"` shows the road from straight above with a scale of metres: count the lanes, write them to `survey/centro/streets.json` under the number of the way, and build without `models`. `"bus:paint": "solid dash"` puts the blue line of a bus lane beside the white ones, counted from the right: `solid` for buses only, `dash` where others may drive too.

## Things that are not buildings

A building that no longer stands, or an outline traced from a satellite picture where photos show none, goes into the list `gone`. Small traced outlines on the pavement are left out by themselves (`buildings.real`).

Kiosks, bus shelters, boards over the street, painted viaducts with their name boards (`bridges`), planters, railings, flagpoles, grass strips and keep-clear boxes stand in `survey/AREA/things.json`, each with its place and `_photo` or `_note`. `python -X utf8 tools/boards.py centro "street name"` cuts the boards of a street out of the photos, two pictures each. Walls and fences that close a large plot (`walls`), round roofs (`vaults`) and water towers (`tanks`) go there too. `pipeline/survey.py` lists the kinds. A board row takes `"icon": "bus"` (bus lane, one word) or `"icon": "50"` (speed control, two lines).
