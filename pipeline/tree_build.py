"""Procedural low-poly vegetation + street light for KB West Walk (no downloads, a few hundred tris each).

Writes pipeline/out/veg/:
  <kind>_leaves.glb / <kind>_trunk.glb   kinds: tree_round, tree_column, tree_palm, shrub
  street_light.glb
  leaf_atlas.png (2x2 leaf clusters, RGBA), palm_frond.png (RGBA)
Meshes are glTF Y-up metres, origin at the base. Leaf cards get "canopy" normals (pointing out from the
crown centre) so the foliage shades as a soft volume instead of flat cards.
"""
import math, random
from pathlib import Path
import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out" / "veg"
OUT.mkdir(parents=True, exist_ok=True)
rng = random.Random(7)
TOGL = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)


# ---------------------------------------------------------------- textures
def leaf_atlas(size=1024):
    S = size * 2                      # draw at 2x, downsample = anti-aliased edges
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    half = S // 2
    for t in range(4):
        ox, oy = (t % 2) * half, (t // 2) * half
        cx, cy = ox + half / 2, oy + half / 2
        narrow = t >= 2               # tiles 2,3: long narrow drooping leaves (Ashoka-like)
        for _ in range(1500 if not narrow else 1100):
            a = rng.uniform(0, 2 * math.pi)
            r = (rng.random() ** 0.75) * half * 0.44
            x, y = cx + r * math.cos(a), cy + r * math.sin(a)
            L = rng.uniform(30, 52) * (1.6 if narrow else 1.0)
            W = L * (0.18 if narrow else 0.45)
            ang = rng.uniform(0, 2 * math.pi) if not narrow else rng.uniform(math.pi * 0.35, math.pi * 0.65)
            g = rng.uniform(0.75, 1.15)
            col = (int(min(255, 74 * g)), int(min(255, 112 * g)), int(min(255, 40 * g)), 255)
            if rng.random() < 0.12:   # a few sunlit / yellowed leaves
                col = (int(110 * g), int(128 * g), int(52 * g), 255)
            pts = []
            for k in range(10):
                s = k / 9 * 2 - 1
                px, py = s * L / 2, (1 - s * s) ** 0.6 * W / 2
                pts.append((px, py))
            pts += [(px, -py) for px, py in reversed(pts)]
            ca, sa = math.cos(ang), math.sin(ang)
            d.polygon([(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in pts], fill=col)
        # small twigs
        for _ in range(6):
            a = rng.uniform(0, 2 * math.pi)
            d.line([(cx, cy), (cx + math.cos(a) * half * 0.35, cy + math.sin(a) * half * 0.35)], fill=(58, 44, 30, 255), width=3)
    img = img.resize((size, size), Image.LANCZOS)
    return bleed(img)


def palm_frond(w=256, h=1024):
    S = 2
    img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = w * S / 2
    for k in range(70):
        t = k / 69
        y = h * S * (0.04 + 0.94 * t)
        L = w * S * 0.48 * math.sin(math.pi * (0.15 + 0.8 * t)) ** 0.7
        for side in (-1, 1):
            g = rng.uniform(0.8, 1.1)
            col = (int(58 * g), int(96 * g), int(36 * g), 255)
            tip = (cx + side * L, y + L * 0.35)
            d.polygon([(cx, y - 6), tip, (cx, y + 10)], fill=col)
    d.line([(cx, 0), (cx, h * S)], fill=(92, 98, 52, 255), width=10)
    img = img.resize((w, h), Image.LANCZOS)
    return bleed(img)


def bleed(img):
    """Fill transparent pixels with the average leaf colour so mip-maps do not get dark halos."""
    a = np.asarray(img).astype(np.float32)
    m = a[..., 3] > 8
    mean = a[m][:, :3].mean(axis=0)
    rgb = a[..., :3].copy()
    rgb[~m] = mean
    out = np.dstack([rgb, a[..., 3]]).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


# ---------------------------------------------------------------- geometry helpers
class Builder:
    def __init__(self):
        self.v, self.n, self.uv, self.f = [], [], [], []

    def quad(self, p0, p1, p2, p3, uvs, normals, double=False):
        b = len(self.v)
        self.v += [p0, p1, p2, p3]
        self.n += normals
        self.uv += uvs
        self.f += [[b, b + 1, b + 2], [b, b + 2, b + 3]]
        if double:
            # back face as real geometry with the SAME (canopy) normals: the material is one-sided, so the
            # engine never flips the normal on the back of a card (that flip made half the leaves face inward)
            b = len(self.v)
            self.v += [p0, p1, p2, p3]
            self.n += normals
            self.uv += uvs
            self.f += [[b, b + 2, b + 1], [b, b + 3, b + 2]]

    def tri_mesh(self, verts, faces, normals, uvs=None):
        b = len(self.v)
        self.v += list(verts)
        self.n += list(normals)
        self.uv += list(uvs) if uvs is not None else [(0, 0)] * len(verts)
        self.f += [[a + b, c + b, e + b] for a, c, e in faces]

    def mesh(self):
        v = np.array(self.v, float) @ TOGL.T
        n = np.array(self.n, float) @ TOGL.T
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
        m = trimesh.Trimesh(v, np.array(self.f), vertex_normals=n, process=False,
                            visual=trimesh.visual.TextureVisuals(uv=np.array(self.uv, float)))
        # trimesh silently drops assigned normals when its cache is invalidated; check they survived
        assert np.allclose(np.asarray(m.vertex_normals), n, atol=1e-4), "authored normals lost"
        return m


def tile_uv(t):
    """Atlas tile t (0..3) as OpenGL-convention UVs (v up). Tile 0 = image top-left."""
    i, j = t % 2, t // 2
    u0, u1 = i * 0.5, i * 0.5 + 0.5
    v1, v0 = 1 - j * 0.5, 1 - j * 0.5 - 0.5
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def rot(axis, ang):
    return trimesh.transformations.rotation_matrix(ang, axis)[:3, :3]


def cluster(b, c, size, centre, tiles, droop=0.0, nblend=0.75):
    """Two crossed cards at c. Normals blend 'away from crown centre' with the card normal."""
    yaw = rng.uniform(0, math.pi)
    for k in range(2):
        a = yaw + k * math.pi / 2
        R = rot([0, 0, 1], a) @ rot([1, 0, 0], rng.uniform(-0.5, 0.5) + droop)
        h = size / 2
        corners = [R @ np.array(p) for p in ((-h, 0, -h), (h, 0, -h), (h, 0, h), (-h, 0, h))]
        pts = [np.array(c) + q for q in corners]
        nrm = []
        for p in pts:
            o = p - np.array(centre)
            o = o / (np.linalg.norm(o) + 1e-6)
            o = o * nblend + np.array([0, 0, 1.0]) * (1 - nblend)
            nrm.append(o)
        b.quad(*pts, uvs=tile_uv(rng.choice(tiles)), normals=nrm, double=True)


def tube(b, path, radii, sides=7):
    """Tapered tube along a polyline path (list of 3D points)."""
    path = [np.array(p, float) for p in path]
    rings = []
    for i, p in enumerate(path):
        t = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        t /= np.linalg.norm(t) + 1e-9
        up = np.array([1.0, 0, 0]) if abs(t[2]) > 0.9 else np.array([0, 0, 1.0])
        x = np.cross(t, up); x /= np.linalg.norm(x)
        y = np.cross(t, x)
        rings.append([(p + radii[i] * (math.cos(a) * x + math.sin(a) * y), math.cos(a) * x + math.sin(a) * y)
                      for a in np.linspace(0, 2 * math.pi, sides, endpoint=False)])
    verts, norms, faces, uvs = [], [], [], []
    for i, ring in enumerate(rings):
        for k, (p, n) in enumerate(ring):
            verts.append(p); norms.append(n); uvs.append((k / sides, i / max(1, len(rings) - 1)))
    for i in range(len(rings) - 1):
        for k in range(sides):
            a, c = i * sides + k, i * sides + (k + 1) % sides
            faces += [[a, c, c + sides], [a, c + sides, a + sides]]
    b.tri_mesh(verts, faces, norms, uvs)


def save(m, name):
    m.export(OUT / f"{name}.glb", include_normals=True)
    print(f"{name:22s} {len(m.faces):5d} tris")


# ---------------------------------------------------------------- species
def tree_round():
    lv, tr = Builder(), Builder()
    tube(tr, [(0, 0, 0), (0.05, 0, 1.6), (0, 0.05, 3.0), (0.05, 0.05, 4.3)], [0.24, 0.2, 0.15, 0.1])
    for k in range(5):
        a = k / 5 * 2 * math.pi + rng.uniform(-0.3, 0.3)
        z0 = rng.uniform(2.4, 3.4)
        tube(tr, [(0, 0, z0), (math.cos(a) * 1.0, math.sin(a) * 1.0, z0 + 0.9), (math.cos(a) * 2.0, math.sin(a) * 2.0, z0 + 1.9)],
             [0.09, 0.06, 0.035], sides=5)
    centre = (0, 0, 5.4)
    for _ in range(170):
        u = np.array([rng.gauss(0, 1) for _ in range(3)]); u /= np.linalg.norm(u)
        r = rng.random() ** 0.35
        c = (u[0] * 3.4 * r, u[1] * 3.4 * r, 5.4 + u[2] * 2.6 * r)
        if c[2] < 3.2:
            continue
        cluster(lv, c, rng.uniform(1.7, 2.4), centre, [0, 1])
    return lv.mesh(), tr.mesh()


def tree_column():
    lv, tr = Builder(), Builder()
    tube(tr, [(0, 0, 0), (0, 0.03, 4), (0.02, 0, 9.5)], [0.16, 0.1, 0.05])
    for _ in range(140):
        z = 1.4 + (rng.random() ** 0.8) * 9.6
        rmax = 1.5 * (1 - (z - 1.4) / 10.0) ** 0.8 + 0.25
        a = rng.uniform(0, 2 * math.pi)
        r = rmax * (0.55 + 0.45 * rng.random())
        cluster(lv, (math.cos(a) * r, math.sin(a) * r, z), rng.uniform(1.1, 1.6), (0, 0, z), [2, 3], droop=0.25, nblend=0.85)
    return lv.mesh(), tr.mesh()


def tree_palm():
    lv, tr = Builder(), Builder()
    lean = (rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4))
    H = 8.0
    path = [(lean[0] * (t ** 2), lean[1] * (t ** 2), H * t) for t in np.linspace(0, 1, 9)]
    tube(tr, path, list(np.linspace(0.24, 0.17, 9)), sides=8)
    top = np.array(path[-1])
    for k in range(14):
        a = k / 14 * 2 * math.pi + rng.uniform(-0.15, 0.15)
        elev = rng.uniform(0.35, 0.9)
        L, W, segs = rng.uniform(4.0, 4.8), 1.1, 5
        d = np.array([math.cos(a), math.sin(a), 0.0])
        side = np.array([-math.sin(a), math.cos(a), 0.0])
        pts = []
        p = top.copy()
        for s in range(segs + 1):
            t = s / segs
            ang = elev - t * 1.5                     # arches up, then droops
            if s:
                p = p + (d * math.cos(ang) + np.array([0, 0, math.sin(ang)])) * (L / segs)
            pts.append(p.copy())
        for s in range(segs):
            p0, p1 = pts[s], pts[s + 1]
            w0 = W * (0.5 + 0.5 * math.sin(math.pi * (0.1 + 0.8 * s / segs)))
            w1 = W * (0.5 + 0.5 * math.sin(math.pi * (0.1 + 0.8 * (s + 1) / segs)))
            v0, v1 = s / segs, (s + 1) / segs
            n = np.cross(side, p1 - p0); n /= np.linalg.norm(n)
            n = n * 0.6 + (p0 - top) / (np.linalg.norm(p0 - top) + 1e-6) * 0.4 + np.array([0, 0, 0.3])
            lv.quad(p0 - side * w0 / 2, p0 + side * w0 / 2, p1 + side * w1 / 2, p1 - side * w1 / 2,
                    uvs=[(0, v0), (1, v0), (1, v1), (0, v1)], normals=[n] * 4, double=True)
    return lv.mesh(), tr.mesh()


def shrub():
    lv = Builder()
    centre = (0, 0, 0.3)
    for _ in range(26):
        u = np.array([rng.gauss(0, 1) for _ in range(3)]); u[2] = abs(u[2]); u /= np.linalg.norm(u)
        r = rng.random() ** 0.4
        cluster(lv, (u[0] * 0.75 * r, u[1] * 0.75 * r, 0.25 + u[2] * 0.55 * r), rng.uniform(0.6, 0.85), centre, [0, 1, 2, 3])
    return lv.mesh()


def street_light():
    b = Builder()
    tube(b, [(0, 0, 0), (0, 0, 9.0)], [0.1, 0.06], sides=8)
    tube(b, [(0, 0, 8.7), (-0.9, 0, 9.05), (-1.9, 0, 9.1)], [0.045, 0.04, 0.04], sides=6)
    head = trimesh.creation.box(extents=[0.7, 0.28, 0.12])
    head.apply_translation([-2.1, 0, 9.08])
    b.tri_mesh(head.vertices, head.faces, head.vertex_normals)
    return b.mesh()


def car(length=4.4, width=1.8):
    """Low-poly hatch/sedan: bevelled body + cabin (paint) and glass/tyres (dark), separate meshes."""
    body, dark = Builder(), Builder()
    def add_box(b, c, e):
        m = trimesh.creation.box(extents=e)
        m.apply_translation(c)
        b.tri_mesh(m.vertices, m.faces, m.vertex_normals)
    L, W = length, width
    add_box(body, (0, 0, 0.55), (L, W, 0.5))                       # lower body
    add_box(body, (0.35 * L / 2 - 0.1, 0, 0.52), (L - 0.5, W + 0.02, 0.3))
    cab = trimesh.creation.box(extents=[L * 0.5, W * 0.86, 0.45])
    v = cab.vertices
    v[(v[:, 2] > 0) & (v[:, 0] > 0), 0] -= 0.35                    # raked windscreen
    v[(v[:, 2] > 0) & (v[:, 0] < 0), 0] += 0.2                     # rear slope
    cab.vertices = v
    cab.apply_translation([-0.1, 0, 1.02])
    dark.tri_mesh(cab.vertices, cab.faces, cab.vertex_normals)    # cabin reads as glass from outside
    roof = trimesh.creation.box(extents=[L * 0.36, W * 0.8, 0.04])
    roof.apply_translation([-0.15, 0, 1.25])
    body.tri_mesh(roof.vertices, roof.faces, roof.vertex_normals)
    for x in (L * 0.32, -L * 0.32):
        for y in (W / 2 - 0.12, -W / 2 + 0.12):
            w = trimesh.creation.cylinder(radius=0.32, height=0.22, sections=12)
            w.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
            w.apply_translation([x, y, 0.32])
            dark.tri_mesh(w.vertices, w.faces, w.vertex_normals)
    return body.mesh(), dark.mesh()


def hedge(length=2.0, width=0.7, height=0.9):
    """Clipped hedge block: a box of leaf cards (reads as dense foliage, not a green brick)."""
    lv = Builder()
    for _ in range(int(length * 22)):
        c = (rng.uniform(-length / 2, length / 2), rng.uniform(-width / 2, width / 2), rng.uniform(0.15, height))
        cluster(lv, c, rng.uniform(0.45, 0.6), (c[0], 0, height * 0.4), [0, 1], nblend=0.6)
    return lv.mesh()


if __name__ == "__main__":
    leaf_atlas().save(OUT / "leaf_atlas.png")
    palm_frond().save(OUT / "palm_frond.png")
    for name, fn in (("tree_round", tree_round), ("tree_column", tree_column), ("tree_palm", tree_palm)):
        lv, tr = fn()
        save(lv, f"{name}_leaves")
        save(tr, f"{name}_trunk")
    save(shrub(), "shrub_leaves")
    save(street_light(), "street_light")
    cb, cd = car()
    save(cb, "car_body")
    save(cd, "car_dark")
    save(hedge(), "hedge_leaves")
