---
name: compare-with-photos
description: Use when judging how the São José dos Campos map looks, checking a street or building against reality, or before saying that a visual change is an improvement.
---

# Compare the map with real photos

**Never open the game for this.** The player has a force-feedback wheel. A test once jerked it hard. Use Blender.

1. `bash tools/render.sh centro` (about 30 seconds). It draws the map from the exact place and direction of real street photos.
   After surveying, check your own work: `bash tools/render.sh centro PHOTO PHOTO ...` with the `_photo` numbers of the buildings. A sign on two neighbours is the most common mistake.
   For whole districts take the named streets: `bash tools/render.sh centro $(python tools/photos.py along centro "Avenida São João@.2,.5,.8" "Rua Paraibuna@.3")`. Ten such pairs show faults of the whole city that no single building shows (paved medians and dwarf trees were found so).
2. Read `D:/ac-sjc/build/centro/render/sheet1.jpg` and the next sheets. Real photo left, map right.
3. For each pair write down what a person from the city would notice first: missing trees, wrong wall colour, wrong shop, wrong width, missing crossing. Fix the biggest one.
4. Any other spot: `bash tools/look.sh centro OUT.jpg "X,Z,HEADING"`, several at once. When the graphics card or memory is busy: `CPU=1 FAR=150 TREES=` in front draws on the processor and only what is near. More photo spots: `python tools/photos.py pick centro "X,Z;X,Z"`. All photos around one spot: `python tools/photos.py around centro X,Z`.

Limits: Blender's light and sky differ from the game, so judge shapes, colours and contents, not brightness. The photos are from a wide lens, so edges bend.

Photos are CC BY-SA 4.0. Read facts from them; never put them in the map. Do not use Google Street View. Never print the Mapillary token.

## Only when the game itself must be tested

Frame rate, traffic and final brightness need the game. Use the `photograph-in-game` skill, which starts with asking the player.
