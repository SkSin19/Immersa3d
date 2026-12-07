# KB West Walk POC: progress log

## Done (day 1, 7 Dec 2026)
1. **Read the SketchUp model** with an open-source reader; no SketchUp needed.
   - The building occupies about 110 × 120 m of the site.
   - The far-off clutter (up to 2.9 km away, planes at -139 m, a 1.8 km ground image) is identified and dropped.
2. **Checked the model's ground floor.** It has the shell, all columns, cores, the oval atrium and escalators, but not the shop partitions.
3. **Found the full ground-floor plan** on page 2 of the sales deck, at 9933 × 7016 px (about 2 cm per pixel). The deck also has plans for every other floor.
4. **Extracted the shops automatically** from that plan.
   - 139 shops: GF-01…68, A-01…08, B-01…39 (Mini Anchor kiosks), C-01…27.
   - Labels read by OCR; the 14 unclear ones checked by eye (`pipeline/labels_fix.json`).
5. **Aligned the plan to the model** by matching 37 columns, with an average error of **3.5 cm**.
   - In the west-centre bay the deck plan differs from the SketchUp option by about 1.4 m. The newer deck plan is used for the interior.
6. **Generated the ground-floor interior** (`pipeline/out/gf_arch.glb`): partitions, glass shopfronts with mullions, sign bands, columns and shop floors.
7. **Split the model for the cutaway**:
   - `below.glb`: under 5.8 m (shell and site)
   - `above.glb`: over 5.8 m (lifts away when you press "Ground Floor")
8. **Wrote `pipeline/out/shops.json`**: every shop's outline, area in m², placeholder status, and 5 viewpoints (Atrium, Atrium North, Mini Anchor, West Frontage, East Frontage).
9. **Wrote the Unreal project** (`KBWestWalk/`), all in code with no hand-made Blueprints:
   - Orbit camera, smooth flights, rotate-only interior views
   - Shop volumes coloured by status, with number labels, hover and click
   - "Ground Floor" cutaway that lifts the upper building away and hides it
   - On-screen UI: title, legend with counts, shop panel (m² / sq ft / status / Walk in), bottom bar
   - Scripts to create the materials and build the level (import, Nanite, sun, sky, fog, clouds, post-processing)
   - `kb.ps1`: one command each for build, level, play and package
10. **Installed tools**: Visual Studio Build Tools (C++ compiler). Fixed the Epic launcher error SU-PQR1622, which now starts with the failing prerequisite step skipped.

## Done (day 1, continued)
11. **Unreal project compiles and runs.** Added the .NET 4.8 SDK the build needed. `kb.ps1 build` succeeds.
12. **Level `KB_Main` builds from scripts** (`kb.ps1 level`): materials, Poly Haven textures, the 3 models, Nanite, sun/sky/clouds/haze, ground to the horizon. Re-runs reuse the big upper-floor import unless its file changed (about 4 minutes instead of 15).
13. **Realistic materials:** the SketchUp placeholder colours are mapped to real looks (`Scripts/kb_matmap.py`): marble corridors, bare-concrete shops, plaster walls, grey/bronze facade panels, paving, asphalt, grass.
14. **Ground floor fixed up:** old model walls inside the mall removed (the client plan is used instead); a continuous floor slab added under corridors and the atrium.
15. **Automatic check tour** (`kb.ps1 shots`): runs the real walkthrough with `-KBShots`, flies through 7 views and saves screenshots to `KBWestWalk/Saved/Screenshots/WindowsEditor/`. Verified: exterior, cutaway with status colours and shop labels, shop info card, atrium, walk-in shop interior, frontage.
16. Bugs found and fixed through the tour: sun pointing below the horizon, sun 10,000x too dim, a textured material that failed to compile, status colours invisible in daylight, unreadable buttons, broken "m²" text, holes in the ground, grimy concrete texture.

