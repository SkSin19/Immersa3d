# KB West Walk: Unreal POC, 5-day build

Claude builds it. Unreal can be driven entirely by scripts (command-line Python, build tools), with computer use for anything that needs the editor window. Only the steps that need you are listed below.

## Delivered on day 5
- Exterior shots of KB's own towers and podium: 4–6 camera angles, realistic materials, sun and sky, trees.
- A "Ground Floor" button that fades away the upper building.
- All ~150 shops at true size from the SketchUp model's CAD linework. Each has glass fronts, sign bands, GF-xx numbers and green/yellow/red status volumes.
- Click a shop to see a panel with number, area (from the model) and status (placeholder).
- 3 walk-in viewpoints: the atrium, the Mini Anchor, and 1 dressed shop. The other shops are lit, empty shells.
- A packaged .exe for the RTX 5060 laptop, plus a backup film.

## Not included
Upper-floor interaction, a city map, a lead form, web streaming, interiors for every shop, and real shop data (the placeholder CSV is swapped in once the client sends theirs).

## Schedule
| Day | Claude does |
|---|---|
| 1 | Create the project, import the SketchUp model, strip CAD clutter and the surrounding area, extract the shop outlines |
| 2 | Exterior materials, lighting, landscaping, camera angles |
| 3 | Generate all the shops, the atrium, escalators and lift |
| 4 | Interaction (ground-floor toggle, shop click, info panel, viewpoints) and the 3 hero interiors (Fab, Megascans and Meshy props) |
| 5 | Performance tuning on the RTX 5060, packaged build, backup film, fixes |

If time runs short, the hero interiors shrink first.

## Needs you (a few minutes each)
- Sign in to the Epic Games Launcher and start the Unreal Engine install. The account sign-in and licence acceptance must be yours.
- Approve the Visual Studio Build Tools install.
- Sign in to Fab and Meshy when assets are needed.
- Client photos and the shop list, whenever they arrive.
