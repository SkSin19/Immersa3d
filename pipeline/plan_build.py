"""Build the ground-floor interior from the registered deck plan.

Inputs : out/deck/gf_img0.png, out/plan/{labels.npy, regions_px.json, labels_ocr.json,
         columns_px.json, register.json}, labels_fix.json
Outputs: out/shops.json            - shop polygons (model m, Z-up) + triangulation + areas + viewpoints
         out/gf_arch.glb           - walls, columns, shopfront glass, mullions, sign bands, shop floors
         out/gf_arch_materials.json
         out/plan/build_check.png  - top-down check drawing
"""
import json, math, re
from pathlib import Path
import numpy as np
import cv2
import trimesh
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
import mapbox_earcut as earcut

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent
P = ROOT / "out" / "plan"
OUT = ROOT / "out"

FLOOR_Z = 0.45       # GF finished floor (+450 mm LVL)
WALL_TOP = 5.75      # just under the cutaway plane (5.8)
GLASS_TOP = 4.30
SIGN_BOT, SIGN_TOP = 4.40, 5.30
SHOP_H = 5.30        # status volume / clear height shown in UI

reg = json.load(open(P / "register.json"))
S, TX, TY = reg["s"], reg["tx"], reg["ty"]
def px2m(x, y): return (S * x + TX, -S * y + TY)
def m2px(X, Y): return ((X - TX) / S, (TY - Y) / S)

a = np.asarray(Image.open(OUT / "deck" / "gf_img0.png").convert("RGB")).astype(np.int16)
H, W, _ = a.shape
lab = np.load(P / "labels.npy")
regions = {r["id"]: r for r in json.load(open(P / "regions_px.json"))["regions"]}
ocr = json.load(open(P / "labels_ocr.json"))
fix = {k: v for k, v in json.load(open(ROOT / "labels_fix.json")).items() if not k.startswith("_")}

r_, g_, b_ = a[..., 0], a[..., 1], a[..., 2]
fill = np.abs(a - np.array([220, 233, 249])).max(axis=2) <= 8
navy = (b_ - r_ > 45) & (r_ < 150) & (b_ > 90)
dark = a.max(axis=2) < 90
wall = ndi.binary_opening(navy | dark, structure=np.ones((4, 4), bool))
shop = lab > 0
mn = a.min(axis=2)
corr = (~fill) & (~wall) & (mn > 185) & (mn < 246) & (r_ >= b_ - 2)   # warm light floors: corridors, atrium, plaza
corr = ndi.binary_opening(corr, structure=np.ones((5, 5), bool))      # drop anti-aliased fringes
del mn
del a, r_, g_, b_, navy, dark

near = lambda m, px: ndi.binary_dilation(m, iterations=px)
near_shop = near(shop, 12)
near_corr = near(corr, 10)
# wall components that border shops (drops landscape strokes, atrium escalator outlines, text)
wl, wn = ndi.label(wall)
touch = np.unique(wl[near_shop & wall])
keep = np.zeros(wn + 1, bool); keep[touch] = True; keep[0] = False
wall_keep = keep[wl]
# open the shopfronts: wall pixels that sit between a shop and a corridor become glass
front = wall_keep & near_shop & near_corr
wall_solid = wall_keep & ~front
wall_solid = ndi.binary_opening(wall_solid, structure=np.ones((3, 3), bool))
print("wall px", int(wall_solid.sum()), "front px", int(front.sum()), flush=True)

# ------------------------------------------------------------------ helpers
def contours_to_polys(mask, eps_px=1.5, min_area_m2=0.02):
    m = mask.astype(np.uint8) * 255
    cs, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    polys = []
    if hier is None:
        return polys
    hier = hier[0]
    for i, c in enumerate(cs):
        if hier[i][3] != -1:
            continue  # holes handled with their parent
        ap = cv2.approxPolyDP(c, eps_px, True).reshape(-1, 2)
        if len(ap) < 3:
            continue
        shell = [px2m(x, y) for x, y in ap]
        holes = []
        k = hier[i][2]
        while k != -1:
            hp = cv2.approxPolyDP(cs[k], eps_px, True).reshape(-1, 2)
            if len(hp) >= 3:
                holes.append([px2m(x, y) for x, y in hp])
            k = hier[k][0]
        pg = Polygon(shell, holes).buffer(0)
        if pg.area >= min_area_m2:
            polys.append(pg)
    return polys


def to_gltf(m):
    """Z-up model metres -> glTF Y-up (same frame as below/above.glb)."""
    v = m.vertices.copy()
    m.vertices = np.column_stack([v[:, 0], v[:, 2], -v[:, 1]])
    return m