## Done (day 2, 7 Dec 2026)
17. **Tiled ground floor:** a new tile material (`M_KB_Tiled`) draws real tile joints in the material. Shop floors use 60×60 porcelain, corridors and atrium 80×80 polished marble, walls 60×120 wall tiles, columns marble cladding, and the plaza 60×60 and 30×60 pavers. The joints fade out with distance, so there is no shimmer.
18. **Less repetition:** every textured surface blends in a 5× larger copy of its own texture. This breaks up the visible repeat on the plaza and the ground.
19. **Surroundings** (`pipeline/env_build.py`, `pipeline/tree_build.py`):
    - A road grid with footpaths, kerbs, lane markings, a zebra crossing and a planted median on the 36 m main road.
    - 24 neighbour blocks: residential towers, offices, plotted housing and parks, plus a distant skyline. Windows come from a procedural facade material (`M_KB_Facade`), so the geometry stays light.
    - About 1,900 low-poly generated trees (round, columnar Ashoka-type, palms along the plaza), 300 median shrubs and 47 street lights. All are drawn as GPU instances (`AKBTreeField`); only trees within 260 m cast shadows.
20. **Stability / photoreal settings:**
    - Shadow edges are noise-free.
    - TSR flicker damping, and calmer Lumen GI.
    - Volumetric fog is off. Height fog still gives the haze.
    - 75% render resolution, VSync on, capped at 60 fps.
    - Local exposure softens harsh shade, and sky fill is raised.
    - Exposure is locked per view. The cutaway is now an instant hide, and the upper building is static.

21. **Flashing fixed:**
    - Cause 1: the SketchUp model had duplicate front and back faces. `pipeline/dedupe_glb.py` removes them, and `split_model.py` now runs it automatically.
    - Cause 2: the lighting cache overflowed. The surroundings and trees are now kept out of it.
    - Checked with paired frames 0.4 s apart: under 0.1% of pixels change.
22. **One-click launcher:** `KB West Walk Showcase.exe` (project root, plus a desktop shortcut) opens the live project full-screen. Any rebuild is picked up on the next launch without re-packaging. Pass `-windowed` for a 1600×900 window.
23. **New interface:**
    - A left navigation rail with Overview (Exterior, Ground Floor Plan), all walk-through views and Exit.
    - A shop card with area in m² and sq ft, clear height, a status chip, Walk In and Close.
    - A context bar at the bottom with "Back to plan".
    - The active view is highlighted. The tour (`kb.ps1 shots`) now clicks every walk-through button and screenshots each one.
24. **Premium fashion boutique fit-out in GF-11** (`pipeline/boutique_build.py`), generic with no brand or logo:
    - Marble floor, walnut panelling with brass trim, and lit glass shelving.
    - Garment rails, mannequins, a centre table and a mirror.
    - Abstract art and warm 3200 K lights.
    - Reachable from the "Fashion Boutique" button or via Walk In on GF-11.
25. **Surroundings upgraded:**
    - About 300 cars driving on the left with a realistic colour mix, and a clear-coat paint finish.
    - Hedges along the plaza.
    - Fuller tree canopies. The leaf cards now carry real back faces with outward normals, so they light properly.
    - Warmer colour grading.
26. **Grey surroundings fixed:**
    - Cause: the scripted materials lacked the "instanced mesh" and "Nanite" usage flags. In the showcase, Unreal silently drew the grey default material instead, on 45 materials (trees, cars, roads, neighbour facades, boutique).
    - Fix: every material is now created with these flags (`kb_materials.flag_usage`).
    - Check: the game log reports 0 "missing usage flag" warnings.

## Next
1. Hero interiors: Atrium, Mini Anchor and one south-frontage shop, using Fab/Megascans and Meshy props.
2. `kb.ps1 package`: Shipping .exe, plus a backup film rendered with Movie Render Queue.
3. Final tuning on the RTX 5060 laptop: copy the project across, use hardware ray-traced lighting and DLSS.

## Known limits
- Shop status and tenants are placeholders until the client sends the list.
- Areas are measured inside the drawn walls (close to carpet area), not super built-up area.
- The GTX 1650 here runs software-only lighting; the RTX laptop will look better.
- Red 'Lumen surface cache' messages appear in dev runs on this GPU only; the packaged Shipping build doesn't show them.
