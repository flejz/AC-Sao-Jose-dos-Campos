---
name: survey-street
description: Use when making the buildings of a street or block of the São José dos Campos map look like the real ones, adding real shop signs, wall colours, storeys, awnings or façade types from photos.
---

# Survey the fronts of a block

1. `python tools/facades.py centro X,Z HALF_SIZE NAME` (start with a half size of 100). It cuts the front of every building that is not surveyed yet out of real street photos and writes `D:/ac-sjc/photos/facades_NAME_1.jpg` and following, 12 fronts each, and `facades_NAME.json`.
2. Read each sheet. The number above a picture is the building. The yellow frame is where the map has that wall. It can be up to half a shop off, so when two shops share a frame, take the one that fills most of it and check the order along the street.
3. Write one entry per building in a JSON file, in the form below. Leave a building out when the photo does not show it (tree, bus, reflections). Never guess a sign: leave `sign` out when it cannot be read.
4. Merge into `survey/centro/buildings.json`, run `python pipeline/survey.py D:/ac-sjc/build/centro`, then `bash tools/build.sh centro models` and the `compare-with-photos` skill.

```json
"655422063": {"building:levels": "3", "facade": "panel", "building:colour": "#e2571e", "facade:trim": "#23306e",
              "sign": "LOJAS CEM", "sign:back": "#23306e", "sign:colour": "#ffffff", "shop:front": "open", "_photo": "971194890496022"}
```

- `building:levels`: storeys, ground floor included. A flat panel above a shop counts as one storey per 3 m.
- `facade`: `panel` flat cladding over the shop, `windows` separate windows, `bands` long window strips, `grid` concrete frame, `glass`, `blank` bare wall.
- `building:colour`: the wall in sunlight. Photos taken against the light are darker than the wall really is.
- `facade:trim`: window frames, slabs or stripes.
- `shop:front`: `glass`, `shutter`, `open`, or `none` for houses and offices without a shop.
- `awning`: only when there is one.
- `_photo`: the photo number from `facades_NAME.json`. Required.

## Shops people drive past slowly

Main streets need more than colours and a sign. Draw those walls one by one in `survey/centro/fronts.json` (format at the top of `pipeline/shopfront.py`, 25 examples in the file):

1. `python -X utf8 tools/front.py walls ID...` lists the length and direction of every wall. The left end is the left seen from the street.
2. Look at full-size photos from two angles (`thumb_original_url`), and note where each sign, canopy, shutter, window and door starts and ends, in metres. A storey is about 3 m, a door 2.1 m.
3. Logos: a public-domain file in `assets/logos` (add its source to `SOURCES.md`), or a drawing in `pipeline/logos.py`.
4. Never make up a shop name. Where the photo is unreadable, draw the sign with its colours and plain bars.
5. `python -X utf8 tools/front.py OUT.jpg ID:DEGREES:METRES ...` draws up to four buildings in about 30 s. Compare with the photo before building the city.

A building with a tower, dome, unusual outline or that everybody knows is a landmark: use the `add-landmark` skill.