def extrude(poly, z0, z1):
    out = []
    geoms = poly.geoms if hasattr(poly, "geoms") else [poly]
    for g in geoms:
        if g.is_empty or g.area < 1e-4:
            continue
        try:
            mm = trimesh.creation.extrude_polygon(g, z1 - z0, engine="earcut")
        except Exception:
            continue
        mm.apply_translation([0, 0, z0])
        out.append(mm)
    return out


def box_along(p, q, z0, z1, thick, offset=0.0):
    """Thin box from p to q (2D), offset sideways by `offset` along the left normal."""
    p, q = np.array(p), np.array(q)
    d = q - p; L = np.linalg.norm(d)
    if L < 0.05:
        return None
    u = d / L; n = np.array([-u[1], u[0]])
    c = (p + q) / 2 + n * offset
    bx = trimesh.creation.box(extents=[L, thick, z1 - z0])
    ang = math.atan2(u[1], u[0])
    T = trimesh.transformations.rotation_matrix(ang, [0, 0, 1])
    T[:3, 3] = [c[0], c[1], (z0 + z1) / 2]
    bx.apply_transform(T)
    return bx


# ------------------------------------------------------------------ shops
shops, parts = [], {"Wall": [], "Column": [], "Glass": [], "Mullion": [], "SignBand": [], "ShopFloor": [], "CorridorFloor": []}
corr_samp = lambda X, Y: (lambda px, py: 0 <= int(py) < H and 0 <= int(px) < W and corr[int(py), int(px)])(*m2px(X, Y))
seen = {}
for rid, r in regions.items():
    label = fix.get(str(rid)) or (ocr.get(str(rid)) or {}).get("label")
    if not label or "?" in label or not re.fullmatch(r"(GF|[ABC])-\d+", label):
        label = f"U-{rid:03d}"
    if label in seen:
        label = f"{label}b"
    seen[label] = rid
    x0, y0, x1, y1 = r["bbox"]
    sub = (lab[y0:y1, x0:x1] == rid)
    sub = ndi.binary_fill_holes(sub)
    m = np.zeros((H, W), bool); m[y0:y1, x0:x1] = sub
    polys = contours_to_polys(m, eps_px=2.0, min_area_m2=0.5)
    if not polys:
        continue
    pg = max(polys, key=lambda p: p.area)
    pg = pg.simplify(0.03)
    ext = np.array(pg.exterior.coords)[:-1]
    if Polygon(ext).exterior.is_ccw is False:
        ext = ext[::-1]
    tris = earcut.triangulate_float64(ext, np.array([len(ext)], dtype=np.uint32)).tolist()
    area = Polygon(ext).area
    c = Polygon(ext).centroid
    shops.append({"id": label, "region": rid, "area_m2": round(area, 2), "floor_z": FLOOR_Z,
                  "height": SHOP_H, "status": "available", "tenant": "", "notes": "placeholder status",
                  "centroid": [round(c.x, 3), round(c.y, 3)],
                  "poly": [[round(x, 3), round(y, 3)] for x, y in ext], "tris": tris})
    parts["ShopFloor"] += extrude(Polygon(ext).buffer(0.08, join_style=2), FLOOR_Z - 0.02, FLOOR_Z + 0.005)
    # shopfront: polygon edges whose outside is corridor
    n = len(ext)
    for i in range(n):
        p, q = ext[i], ext[(i + 1) % n]
        d = q - p; L = float(np.hypot(*d))
        if L < 0.15:
            continue
        u = d / L; outn = np.array([u[1], -u[0]])  # CCW polygon -> right normal points outside
        hits = sum(corr_samp(*(p + d * t + outn * 0.30)) for t in (0.2, 0.5, 0.8))
        if hits < 2:
            # partition: thin wall just inside this shop (neighbour adds its own -> back-to-back)
            pw = box_along(p, q, FLOOR_Z, WALL_TOP, 0.07, offset=0.035)
            if pw is not None: parts["Wall"].append(pw)
            continue
        g = box_along(p, q, FLOOR_Z, GLASS_TOP, 0.025, offset=-0.06)
        if g is not None: parts["Glass"].append(g)
        sb = box_along(p, q, SIGN_BOT, SIGN_TOP, 0.12, offset=-0.04)
        if sb is not None: parts["SignBand"].append(sb)
        top = box_along(p, q, GLASS_TOP, SIGN_BOT, 0.10, offset=-0.06)
        if top is not None: parts["Mullion"].append(top)
        k = max(1, int(round(L / 1.5)))
        for j in range(k + 1):
            pt = p + d * (j / k)
            mb = box_along(pt - u * 0.03, pt + u * 0.03, FLOOR_Z, GLASS_TOP, 0.10, offset=-0.06)
            if mb is not None: parts["Mullion"].append(mb)

