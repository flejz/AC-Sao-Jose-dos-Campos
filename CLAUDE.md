# Working on this map

Assetto Corsa map of São José dos Campos, built by scripts from open data and street photos. People read [CONTRIBUTING.md](CONTRIBUTING.md) first; this page is for an assistant working in the folder.

## Use the guides, every time

Before a job from this table, open its guide in `.claude/skills/` and follow it, also when you think you remember it.

| You are about to | Guide |
|---|---|
| change or run anything in `pipeline/` or `survey/`, build or install | `build-area` |
| add shops, signs, wall colours, storeys | `survey-street` |
| model a church, mall, pub, park, cemetery or other known place | `add-landmark` |
| make the map larger or finish a new district | `add-area` |
| judge a picture, or say that something looks better | `compare-with-photos` |
| add many objects or textures, or hear "slow", "stutter", "fps" | `keep-it-light` |
| touch how vehicles drive, or install the traffic | `traffic` |
| design a car, its wheels or colours | `design-car` |
| need a picture or frame rate from the game | `photograph-in-game` |

## Leave them better than you found them

When a step was wrong, slow, missing, or you found a better way:

1. Put the better way into the tool, so that nobody has to remember it.
2. Correct the guide in the same commit. Replace the old sentence; do not add a diary.
3. A fault that a check should have caught: make the check catch it, and see it fail once before fixing the map.
4. A job done by hand twice becomes a script in `tools/` and a guide, or a step in one. Add it to the table above and to `CONTRIBUTING.md`.

## Never

- Start the game or move the car unless the player has said yes to this very start. The wheel can hurt.
- Read the São Paulo traffic mode (the one exception is told in the `traffic` guide), copy from other tracks or mods, or put photo pixels in the map.
- Use Google Street View, or print the Mapillary token.
- Commit sheets that show street photos.
- Say "works" for what only passed tests. Say "not seen in the game yet".
