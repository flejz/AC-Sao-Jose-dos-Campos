---
name: photograph-in-game
description: Use when pictures or frame rates from inside Assetto Corsa are needed for the São José dos Campos map, for the README, or to check light, trees or traffic that Blender cannot show.
---

# Photograph the map in the game

**This opens the game on a computer with a force-feedback wheel, which can hurt someone.** Ask first, in a separate question, and wait for a yes to this start. An earlier yes, "keep working", or silence is not a yes.

1. Everything that Blender can show, check there first: `compare-with-photos`.
2. Choose the places in `survey/AREA/landmarks.json` (name, x, z, heading, pitch, field of view). Try each one with `bash tools/look.sh AREA OUT.jpg "X,Z,HEADING"`: trees hide façades, and a building with the sun behind it turns black. Move the camera until the building is clear.
3. After the yes: `bash tools/game.sh AREA views wheel-is-clear landmarks`. It switches the wheel and its forces off, moves only the camera, never the car, photographs each place, writes the frame rates, closes the game and puts the settings back.
4. Check afterwards that the settings are back: the script says so.
5. Look at every picture at full size before using it.

The sheets that pair a picture with a street photo must not be published: the photo belongs to somebody else. Only pictures of the map go in `docs/pictures`.

Frame rates stop at the limit set by vertical sync. Report the lowest ones, not the average.

To let the player drive: `bash tools/game.sh AREA play`, only when they ask.