# continuous GF slab under corridors + atrium: shop footprints closed across entrance gaps, holes filled
# (sits 2 cm under the model's own slab, so it only shows where that slab is missing)
_fp = unary_union([Polygon(sh["poly"]).buffer(8.0, join_style=2) for sh in shops]).buffer(-8.0, join_style=2)
for _g in (_fp.geoms if hasattr(_fp, "geoms") else [_fp]):
    if _g.area > 400:
        parts["CorridorFloor"] += extrude(Polygon(_g.exterior), FLOOR_Z - 0.06, FLOOR_Z - 0.02)
print("corridor floor area m2", round(sum(Polygon(g.exterior).area for g in (_fp.geoms if hasattr(_fp, "geoms") else [_fp]) if g.area > 400)), flush=True)
print("shops", len(shops), "unlabelled", sum(1 for s in shops if s["id"].startswith("U-")), flush=True)

# ------------------------------------------------------------------ walls + columns
def wall_rects(mask, cell=3, share=0.4):
    """Decompose the wall mask into axis-aligned rectangles on a `cell`-px grid (robust for tangled networks)."""
    hh, ww = mask.shape[0] // cell, mask.shape[1] // cell
    g = mask[:hh * cell, :ww * cell].reshape(hh, cell, ww, cell).mean(axis=(1, 3)) >= share
    rects, open_ = [], {}
    for y in range(hh + 1):
        runs = set()
        if y < hh:
            row = np.concatenate([[False], g[y], [False]])
            d = np.diff(row.astype(np.int8))
            runs = set(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))
        for k in list(open_):
            if k not in runs:
                rects.append((k[0], open_.pop(k), k[1], y))
        for k in runs:
            open_.setdefault(k, y)
    return [(x0 * cell, y0 * cell, x1 * cell, y1 * cell) for x0, y0, x1, y1 in rects]

WALL_RECTS = wall_rects(wall_solid)
for x0, y0, x1, y1 in WALL_RECTS:
    (ax, ay), (bx_, by_) = px2m(x0, y0), px2m(x1, y1)
    bx = trimesh.creation.box(extents=[abs(bx_ - ax), abs(by_ - ay), WALL_TOP - FLOOR_Z])
    bx.apply_translation([(ax + bx_) / 2, (ay + by_) / 2, (FLOOR_Z + WALL_TOP) / 2])
    parts["Wall"].append(bx)
print("wall rects", len(WALL_RECTS), flush=True)
for cx, cy, w, h in json.load(open(P / "columns_px.json")):
    X, Y = px2m(cx, cy)
    if not (20 < X < 112 and 28 < Y < 122):
        continue
    bx = trimesh.creation.box(extents=[w * S, h * S, WALL_TOP - FLOOR_Z])
    bx.apply_translation([X, Y, (FLOOR_Z + WALL_TOP) / 2])
    parts["Column"].append(bx)

sc = trimesh.Scene()
mats = {}
COLORS = {"Wall": [0.86, 0.85, 0.82, 1], "Column": [0.9, 0.9, 0.88, 1], "Glass": [0.6, 0.7, 0.72, 0.3],
          "Mullion": [0.12, 0.12, 0.13, 1], "SignBand": [0.08, 0.08, 0.09, 1], "ShopFloor": [0.75, 0.73, 0.70, 1], "CorridorFloor": [0.85, 0.84, 0.82, 1]}
for k, lst in parts.items():
    if not lst:
        continue
    mm = to_gltf(trimesh.util.concatenate(lst))
    name = f"M_GF_{k}"
    sc.add_geometry(mm, node_name=name, geom_name=name)
    mats[f"GF_{k}"] = {"color": COLORS[k], "kind": "glass" if k == "Glass" else "surface"}
    print(k, len(lst), "parts", len(mm.faces), "tris", flush=True)
sc.export(OUT / "gf_arch.glb")
json.dump(mats, open(OUT / "gf_arch_materials.json", "w"), indent=1)

# ------------------------------------------------------------------ viewpoints
def centre_of(prefix_list):
    pts = [s["centroid"] for s in shops if any(s["id"].startswith(p) for p in prefix_list)]
    return np.mean(pts, axis=0) if pts else None

