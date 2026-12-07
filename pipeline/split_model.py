"""Crop, clean and split the baked SKP scene into UE-ready GLBs.

Reads pipeline/cache/scene.pkl (from bake_scene.py) and writes pipeline/out/:
  below.glb  - everything under CUT_Z (ground floor, plaza, basement tops, site)
  above.glb  - everything over CUT_Z (upper podium + tower), hidden in cutaway mode
Each GLB holds one mesh per material ("M_<material>"), triangles sliced exactly
at CUT_Z so the cutaway edge is clean. Coordinates: metres, glTF Y-up, same
origin as the SKP (so pipeline-generated shop geometry lines up 1:1).
"""
import json, pickle, re, sys, collections
from pathlib import Path
import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)

CUT_Z = float(sys.argv[1]) if len(sys.argv) > 1 else 5.8      # metres, Z-up
CROP = (-30.0, -40.0, 170.0, 170.0)                           # xmin, ymin, xmax, ymax (Z-up)
ZMIN = -30.0                                                  # drop the -139 m stray planes
DROP_PATH = re.compile(r"Component_2143194|Component_778528|Component_2898079|Clipping Box|^ROOT / Image$", re.I)
DROP_LAYER = {"[TSE] Point Cloud Clipping Box", "A-DIM", "A-TEXT", "A-GRID", "A-GRID-TAG", "Defpoints"}

sys.setrecursionlimit(100000)
scene = pickle.load(open(CACHE / "scene.pkl", "rb"))
mats = scene.gltf_materials
meta = scene.mesh_index

def mat_name(i):
    m = mats[i] if 0 <= i < len(mats) else {}
    n = (m.get("name") or f"mat{i}")
    return re.sub(r"[^A-Za-z0-9_]+", "_", n).strip("_") or f"mat{i}"

buckets = {"below": collections.defaultdict(list), "above": collections.defaultdict(list)}
stats = collections.Counter()
for p in scene.surface_primitives:
    md = meta.get(p.geom_name)
    path = getattr(md, "path", "") or ""
    layer = getattr(md, "layer", "") or ""
    if DROP_PATH.search(path) or layer in DROP_LAYER:
        stats["drop_rule"] += 1; continue
    v = np.asarray(p.positions, dtype=np.float64).reshape(-1, 3)
    f = np.asarray(p.indices, dtype=np.int64).reshape(-1, 3)
    if len(f) == 0:
        continue
    # glTF Y-up -> Z-up for tests: X=x, Y=-z, Z=y
    xz = np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])
    c = xz.mean(axis=0); lo = xz.min(axis=0); hi = xz.max(axis=0)
    if not (CROP[0] <= c[0] <= CROP[2] and CROP[1] <= c[1] <= CROP[3]) or hi[2] < ZMIN:
        stats["drop_crop"] += 1; continue
    if (hi[0] - lo[0]) > 400 or (hi[1] - lo[1]) > 400:
        stats["drop_huge"] += 1; continue
    # UVs dropped on purpose: UE materials use world-aligned (triplanar) mapping
    mesh = trimesh.Trimesh(vertices=v, faces=f, process=False)
    # GF interior columns come from the deck plan (pipeline/plan_build.py); drop the model's
    # (the SKP option differs from the latest plan by ~1.4 m in the west-centre bay)
    fw, fd, fh = hi - lo
    if (hi[2] <= CUT_Z + 0.5 and lo[2] < 1.0 and fw < 1.6 and fd < 1.6 and fh > 3.0
            and 25 < c[0] < 107 and 31 < c[1] < 119):
        stats["drop_gf_column"] += 1; continue
    name = mat_name(p.material_index)
    # in Y-up frame the cut plane is y = CUT_Z
    if hi[2] <= CUT_Z:
        buckets["below"][name].append(mesh)
    elif lo[2] >= CUT_Z:
        buckets["above"][name].append(mesh)
    else:
        for side, normal in (("below", [0, -1, 0]), ("above", [0, 1, 0])):
            try:
                part = mesh.slice_plane([0, CUT_Z, 0], normal)
            except Exception:
                part = None
            if part is not None and len(part.faces):
                buckets[side][name].append(part)
        stats["sliced"] += 1
    stats["kept"] += 1

