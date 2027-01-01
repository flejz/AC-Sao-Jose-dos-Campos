# Contributing

This project rebuilds São José dos Campos street by street. You do not have to program to help: what the map lacks most is knowledge of the city. Most facts live in small JSON files under `survey/`, and a script turns them into the map.

## Ways to help

| You have | You can |
|---|---|
| Knowledge of the city | Open an issue: "the shop at Rua Sete 120 has a green front now", "this corner has no traffic light". Say where and since when. |
| A phone and a walk | Upload street photos to [Mapillary](https://www.mapillary.com) under your own account. Every contributor can then use them. Streets without usable photos: Rua Francisco Rafael, Rua Castro Alves, Rua Carvalho de Araújo, Praça Carlos Gomes and the middle of the Rua Sete de Setembro calçadão. |
| A computer with the game | Survey a block, draw shop fronts, or model a landmark. |
| Programming experience | Improve the builder (Python) or the traffic (Lua). |

Mapping a missing lane, crossing or building in [OpenStreetMap](https://www.openstreetmap.org) helps this map and everybody else's.

## Set up

Windows, Python 3.11, [Blender](https://www.blender.org) 5.3, Git Bash, and about 20 GB of disk. Building the centre needs about 13 GB of free memory, or about 8 GB with `SJC_JOBS=1` in front of the build command (11 minutes, longer the first time).

1. Choose a folder for downloads and build output, outside the repository, and set it: `SJC_WORK` (default `D:/ac-sjc`), `SJC_GAME` for the game and `SJC_BLENDER` for `blender.exe`.
2. Run `python tools/doctor.py`. It lists what is missing and the command that gets each thing. Repeat until every line says `ok`.
3. Build: `bash tools/build.sh centro`. Install: `bash tools/game.sh centro install`.

Our own traffic: `bash tools/traffic.sh centro build`, then `bash tools/traffic.sh centro install`. It is the only traffic of the centre; `bash tools/game.sh centro install` installs the track and the traffic together.

These steps were run from a fresh clone into an empty folder on 1 January 2027 and all passed, in about half an hour. That was on the computer the map is made on, with Blender, Sculta and the game already installed; a second computer has not been tried yet. If a step fails, please open an issue with the output.

## How to do each job

The folder `.claude/skills/` holds one short guide per job. They are plain text for people, and Claude Code follows them too.

| Job | Guide |
|---|---|
| Build, check and install | [build-area](.claude/skills/build-area/SKILL.md) |
| Compare with real photos | [compare-with-photos](.claude/skills/compare-with-photos/SKILL.md) |
| Colours, storeys, signs and shop fronts | [survey-street](.claude/skills/survey-street/SKILL.md) |
| A church, tower or other known building | [add-landmark](.claude/skills/add-landmark/SKILL.md) |
| Traffic | [traffic](.claude/skills/traffic/SKILL.md) |
| Design a car for the traffic | [design-car](.claude/skills/design-car/SKILL.md) |
| Keep the frame rate up | [keep-it-light](.claude/skills/keep-it-light/SKILL.md) |
| Start a new neighbourhood | [add-area](.claude/skills/add-area/SKILL.md) |
| Pictures from inside the game | [photograph-in-game](.claude/skills/photograph-in-game/SKILL.md) |

## Rules

**Facts, not guesses.** Every surveyed entry names its photo (`_photo`) or says how it is known (`_note`). A sign nobody can read shows plain bars, never a made-up name.

**Photos are for reading.** Street photos are never textures and are never committed, and neither are sheets that show them beside the map. Your own photo of a place is fine as a source. Google Street View is not: its terms do not allow it.

**Only material we may share.** Textures and models must be CC0, public domain, or made here. Write the source of every logo in `assets/logos/SOURCES.md`. Do not add files from other tracks or mods, and do not copy from the São Paulo traffic mode: it carries no licence. Our traffic was written without reading its code, so if you have read that code, please leave `traffic/` to others.

**Mind the steering wheel.** A test in the game can turn a force-feedback wheel hard enough to hurt. Nothing may start the game or move the car unless the person at the wheel has just said yes.

**No keys.** Keep the Mapillary token in a file outside the repository.

## Before a pull request

1. Build the area, and check that `starting places, wrong` is 0 and no wall, kerb or footway blocks a lane.
2. For anything visible, add a picture of the map before and after. Passing checks do not mean it looks right.
3. For changes to the traffic, `bash tools/traffic.sh centro build` must pass.
4. Use one commit per change, with a message like `feat(survey): draw the fronts of rua sete`.

What you add is shared under the licences in [LICENSING.md](LICENSING.md): code MIT, facts about the city ODbL, pictures and models CC BY 4.0.
