# São José dos Campos for Assetto Corsa

[Versão em português](README.md)

A drivable map of the real streets of São José dos Campos, Brazil, with traffic. The city centre is being finished first, shop by shop,
before the rest of the city gets the same care. Work in progress: it runs in the game, but there is no download yet.

There are three builds:

- **City centre** (`centro`): the streets around Praça Afonso Pena in full detail, and the districts around them: São Dimas, Vila Adyana, Jardim Esplanada, Vila Ema, and the avenues São João, José Longo, Adhemar de Barros, Nove de Julho, Anchieta and Barão do Rio Branco. 229 km of road, about 2,100 buildings drawn from street photos.
- **Estrada Velha** (`slice`): the train station, Av. Sebastião Gualberto, Av. Juscelino Kubitschek past Morro do Regaço
  and the Hospital Municipal, and back to the Dutra, with the streets around it.
- **Whole city** (`routes`): every street of the centre, the main roads of Zona Sul, the Dutra across the city, Tamoios, Carvalho Pinto, both ends of Estrada Velha, and Jorge Zarur
  to Urbanova, with the streets beside them. It includes the first area.

## Pictures

Taken in the game, with Custom Shaders Patch and Pure.

| ![Mário Covas building, on the corner of Rua Rubião Júnior](docs/pictures/mario_covas.jpg) | ![Municipal market](docs/pictures/mercado.jpg) |
|---|---|
| Mário Covas building, on the corner of Rua Rubião Júnior | Municipal market |
| ![Igreja Matriz](docs/pictures/matriz.jpg) | ![Igreja São Benedito](docs/pictures/sao_benedito.jpg) |
| Igreja Matriz | Igreja São Benedito |
| ![The old library, Rua Quinze de Novembro](docs/pictures/biblioteca.jpg) | ![Unidade de Especialidades de Saúde](docs/pictures/ues.jpg) |
| The old library, Rua Quinze de Novembro | Unidade de Especialidades de Saúde |
| ![Central bus terminal, with one of the city's buses](docs/pictures/terminal.jpg) | ![Presbyterian church](docs/pictures/presbiteriana.jpg) |
| Central bus terminal, with one of the city's buses | Presbyterian church |
| ![The mural tower, past Shopping Centro](docs/pictures/mural.jpg) | ![Hotel Dan Inn](docs/pictures/hotel_dan_inn.jpg) |
| The mural tower, past Shopping Centro | Hotel Dan Inn |
| ![Shops on Rua Quinze de Novembro](docs/pictures/quinze.jpg) | ![Rua Quinze de Novembro, the other side](docs/pictures/quinze_sorria.jpg) |
| Shops on Rua Quinze de Novembro | Rua Quinze de Novembro, the other side |

## How it is built

Scripts in `pipeline/` turn open map data into Assetto Corsa track files. Downloads and build output live outside the repository.

In the order they run:

1. `fetch_osm.py` downloads roads, buildings and land use from OpenStreetMap, and the buildings missing there from Overture Maps. `fetch_heights.py` then measures how tall each building is.
2. `network.py` turns the mapped streets into road centre lines with lanes, widths and speed limits.
3. `heights.py` gives every road a smooth height, with clearance where roads cross.
4. `lanes.py` writes the lanes, junctions and signals the traffic follows.
5. `mesh.py` builds the ground, bridges, markings, buildings, trees and lamps (`surface.py` and `textures.py` support it). `skin.py` gives them photo surfaces, and can re-skin finished models in a minute.
6. `export.py` assembles the track, and, for the older test tracks, patches a local copy of their traffic mode.

`solids.py` turns [Sculta](https://github.com/wrong-nebula/sculta) scripts into parts for landmarks (the `sculta` program must be on the PATH). `detail.py`, `fronts.py` and `survey.py` add what is known street by street in the areas modelled in full detail, now the city centre.

`tools/street_names.py`, `street_photos.py`, `street_items.py` and `street_draw.py` are for drawing the shop fronts of a street from photos. The `survey-street` skill explains the steps.

To build it yourself, draw a street or help in another way, start with [CONTRIBUTING.md](CONTRIBUTING.md).

`kn5.py` reads and writes the game's model format. To check results without the game: `simulate.py`, `sim_all.sh` and `scan.sh` run the
traffic, `routes.py` proves the main routes connect, `render.py` renders the models in Blender, `plot.py` draws the lanes, and `overlay.py` draws them over an aerial photo.

## How accurate it is

The city centre is modelled in much more detail than the rest, as its own small track (`centro`):

- Street widths are measured between the buildings on both sides where the map allows it.
- Another 5,700 buildings, mostly houses, have storeys, colours and signs read from street photos, most from 2021 and later. Some signs may be misread, or belong to the shop next door. Buildings no photo shows borrow the look of a neighbour and carry no sign.
- About 2,260 buildings on the shopping streets are drawn wall by wall from photos, most of them from 2021, with their signs, canopies, shutters and windows (`survey/centro/fronts.json`). Shops that changed since then show what was there. Signs nobody can read show plain bars instead of a made-up name. What stands behind the glass is guessed from the sign: a counter in a snack bar, clothes in a clothes shop. Where the wordmarks come from: `assets/logos/SOURCES.md`.
- Some streets have no usable photos, so their shops are not drawn: part of the pedestrian Rua Sete de Setembro, Rua Francisco Rafael, Rua Castro Alves and a few others.
- Crossings and traffic lights stand where they are mapped. Poles stand where photos show them, or at even distances where none are known.
- About forty landmarks are modelled one by one, among them Bar do Coronel, the Padre Rodolfo Komórek cemetery, Parque Santos Dumont, Parque Vicentina Aranha and the cathedral of São Dimas. Petrol stations have the colours of their brand.
- The districts outside the old centre are newer: they were checked in rendered pictures, not in the game yet. Residential streets there are only partly surveyed.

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

The centre runs on our own traffic (`traffic/`): cars, pickups, vans, trucks and the city's buses follow the lanes, keep their distance, give way and stop at the same lights you see. The cars are the ones street photos of the city show most, from the Gol to the Renegade, modelled by us and without badges. Now and then a classic goes by: Fusca (Beetle), Brasília, square Gol or Vectra. Nobody stops on a zebra crossing, and vehicles are solid: a hit is felt in the steering wheel. It was written from scratch. It has been driven in the game; the cars, the zebra rule and the collisions are newer and have only passed their tests outside it so far.

![Square Gol, Vectra, Fusca and Brasília](docs/pictures/classic_cars.jpg)

Square Gol, Vectra, Fusca and Brasília: pictures of the models, made outside the game.

The older test tracks (Estrada Velha and the highways) still use the traffic mode of [AC-Sao-Paulo](https://github.com/lleonardos/AC-Sao-Paulo) by Lorenzo Leonardos, adapted to them. Its files are not in this repository, because the release carries no licence for them.

## Data

<a id="credits"></a>

Roads and buildings: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright).

Other buildings: [Overture Maps Foundation](https://overturemaps.org), from Google Open Buildings (CC BY 4.0) and Microsoft ML Buildings (ODbL). Its places list ([CDLA Permissive 2.0](https://cdla.dev/permissive-2-0/), partly from Foursquare, Apache 2.0) helped to read shop signs in the photos.

Building heights: [Google Open Buildings 2.5D Temporal](https://sites.research.google/gr/open-buildings/temporal/) (CC BY 4.0), 2023, corrected against mapped floor counts.

Landmarks and street furniture were modelled by eye from street photos; no street photo is part of the map. [Mapillary](https://www.mapillary.com) (CC BY-SA 4.0): and_eng, asturksever, marceloreis, marciosampaio, nathancruz77, pingflood, thierryajeaniphone, viniciuscsf, yaf1. Wikimedia Commons: Ajmcbarreto, basiliovideo, Camila Santana, Carlos de Paula, Cecilia Heinen, Elias muller, Jaqueline Arashida, Monimach, Parque Vicentina Aranha, Paulo José Silva Ferraz, Paulo Roberto de Souza, PauloMSimoes, Photograph by Mike Peel (www.mikepeel.net)., Rogermatarazzo, Samuel Yamin, Themium, Vrsooo, Wilson Neves de Miranda.

Surfaces: photo scans from [ambientCG](https://ambientcg.com) (CC0).

Trees: models made from CC0 scans of [Poly Haven](https://polyhaven.com). They stand where OpenStreetMap and the canopy
height map show them: Meta and World Resources Institute (WRI), 2024, High Resolution Canopy Height Maps (CHM), source
imagery for CHM © 2016 Maxar, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), from the
[Registry of Open Data](https://registry.opendata.aws/dataforgood-fb-forests).

Buses: own models of the city's fleet, drawn after press photos of the city hall. No photo is part of them.

Terrain: Copernicus GLO-30 elevation model, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided
under Copernicus by the European Union and ESA.

## Licence

Use it, change it and share it, and keep the credits above. Code is [MIT](LICENSE); facts about the city are ODbL, like OpenStreetMap; pictures and models are CC BY 4.0. Shop logos belong to their owners. Details: [LICENSING.md](LICENSING.md).
