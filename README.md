# São José dos Campos for Assetto Corsa

A drivable map of real São José dos Campos roads, with traffic. Work in progress: the first area loads and
runs in the game with traffic, but there is no download yet.

The first area is the Estrada Velha route: the train station, Av. Sebastião Gualberto, Av. Juscelino Kubitschek past
Morro do Regaço and the Hospital Municipal in Vila Industrial, then back to the Dutra. The full extent of the Dutra,
Tamoios, Carvalho Pinto and Jorge Zarur to Urbanova follow, then the city centre and Zona Sul.

## How it is built

Scripts in `pipeline/` turn open map data into Assetto Corsa track files. Downloads and build output live outside the repository.

In the order they run:

1. `fetch_osm.py` downloads roads, buildings and land use from OpenStreetMap.
2. `network.py` turns the mapped streets into road centre lines with lanes, widths and speed limits.
3. `heights.py` gives every road a smooth height, with clearance where roads cross.
4. `lanes.py` writes the lanes, junctions and signals the traffic follows.
5. `mesh.py` builds the ground, bridges, markings, buildings, trees and lamps (`surface.py` and `textures.py` support it).
6. `export.py` assembles the track, and patches a local copy of the traffic mode to run on it.

`kn5.py` reads and writes the game's model format. To check results without the game: `simulate.py` and `sim_all.sh` run the
traffic, `render.py` renders the models in Blender, `plot.py` draws the lanes, and `overlay.py` draws them over an aerial photo.

## How accurate it is

- Road layout, one-way directions and names come from OpenStreetMap.
- Most lane counts and speed limits are not mapped, so they are typical values for that class of road.
- Heights come from a 30 m satellite model. Hills are in the right place, but exact slopes and kerbs are estimates.
- Most building heights are guesses, and facades are generic.
- The Sebastião Gualberto tunnel and viaduct opened in October 2026 are missing.

## Traffic

Traffic uses the engine from [AC-Sao-Paulo](https://github.com/lleonardos/AC-Sao-Paulo) by Lorenzo Leonardos. Its files are
not in this repository, because the release carries no licence for them.

## Data

Roads and buildings: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright).

Terrain: Copernicus GLO-30 elevation model, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided
under Copernicus by the European Union and ESA.
