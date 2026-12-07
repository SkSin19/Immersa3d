"""Surroundings for KB West Walk: road grid, footpaths, neighbour buildings, tree/light placements.

Writes pipeline/out/:
  env.glb          one mesh per material ("M_ENV_<role>"), glTF Y-up metres, same frame as below.glb
  env_scatter.json tree / shrub / street-light placements in model metres (Z-up), for UE instancing

Kept deliberately light: buildings are plain boxes (the facade material draws the windows), trees and
lights are GPU instances. Deterministic (fixed seed) so rebuilds do not reshuffle the city.
"""
import json, math, random
from pathlib import Path
import numpy as np
import trimesh
from shapely.geometry import Polygon, box as sbox, Point
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
rng = random.Random(20261207)

# ---------------------------------------------------------------- site frame (model metres, Z-up)
SITE = (-14.3, -29.3, 157.5, 134.2)        # below.glb extents
BUILDING = (22.0, 29.0, 109.0, 120.0)      # tower footprint: keep trees off it
FOCUS = (66.0, 74.0)

# road centre lines. The site block is bounded by: south main road (36 m), west/east/north (20 m)
X_ROADS = [-26.0 + k * 196.0 for k in range(-3, 4)]    # x = const roads (run north-south)
Y_ROADS = [-46.5 + k * 193.5 for k in range(-3, 4)]    # y = const roads (run east-west)
MAIN_Y = -46.5
PLAZA_Z = -0.07                                         # front plaza paving level
EXTENT = 640.0                                          # roads run out to +- this around the focus


def road_width(axis, c):
    return 36.0 if (axis == "y" and abs(c - MAIN_Y) < 1) else 20.0


parts = {k: [] for k in ("Road", "Marking", "Footpath", "Kerb", "Median", "Pad",
                         "FacadeRes", "FacadeOffice", "FacadeHouse", "Roof")}
colors = {k: [] for k in parts}     # per-part list of per-mesh vertex colours (facades only)


def slab(poly, z0, z1, part, vcol=None):
    """Extrude a shapely polygon (or multipolygon) between z0..z1 (Z-up metres)."""
    geoms = getattr(poly, "geoms", [poly])
    for g in geoms:
        if g.is_empty or g.area < 0.05:
            continue
        m = trimesh.creation.extrude_polygon(g, z1 - z0)
        m.apply_translation([0, 0, z0])
        parts[part].append(m)
        colors[part].append(vcol)