print(dict(stats))

# GF interior comes from the deck plan (plan_build.py). Remove the model's own GF walls/panels
# inside the building footprint (keep slab z<=0.6, the site, and the atrium elements).
FOOT = (26.0, 31.0, 107.0, 119.0)
ATRIUM = (50.0, 50.0, 92.0, 92.0)
from shapely.geometry import shape, Polygon, Point
from shapely.ops import unary_union
from shapely.prepared import prep
_shops = json.load(open(OUT / "shops.json"))["shops"]
SHOP_AREA = prep(unary_union([Polygon([p[:2] for p in s["poly"]]).buffer(0.25) for s in _shops]))
removed = 0
for name, parts in buckets["below"].items():
    kept = []
    for m in parts:
        c = m.triangles_center              # glTF frame: x, height, -Y
        X, Z, Y = c[:, 0], c[:, 1], -c[:, 2]
        inside = (X > FOOT[0]) & (X < FOOT[2]) & (Y > FOOT[1]) & (Y < FOOT[3]) & (Z > 0.6) & (Z < CUT_Z)
        atr = (X > ATRIUM[0]) & (X < ATRIUM[2]) & (Y > ATRIUM[1]) & (Y < ATRIUM[3])
        # atrium keeps only what is outside the plan's shops; long slicing slivers always go
        in_shop = np.zeros(len(X), bool)
        for i in np.nonzero(inside & atr)[0]:
            in_shop[i] = SHOP_AREA.contains(Point(X[i], Y[i]))
        tri = m.triangles
        edge = np.max(np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2), axis=1)
        drop = inside & (~atr | in_shop | (edge > 10.0))
        removed += int(drop.sum())
        if drop.all():
            continue
        if drop.any():
            m = m.submesh([np.nonzero(~drop)[0]], append=True)
        kept.append(m)
    buckets["below"][name] = kept
buckets["below"] = collections.defaultdict(list, {k: v for k, v in buckets["below"].items() if v})
print("removed model GF interior triangles:", removed)
report = {}
for side, groups in buckets.items():
    sc = trimesh.Scene()
    tris = 0
    for name, parts in sorted(groups.items()):
        m = trimesh.util.concatenate(parts)
        tris += len(m.faces)
        sc.add_geometry(m, node_name=f"M_{name}", geom_name=f"M_{name}")
    sc.export(OUT / f"{side}.glb")
    report[side] = {"meshes": len(groups), "tris": tris}
    print(side, report[side], flush=True)

# material table for UE material mapping: name -> colour, alpha, kind
GLASS = re.compile(r"glass|translucent|frosted|window", re.I)
used = sorted({n for g in buckets.values() for n in g})
table = {}
for i, m in enumerate(mats):
    n = mat_name(i)
    if n not in used or n in table:
        continue
    pbr = m.get("pbrMetallicRoughness", {}) or {}
    col = pbr.get("baseColorFactor", [0.7, 0.7, 0.7, 1.0])
    kind = "glass" if (GLASS.search(n) or col[3] < 0.95) else "surface"
    table[n] = {"color": [round(c, 4) for c in col], "kind": kind,
                "textured": "baseColorTexture" in pbr}
json.dump({"cut_z": CUT_Z, "report": report, "materials": table},
          open(OUT / "split_report.json", "w"), indent=1)
print("materials:", len(table), "glass:", sum(1 for t in table.values() if t["kind"] == "glass"))

# SketchUp exported every face twice (front + back material, exactly overlapping): drop the duplicates,
# otherwise they z-fight and the ground/walls flash
import dedupe_glb  # noqa: E402
for side in ("below", "above"):
    dedupe_glb.run(OUT / f"{side}.glb")
