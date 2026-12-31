# São José dos Campos for Assetto Corsa

A drivable map of real São José dos Campos roads, with traffic. Work in progress: the first area loads and
runs in the game with traffic, but there is no download yet.

There are two builds:

- **Estrada Velha** (`slice`): the train station, Av. Sebastião Gualberto, Av. Juscelino Kubitschek past Morro do Regaço
  and the Hospital Municipal, and back to the Dutra, with the streets around it.
- **Whole city** (`routes`): every street of the centre, the main roads of Zona Sul, the Dutra across the city, Tamoios, Carvalho Pinto, both ends of Estrada Velha, and Jorge Zarur
  to Urbanova, with the streets beside them. It includes the first area.

## How it is built

Scripts in `pipeline/` turn open map data into Assetto Corsa track files. Downloads and build output live outside the repository.

In the order they run:

1. `fetch_osm.py` downloads roads, buildings and land use from OpenStreetMap, and the buildings missing there from Overture Maps. `fetch_heights.py` then measures how tall each building is.
2. `network.py` turns the mapped streets into road centre lines with lanes, widths and speed limits.
3. `heights.py` gives every road a smooth height, with clearance where roads cross.
4. `lanes.py` writes the lanes, junctions and signals the traffic follows.
5. `mesh.py` builds the ground, bridges, markings, buildings, trees and lamps (`surface.py` and `textures.py` support it). `skin.py` gives them photo surfaces, and can re-skin finished models in a minute.
6. `export.py` assembles the track, and patches a local copy of the traffic mode to run on it.

`solids.py` turns [Sculta](https://github.com/wrong-nebula/sculta) scripts into parts for landmarks (the `sculta` program must be on the PATH). `detail.py`, `fronts.py` and `survey.py` add what is known street by street in the areas modelled in full detail, now the city centre.

To build, compare with real photos and install, use `tools/` or the skills in `.claude/skills/`.

`kn5.py` reads and writes the game's model format. To check results without the game: `simulate.py`, `sim_all.sh` and `scan.sh` run the
traffic, `routes.py` proves the main routes connect, `render.py` renders the models in Blender, `plot.py` draws the lanes, and `overlay.py` draws them over an aerial photo.

## How accurate it is

The city centre is modelled in much more detail than the rest, as its own small track (`centro`):

- Street widths are measured between the buildings on both sides where the map allows it.
- About 600 building fronts have storeys, colours and signs read from street photos of 2021 and later. Some signs may be misread, or belong to the shop next door. Buildings no photo shows borrow the look of a neighbour and carry no sign.
- Around Praça Afonso Pena the walls of 25 buildings are drawn one by one from photos of 2021 to 2024, with their logos, canopies, shutters and windows (`survey/centro/fronts.json`). Signs nobody can read in the photos show plain bars instead of a made-up name. Where the wordmarks come from: `assets/logos/SOURCES.md`.
- Crossings and traffic lights stand where they are mapped. Poles stand where photos show them, or at even distances where none are known.
- Fifteen or so landmarks are modelled one by one.

For the rest of the city:


- Road layout, one-way directions and names come from OpenStreetMap.
- Most lane counts and speed limits are not mapped, so they are typical values for that class of road.
- Heights come from a 30 m satellite model. Hills are in the right place, but exact slopes and kerbs are estimates.
- The Arco da Inovação has its mapped position and height. The thickness of its legs and the number of stays are judged from photos.
- One ramp of the Arco is moved 3 m from its mapped line, which matches the aerial photo and keeps it off Avenida Jorge Zarur.
- Five joints between streets and bridges still have a step of 50 to 70 cm. `sweep.py` lists them.
- Building heights are measured from satellite for most buildings. Facades are generic, except for the modelled landmarks.
- Ground, wall, roof and leaf surfaces are photos of similar materials, not of the city itself.

## Traffic

Traffic uses the engine from [AC-Sao-Paulo](https://github.com/lleonardos/AC-Sao-Paulo) by Lorenzo Leonardos. Its files are
not in this repository, because the release carries no licence for them.

## Data

Roads and buildings: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright).

Other buildings: [Overture Maps Foundation](https://overturemaps.org), from Google Open Buildings (CC BY 4.0) and Microsoft ML Buildings (ODbL).

Building heights: [Google Open Buildings 2.5D Temporal](https://sites.research.google/gr/open-buildings/temporal/) (CC BY 4.0), 2023, corrected against mapped floor counts.

Landmarks and street furniture were modelled by eye from street photos; no street photo is part of the map. [Mapillary](https://www.mapillary.com) (CC BY-SA 4.0): and_eng, asturksever, marceloreis, marciosampaio, nathancruz77, pingflood, thierryajeaniphone, viniciuscsf, yaf1. Wikimedia Commons: Ajmcbarreto, Carlos de Paula, Monimach, Photograph by Mike Peel (www.mikepeel.net)., Themium, Vrsooo.

Surfaces: photo scans from [ambientCG](https://ambientcg.com) (CC0).

Trees: models made from CC0 scans of [Poly Haven](https://polyhaven.com). They stand where OpenStreetMap and the canopy
height map show them: Meta and World Resources Institute (WRI), 2024, High Resolution Canopy Height Maps (CHM), source
imagery for CHM © 2016 Maxar, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), from the
[Registry of Open Data](https://registry.opendata.aws/dataforgood-fb-forests).

Buses: own models of the city's fleet, drawn after press photos of the city hall. No photo is part of them.

Terrain: Copernicus GLO-30 elevation model, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided
under Copernicus by the European Union and ESA.
