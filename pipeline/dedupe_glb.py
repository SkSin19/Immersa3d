"""Remove coincident duplicate triangles from a GLB, in place (fixes z-fighting "flashing" surfaces).

SketchUp faces carry a front AND a back material; the export wrote both sides as separate, exactly
overlapping triangles (40% of below.glb, 66% of above.glb). With two-sided materials the GPU draws both
and they fight for every pixel -> the ground and walls flash. For each group of coincident triangles we
keep one:
  1. drop SketchUp's default back material ("mat1") when another material is present
  2. horizontal faces: keep the one facing up (the side seen from above)
  3. vertical faces: keep the one facing away from the building centre (the outside)

  python dedupe_glb.py out/below.glb out/above.glb
"""
import sys
from pathlib import Path
import numpy as np
import trimesh

BACK = {"M_mat1"}
CENTRE_XZ = np.array([66.0, -74.0])      # building centre in glTF (x, z) = model (x, -y)


def run(path):
    path = Path(path)
    s = trimesh.load(path)
    names = list(s.geometry)
    geoms = [s.geometry[n] for n in names]
    keys, mesh_id, normals, cents = [], [], [], []
    for i, g in enumerate(geoms):
        v = np.round(g.vertices * 50).astype(np.int64)            # 2 cm grid
        tri = v[g.faces]                                           # (F,3,3)
        # sort the 3 vertices of each triangle so winding/rotation does not matter
        flat = tri.reshape(-1, 3)
        k = flat[:, 0] * 1_000_003 ** 2 + flat[:, 1] * 1_000_003 + flat[:, 2]
        k = np.sort(k.reshape(-1, 3), axis=1)
        keys.append(k)
        mesh_id.append(np.full(len(k), i))
        normals.append(g.face_normals)
        cents.append(g.triangles_center)
    K = np.concatenate(keys)
    M = np.concatenate(mesh_id)
    N = np.concatenate(normals)
    C = np.concatenate(cents)
    _, inv, cnt = np.unique(K, axis=0, return_inverse=True, return_counts=True)
    inv = inv.ravel()
    dup = np.where(cnt[inv] > 1)[0]
    # score: higher wins. back material loses; then up-facing / outward-facing wins
    is_back = np.isin(np.array(names)[M], list(BACK))
    horiz = np.abs(N[:, 1]) > 0.7
    out = (C[:, [0, 2]] - CENTRE_XZ)
    outward = (N[:, 0] * out[:, 0] + N[:, 2] * out[:, 1]) > 0
    score = np.where(horiz, N[:, 1], outward.astype(float)) - is_back * 10.0
    keep = np.ones(len(K), bool)
    # within each duplicate group keep the best-scoring triangle only
    g = inv[dup]
    order = np.lexsort((-score[dup], g))
    sg = g[order]
    first = np.ones(len(sg), bool)
    first[1:] = sg[1:] != sg[:-1]
    keep[dup[order[~first]]] = False
    removed = int((~keep).sum())
    off = 0
    sc = trimesh.Scene()
    for i, (n, gm) in enumerate(zip(names, geoms)):
        kf = keep[off: off + len(gm.faces)]
        off += len(gm.faces)
        if not kf.any():
            continue
        m = gm.copy()
        m.update_faces(kf)
        m.remove_unreferenced_vertices()
        sc.add_geometry(m, node_name=n, geom_name=n)
    sc.export(path)
    print(f"{path.name}: removed {removed} of {len(K)} duplicate triangles")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        run(p)