def snap_corr(X, Y, rad_m=8.0):
    """Nearest corridor/atrium floor point to (X, Y) in model metres."""
    px, py = m2px(X, Y); r = int(rad_m / S)
    x0, y0 = max(0, int(px) - r), max(0, int(py) - r)
    win = corr[y0:int(py) + r, x0:int(px) + r]
    ys, xs = np.nonzero(win)
    if len(xs) == 0:
        return X, Y
    k = np.argmin((xs + x0 - px) ** 2 + (ys + y0 - py) ** 2)
    return px2m(xs[k] + x0, ys[k] + y0)

def look(eye, target):
    return math.degrees(math.atan2(target[1] - eye[1], target[0] - eye[0]))

def cen(ids):
    pts = [s["centroid"] for s in shops if s["id"] in ids]
    return tuple(np.mean(pts, axis=0)) if pts else None

EYE = FLOOR_Z + 1.65
vps = []
atr = (63.0, 67.0)
e = snap_corr(85.0, 70.0)   # open east side of the atrium ring, looking west across the oval
vps.append({"name": "Atrium", "loc": [round(e[0], 2), round(e[1], 2), EYE], "yaw": round(look(e, atr), 1), "pitch": 8, "fov": 85})
e2 = snap_corr(54.0, 80.0)
vps.append({"name": "Atrium North", "loc": [round(e2[0], 2), round(e2[1], 2), EYE], "yaw": round(look(e2, atr), 1), "pitch": 6, "fov": 85})
bc = cen([s["id"] for s in shops if s["id"].startswith("B-")])
gfe = cen(["GF-27", "GF-28", "GF-29"])
if bc and gfe:
    e3 = snap_corr(bc[0] - 2.0, bc[1])
    vps.append({"name": "Mini Anchor", "loc": [round(e3[0], 2), round(e3[1], 2), EYE], "yaw": round(look(e3, gfe), 1), "pitch": -2, "fov": 80})
for name, ids in (("West Frontage", ["GF-02", "GF-03", "GF-04", "GF-05", "GF-06", "GF-07", "GF-08", "GF-09"]),
                  ("East Frontage", ["GF-10", "GF-11", "GF-12", "GF-13", "GF-14", "GF-15", "GF-16", "GF-17", "GF-18"])):
    row = [s for s in shops if s["id"] in ids]
    if row:
        ymin = min(p[1] for s in row for p in s["poly"])
        xs_ = [p[0] for s in row for p in s["poly"]]
        mid = ((min(xs_) + max(xs_)) / 2, ymin)
        eye = (mid[0] - 0.25 * (max(xs_) - min(xs_)), ymin - 8.0)   # out on the plaza, clear of the parapet
        vps.append({"name": name, "loc": [round(eye[0], 2), round(eye[1], 2), EYE + 1.2], "yaw": round(look(eye, (mid[0] + 6, ymin)), 1), "pitch": -4, "fov": 80})
print("viewpoints", [(v["name"], v["loc"]) for v in vps])
json.dump({"project": "KB West Walk", "frame": "model metres, Z-up (SketchUp origin)", "cut_z": 5.8,
           "ue_map": {"sx": 1, "sy": -1, "offset_cm": [0, 0, 0]},
           "source": "Sales deck p2 ground-floor plan, registered to SKP columns (rms %.3f m)" % reg["rms_m"],
           "shops": shops, "viewpoints": vps}, open(OUT / "shops.json", "w"))

# ------------------------------------------------------------------ check drawing
PPM, X0, Y1 = 10, 0.0, 140.0
img = Image.new("RGB", (1400, 1300), "white"); dr = ImageDraw.Draw(img)
tp = lambda X, Y: ((X - X0) * PPM, (Y1 - Y) * PPM)
for x0, y0, x1, y1 in WALL_RECTS:
    (ax, ay), (bx_, by_) = px2m(x0, y0), px2m(x1, y1)
    dr.rectangle([tp(ax, ay), tp(bx_, by_)], fill=(60, 60, 60))
for s_ in shops:
    col = (90, 170, 240) if not s_["id"].startswith("U-") else (240, 120, 60)
    dr.polygon([tp(*c) for c in s_["poly"]], outline=col)
    dr.text(tp(*s_["centroid"]), s_["id"], fill=(0, 0, 160))
for x0, y0, x1, y1 in WALL_RECTS:
    (ax, ay), (bx_, by_) = px2m(x0, y0), px2m(x1, y1)
    dr.rectangle([tp(ax, ay), tp(bx_, by_)], fill=(200, 30, 30))
img.save(P / "build_check.png")
img.crop((250, 650, 700, 1100)).resize((900, 900)).save(P / "build_check_sw.png")
print("done")
