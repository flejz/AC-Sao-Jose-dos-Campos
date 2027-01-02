---
name: design-car
description: Use when designing a new car, van or truck for the São José dos Campos traffic, adding colours to one, or when a traffic vehicle does not look like the real model.
---

# Design a traffic car

Every car is an entry in `pipeline/car_models.py`: measurements, outline curves and a function that paints lamps, glass and gaps. `pipeline/cars.py` turns it into models. No modelling program is needed.

1. Choose a car that street photos show in the city, or that somebody asked for. Look up length, width, height and wheelbase (`axles`) of that exact generation. Photos are only read: never use their pixels, nor a mesh from another mod.
2. Copy the `KINDS` entry and painting function of the nearest shape: `gol` hatchback, `classic` or `corolla` saloon, `strada` pick-up, `fiorino` van, `fusca` separate wings, `truck` box body. The top of the file explains the letters.
3. Set the numbers first, then the curves, then the painting. The window line, the roof and the lamps make a car recognisable. No badges, logos or model lettering.
4. Build only that car, into a folder of its own, so the finished ones stay untouched:
   `python -X utf8 pipeline/cars.py D:/ac-sjc/cars-try --table D:/ac-sjc/cars-try/vehicles.lua KIND`
5. Look at it beside a real photo from the same side (about 20 s a picture, graphics card not used):
   `"${SJC_BLENDER:-/c/Program Files/Blender Foundation/Blender 5.3/blender.exe}" -b --factory-startup -P tools/car_shot.py -- D:/ac-sjc/cars-try/look 0 D:/ac-sjc/cars-try/KIND_COLOUR.kn5`
   `CLAY=1` shows the bare shape. Look at levels 1 and 2 as well: lamps can sink into the body there. `LIT=1` shows the lamps.
   Wheels are models of their own (`KIND_wheel.kn5`), so that they roll and steer; the body carries still ones for the far view, which `mode.lua` shows only while the rolling ones are hidden. Each level of detail is a node `level_N`; never store distances in the file.
6. Repeat until somebody who knows the car names it without being told.
7. Build everything into `D:/ac-sjc/cars`, run `python -X utf8 pipeline/cars.py D:/ac-sjc/cars --check`, then the tests of the `traffic` skill. A new length changes how junctions fill up.

`share` is how often the car appears, compared with the others. `colours` come from `COLOURS`.

Blender does not show the paint and glass as the game does. Say "not seen in the game yet" until somebody has driven past it.
