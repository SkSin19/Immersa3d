"""Find duplicate (coincident) triangles across meshes in a GLB - the cause of z-fighting flicker."""
import sys, collections
import numpy as np, trimesh
f = sys.argv[1]
s = trimesh.load(f)
keys, owner, area, nz = [], [], [], []
for n, g in s.geometry.items():
    v = np.round(g.vertices * 50).astype(np.int64)        # 2 cm grid
    t = v[g.faces]                                         # (F,3,3)
    t = np.sort(t.view([('', t.dtype)] * 3).reshape(len(t), 3), axis=1).view(np.int64).reshape(len(t), 9)
    keys.append(t); owner += [n] * len(t); area.append(g.area_faces); nz.append(g.face_normals[:, 1])
K = np.concatenate(keys); A = np.concatenate(area); NY = np.concatenate(nz); O = np.array(owner)
_, inv, cnt = np.unique(K, axis=0, return_inverse=True, return_counts=True)
dup = cnt[inv] > 1
pairs = collections.Counter()
groups = collections.defaultdict(list)
for i in np.where(dup)[0]:
    groups[inv[i]].append(i)
for g in groups.values():
    names = tuple(sorted(set(O[g])))
    pairs[names] += A[g[0]]
print(f, "duplicate triangles:", int(dup.sum()), "of", len(K))
for k, v in pairs.most_common(25):
    print(round(v), k)