def boxm(x0, y0, x1, y1, z0, z1, part, vcol=None):
    m = trimesh.creation.box(extents=[x1 - x0, y1 - y0, z1 - z0])
    m.apply_translation([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    parts[part].append(m)
    colors[part].append(vcol)


# ---------------------------------------------------------------- roads, footpaths, kerbs, markings
lo, hi = FOCUS[0] - EXTENT, FOCUS[0] + EXTENT
loy, hiy = FOCUS[1] - EXTENT, FOCUS[1] + EXTENT
road_polys, foot_polys = [], []
for c in X_ROADS:
    w = road_width("x", c)
    road_polys.append(sbox(c - w / 2 + 3, loy, c + w / 2 - 3, hiy))
    foot_polys += [sbox(c - w / 2, loy, c - w / 2 + 3, hiy), sbox(c + w / 2 - 3, loy, c + w / 2, hiy)]
for c in Y_ROADS:
    w = road_width("y", c)
    fp = 4.0 if w > 30 else 3.0
    road_polys.append(sbox(lo, c - w / 2 + fp, hi, c + w / 2 - fp))
    foot_polys += [sbox(lo, c - w / 2, hi, c - w / 2 + fp), sbox(lo, c + w / 2 - fp, hi, c + w / 2)]
roads = unary_union(road_polys)
# footpaths stop at junctions (the carriageway runs through)
feet = unary_union(foot_polys).difference(roads)
# the site's own front plaza meets the main road directly: no footpath over the plaza
site_poly = sbox(*SITE)
feet = feet.difference(site_poly)
slab(roads, -0.02, 0.0, "Road")
slab(feet, -0.02, 0.15, "Footpath")
kerbs = feet.buffer(0.15, join_style=2).difference(feet.buffer(-0.0001)).intersection(roads.buffer(0.3))
slab(kerbs, -0.02, 0.18, "Kerb")

# main road median with shrubs
median = sbox(lo, MAIN_Y - 1.5, hi, MAIN_Y + 1.5).difference(unary_union(
    [sbox(c - 10, MAIN_Y - 3, c + 10, MAIN_Y + 3) for c in X_ROADS]))
slab(median, 0.0, 0.3, "Median")
roads_no_median = roads.difference(median)

# lane markings: dashed centre lines + solid edge lines, 0.15 m wide, 1 cm above the asphalt
def dashed(x0, y0, x1, y1, dash=3.0, gap=6.0, w=0.15):
    L = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    out, s = [], 0.0
    while s < L:
        e = min(L, s + dash)
        ax, ay, bx, by = x0 + ux * s, y0 + uy * s, x0 + ux * e, y0 + uy * e
        out.append(sbox(min(ax, bx) - (w / 2 if ux == 0 else 0), min(ay, by) - (w / 2 if uy == 0 else 0),
                        max(ax, bx) + (w / 2 if ux == 0 else 0), max(ay, by) + (w / 2 if uy == 0 else 0)))
        s += dash + gap
    return out

marks = []
for c in X_ROADS:
    marks += dashed(c, loy, c, hiy)
for c in Y_ROADS:
    w = road_width("y", c)
    if w > 30:   # dual carriageway: lane dividers on each side of the median
        for off in (-7.5, 7.5):
            marks += dashed(lo, c + off, hi, c + off)
    else:
        marks += dashed(lo, c, hi, c)
junctions = unary_union([sbox(xc - 10, yc - (18 if abs(yc - MAIN_Y) < 1 else 10), xc + 10,
                              yc + (18 if abs(yc - MAIN_Y) < 1 else 10)) for xc in X_ROADS for yc in Y_ROADS])
marks_u = unary_union(marks).difference(junctions).intersection(roads_no_median)
# zebra crossing in front of the plaza entrance
zebra = [sbox(60 + i * 1.0, MAIN_Y - 16, 60.5 + i * 1.0, MAIN_Y - 2) for i in range(0, 12)] + \
        [sbox(60 + i * 1.0, MAIN_Y + 2, 60.5 + i * 1.0, MAIN_Y + 14) for i in range(0, 12)]
marks_u = unary_union([marks_u] + zebra)
slab(marks_u, 0.0, 0.025, "Marking")

# ---------------------------------------------------------------- city blocks
def cell_bounds():
    xs, ys = sorted(X_ROADS), sorted(Y_ROADS)
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            x0 = xs[i] + road_width("x", xs[i]) / 2 + 2
            x1 = xs[i + 1] - road_width("x", xs[i + 1]) / 2 - 2
            y0 = ys[j] + road_width("y", ys[j]) / 2 + 2
            y1 = ys[j + 1] - road_width("y", ys[j + 1]) / 2 - 2
            yield i, j, (x0, y0, x1, y1)

PALETTE_RES = [(0.86, 0.80, 0.70), (0.90, 0.88, 0.84), (0.78, 0.70, 0.60), (0.84, 0.76, 0.66),
               (0.92, 0.91, 0.88), (0.74, 0.62, 0.52), (0.80, 0.80, 0.78)]
PALETTE_OFF = [(0.55, 0.57, 0.60), (0.70, 0.70, 0.70), (0.40, 0.42, 0.45), (0.80, 0.78, 0.74)]
scatter = {"tree_round": [], "tree_column": [], "tree_palm": [], "shrub": [], "street_light": [], "car": [], "hedge": []}
blocked = []   # footprints where no tree may stand


def vc(pal):
    c = rng.choice(pal)
    j = rng.uniform(-0.04, 0.04)
    return [min(1, max(0, c[0] + j)), min(1, max(0, c[1] + j)), min(1, max(0, c[2] + j)), rng.random()]


def tower(cx, cy, w, d, floors, pal=PALETTE_RES):
    h = floors * 3.0
    col = vc(pal)
    boxm(cx - w / 2, cy - d / 2, cx + w / 2, cy + d / 2, -0.25, h, "FacadeRes", col)
    # wings: a cruciform plan reads far more like a real residential tower than a plain box
    if w > 20 and rng.random() < 0.7:
        ww = w * 0.45
        boxm(cx - ww / 2, cy - d / 2 - 5, cx + ww / 2, cy + d / 2 + 5, -0.25, h - 3 * rng.randint(0, 2), "FacadeRes", col)
    boxm(cx - w / 2, cy - d / 2, cx + w / 2, cy + d / 2, h, h + 1.1, "Roof")        # parapet band / roof slab
    boxm(cx - 4, cy - 3, cx + 4, cy + 3, h + 1.1, h + 6.0, "Roof")                  # lift / water-tank room
    blocked.append(sbox(cx - w / 2 - 6, cy - d / 2 - 11, cx + w / 2 + 6, cy + d / 2 + 11))


def office(x0, y0, x1, y1, floors):
    h = floors * 3.8
    boxm(x0, y0, x1, y1, -0.25, h, "FacadeOffice", vc(PALETTE_OFF))
    boxm(x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, h, h + 1.0, "Roof")
    blocked.append(sbox(x0 - 4, y0 - 4, x1 + 4, y1 + 4))


def house_row(x0, y0, x1, depth=14.0, plot=10.0):
    """Plotted low-rise housing (very common around Greater Noida): a row of 3-4 storey units."""
    n = int((x1 - x0) // plot)
    for k in range(n):
        f = rng.choice((3, 3, 4, 4, 2))
        h = f * 3.2
        a, b = x0 + k * plot + 0.2, x0 + (k + 1) * plot - 0.2
        boxm(a, y0, b, y0 + depth, -0.25, h, "FacadeHouse", vc(PALETTE_RES))
        boxm(a, y0, b, y0 + depth, h, h + 0.9, "Roof")
    blocked.append(sbox(x0 - 2, y0 - 2, x1 + 2, y0 + depth + 2))


def scatter_trees(poly, spacing, kinds, keep=None):
    """Poisson-ish fill of a polygon with trees."""
    x0, y0, x1, y1 = poly.bounds
    pts = []
    for _ in range(int(poly.area / (spacing * spacing) * 3) + 1):
        p = (rng.uniform(x0, x1), rng.uniform(y0, y1))
        if not poly.contains(Point(p)):
            continue
        if any((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < spacing * spacing for q in pts):
            continue
        if keep is not None and not keep(p):
            continue
        pts.append(p)
    for p in pts:
        k = rng.choice(kinds)
        scatter[k].append([round(p[0], 2), round(p[1], 2), -0.25, round(rng.uniform(0.8, 1.25), 3), round(rng.uniform(0, 360), 1)])


site_i = site_j = None
for i, j, (x0, y0, x1, y1) in cell_bounds():
    if x0 <= FOCUS[0] <= x1 and y0 <= FOCUS[1] <= y1:
        site_i, site_j = i, j
for i, j, (x0, y0, x1, y1) in cell_bounds():
    di, dj = i - site_i, j - site_j
    ring = max(abs(di), abs(dj))
    if ring == 0:
        continue
    cell = sbox(x0, y0, x1, y1)
    w, d = x1 - x0, y1 - y0
    roll = rng.random()
    if ring == 1:
        # near neighbours stay low so they never hide the hero building; one park opposite the plaza
        kind = "park" if (di, dj) == (0, -1) else ("office" if roll < 0.45 else ("houses" if roll < 0.85 else "park"))
    else:
        kind = "towers" if roll < 0.6 else ("office" if roll < 0.75 else ("houses" if roll < 0.9 else "park"))
    if kind == "park":
        path = unary_union([sbox(x0, (y0 + y1) / 2 - 2, x1, (y0 + y1) / 2 + 2),
                            sbox((x0 + x1) / 2 - 2, y0, (x0 + x1) / 2 + 2, y1)])
        slab(path, -0.25, -0.15, "Pad")
        scatter_trees(cell.difference(path.buffer(2)), 12.0 if ring == 1 else 18.0, ["tree_round", "tree_round", "tree_column"])
        continue
    nb = len(blocked)
    if kind == "towers":
        nx, ny = (3, 2) if w > d else (2, 3)
        for a in range(nx):
            for b in range(ny):
                if rng.random() < 0.15:
                    continue
                cx = x0 + (a + 0.5) * w / nx + rng.uniform(-5, 5)
                cy = y0 + (b + 0.5) * d / ny + rng.uniform(-5, 5)
                tower(cx, cy, rng.uniform(22, 28), rng.uniform(16, 22), rng.randint(16, 30) if ring > 1 else rng.randint(8, 12))
    elif kind == "office":
        n = rng.randint(1, 3)
        for a in range(n):
            bx0 = x0 + 10 + a * (w - 20) / n
            bx1 = bx0 + (w - 20) / n - 12
            by0 = y0 + rng.uniform(10, 25)
            by1 = min(y1 - 10, by0 + rng.uniform(30, 60))
            office(bx0, by0, bx1, by1, rng.randint(3, 6) if ring == 1 else rng.randint(5, 12))
    else:
        yy = y0 + 6
        while yy + 14 < y1 - 6:
            house_row(x0 + 6, yy, x1 - 6, depth=14.0)
            yy += 14 + (10 if (int(yy) // 10) % 2 == 0 else 2)   # back-to-back pairs with 10 m lanes
    # paving only around the buildings (dense housing: the whole plot); the rest of the plot stays lawn
    pad = cell.buffer(-6) if kind == "houses" else unary_union(blocked[nb:]).intersection(cell.buffer(-4))
    slab(pad, -0.25, -0.18, "Pad")
    blk = unary_union(blocked) if blocked else None
    scatter_trees(cell.buffer(-3), 16.0 if ring == 1 else 26.0, ["tree_round", "tree_round", "tree_column"],
                  keep=(lambda p, blk=blk: not blk.contains(Point(p))) if blk is not None else None)

# skyline: distant towers out to ~1.6 km (cheap boxes, softened by the height fog)
for _ in range(70):
    a = rng.uniform(0, 2 * math.pi)
    r = rng.uniform(EXTENT + 60, 1600)
    cx, cy = FOCUS[0] + r * math.cos(a), FOCUS[1] + r * math.sin(a)
    tower(cx, cy, rng.uniform(20, 28), rng.uniform(16, 22), rng.randint(14, 32))
# ground under the skyline stays the grass plane

# ---------------------------------------------------------------- street trees, lights, shrubs
blk = unary_union(blocked)
road_keepout = roads.buffer(0.8)
site_keep = sbox(*SITE).buffer(1.0)


def free(p, r=1.5):
    pt = Point(p)
    return not road_keepout.contains(pt) and not blk.contains(pt) and not pt.within(site_keep)


def line_items(x0, y0, x1, y1, spacing, kind, z, offset=0.0, jitter=0.6, scale=(0.85, 1.15), face=None):
    L = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    s = offset
    while s < L:
        p = (x0 + ux * s + rng.uniform(-jitter, jitter) * (ux == 0),
             y0 + uy * s + rng.uniform(-jitter, jitter) * (uy == 0))
        near = math.hypot(p[0] - FOCUS[0], p[1] - FOCUS[1]) < 430
        if kind in ("street_light", "shrub") or (near and free(p)):
            yaw = face if face is not None else rng.uniform(0, 360)
            scatter[kind].append([round(p[0], 2), round(p[1], 2), z, round(rng.uniform(*scale), 3), round(yaw, 1)])
        s += spacing

for c in X_ROADS:
    w = road_width("x", c)
    for side in (-1, 1):
        xx = c + side * (w / 2 - 1.2)
        line_items(xx, loy, xx, hiy, 13.0, "tree_round", 0.15, offset=rng.uniform(0, 6))
for c in Y_ROADS:
    w = road_width("y", c)
    fp = 4.0 if w > 30 else 3.0
    for side in (-1, 1):
        yy = c + side * (w / 2 - fp / 2)
        line_items(lo, yy, hi, yy, 13.0, "tree_round", 0.15, offset=rng.uniform(0, 6))

# street lights only on the roads framing the site (that is where the camera is)
def lights_along(x0, y0, x1, y1, face):
    line_items(x0, y0, x1, y1, 30.0, "street_light", 0.15, offset=6.0, jitter=0, scale=(1, 1), face=face)

sx0, sy0, sx1, sy1 = SITE
xw, xe = X_ROADS[3], X_ROADS[4]
yn = Y_ROADS[4]
lights_along(xw + 8.8, sy0 - 60, xw + 8.8, sy1 + 30, 0)      # west road, site side, arm points to road (-x)
lights_along(xe - 8.8, sy0 - 60, xe - 8.8, sy1 + 30, 180)
lights_along(sx0 - 40, yn - 8.8, sx1 + 40, yn - 8.8, 270)
for yy, face in ((MAIN_Y + 16.0, 90), (MAIN_Y - 16.0, 270)):   # arm (model -X at yaw 0) over the road
    lights_along(sx0 - 60, yy, sx1 + 60, yy, face)
# median lights + shrubs
line_items(FOCUS[0] - 420, MAIN_Y, FOCUS[0] + 420, MAIN_Y, 2.4, "shrub", 0.3, jitter=0.0, scale=(0.7, 1.0))
scatter["shrub"] = [s for s in scatter["shrub"] if median.buffer(0.05).contains(Point(s[0], s[1]))]

# ---------------------------------------------------------------- trees inside the site
below = trimesh.load(OUT / "below.glb")
lawn = below.geometry.get("M_G06_Jade_Sprout")
if lawn is not None:
    v = lawn.vertices
    up = lawn.face_normals[:, 1] > 0.5          # glTF Y-up: horizontal faces only
    tri = [Polygon([(v[a, 0], -v[a, 2]), (v[b, 0], -v[b, 2]), (v[c, 0], -v[c, 2])]) for a, b, c in lawn.faces[up]]
    lawns = unary_union([t for t in tri if t.is_valid and t.area > 0.01]).buffer(-1.2)
    tower_keep = sbox(*BUILDING).buffer(4)
    zmean = float(v[:, 1].max())
    n0 = sum(len(scatter[k]) for k in scatter)
    pts = []
    x0, y0, x1, y1 = lawns.bounds
    for _ in range(6000):
        p = (rng.uniform(x0, x1), rng.uniform(y0, y1))
        pt = Point(p)
        if not lawns.contains(pt) or tower_keep.contains(pt):
            continue
        if any((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < 8.5 ** 2 for q in pts):
            continue
        pts.append(p)
    for p in pts:
        k = "tree_column" if rng.random() < 0.35 else "tree_round"
        scatter[k].append([round(p[0], 2), round(p[1], 2), zmean, round(rng.uniform(0.85, 1.15), 3), round(rng.uniform(0, 360), 1)])
    print("site lawn trees", len(pts))

# palms framing the front plaza (east/west edges and along the main road), gap at the entrance
for x in np.arange(SITE[0] + 4, SITE[2] - 3, 11.0):
    if 48 < x < 86:
        continue
    scatter["tree_palm"].append([round(float(x), 2), SITE[1] + 3.0, PLAZA_Z, round(rng.uniform(0.9, 1.15), 3), round(rng.uniform(0, 360), 1)])
for y in np.arange(SITE[1] + 12, 4, 11.0):
    for x in (SITE[0] + 3.5, SITE[2] - 3.5):
        scatter["tree_palm"].append([round(x, 2), round(float(y), 2), PLAZA_Z, round(rng.uniform(0.9, 1.15), 3), round(rng.uniform(0, 360), 1)])

# ---------------------------------------------------------------- hedges along the plaza edges
for x in np.arange(SITE[0] + 2.2, SITE[2] - 1.5, 2.0):          # front edge, gap at the entrance
    if 40 < x < 95:
        continue
    scatter["hedge"].append([round(float(x), 2), round(SITE[1] + 1.0, 2), PLAZA_Z, 1.0, 0.0])
for y in np.arange(SITE[1] + 2.2, 4.0, 2.0):                     # east / west plaza edges
    for x in (SITE[0] + 1.0, SITE[2] - 1.0):
        scatter["hedge"].append([round(x, 2), round(float(y), 2), PLAZA_Z, 1.0, 90.0])

# ---------------------------------------------------------------- traffic (left-hand drive)
def lane_cars(axis, c, offsets):
    """Queues of cars in the lanes of one road, near the site only. offsets: (lane offset, yaw)."""
    for off, yaw in offsets:
        s0 = -380.0
        while s0 < 380.0:
            s0 += rng.choice((7.5, 8.5, 30.0, 60.0, 95.0, 140.0))
            if axis == "x":
                p = (c + off, FOCUS[1] + s0)
            else:
                p = (FOCUS[0] + s0, c + off)
            if junctions.contains(Point(p)) or math.hypot(p[0] - FOCUS[0], p[1] - FOCUS[1]) > 380:
                continue
            scatter["car"].append([round(p[0], 2), round(p[1], 2), 0.0, round(rng.uniform(0.95, 1.06), 3), yaw])

for c in X_ROADS:
    if abs(c - FOCUS[0]) < 420:
        lane_cars("x", c, [(-2.0, 90.0), (-4.8, 90.0), (2.0, 270.0), (4.8, 270.0)])   # northbound keeps left (-x)
for c in Y_ROADS:
    if abs(c - FOCUS[1]) < 420:
        if abs(c - MAIN_Y) < 1:
            lane_cars("y", c, [(4.5, 0.0), (10.0, 0.0), (-4.5, 180.0), (-10.0, 180.0)])
        else:
            lane_cars("y", c, [(2.0, 0.0), (4.8, 0.0), (-2.0, 180.0), (-4.8, 180.0)])

# ---------------------------------------------------------------- export
TOGL = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)   # Z-up (x, y, z) -> glTF Y-up (x, z, -y)
sc = trimesh.Scene()
for k, lst in parts.items():
    if not lst:
        continue
    vcols = colors[k]
    if any(c is not None for c in vcols):
        for m, c in zip(lst, vcols):
            c = c or [0.8, 0.8, 0.8, 0.5]
            m.visual = trimesh.visual.ColorVisuals(m, vertex_colors=np.tile(np.array(c) * 255, (len(m.vertices), 1)).astype(np.uint8))
    mm = trimesh.util.concatenate(lst)
    mm.vertices = mm.vertices @ TOGL.T
    name = f"M_ENV_{k}"
    sc.add_geometry(mm, node_name=name, geom_name=name)
    print(f"{k:13s} {len(lst):5d} parts {len(mm.faces):7d} tris")
sc.export(OUT / "env.glb")
json.dump(scatter, open(OUT / "env_scatter.json", "w"))
print({k: len(v) for k, v in scatter.items()})
