"""Parse the SKP once, bake the scene (including hidden tags), and cache it.

Outputs (pipeline/cache/):
  scene.pkl    - pickled openskp Scene (meshes + loose-edge curve sets)
  curves.json  - every loose-edge run: layer, path, name, closed, points (m, Z-up)
"""
import json, pickle, sys, time
from pathlib import Path
from openskp import SkpFile

ROOT = Path(__file__).resolve().parent
SRC = ROOT.parent / "KB Commercial-3Doption2 FINAL.skp"
OUT = ROOT / "cache"
OUT.mkdir(exist_ok=True)

t = time.time()
skp = SkpFile.open(str(SRC))
skp.parse()
print(f"parsed {time.time()-t:.0f}s", flush=True)
scene = skp.build_scene(include_curve_sets=True, include_hidden=True)
print(f"baked {time.time()-t:.0f}s prims={len(scene.glb_primitives)} curves={len(scene.curve_sets)}", flush=True)

curves = []
for c in scene.curve_sets:
    pts = [(round(x, 4), round(-z, 4), round(y, 4)) for (x, y, z) in c.points_m]  # glTF Y-up -> Z-up
    curves.append({"layer": c.layer, "path": c.path, "name": c.name,
                   "def": c.definition_name, "closed": c.closed, "pts": pts})
json.dump(curves, open(OUT / "curves.json", "w"), separators=(",", ":"))
print("curves.json written", flush=True)

sys.setrecursionlimit(100000)
with open(OUT / "scene.pkl", "wb") as f:
    pickle.dump(scene, f, protocol=pickle.HIGHEST_PROTOCOL)
print(f"done {time.time()-t:.0f}s", flush=True)
