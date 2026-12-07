"""Premium fashion boutique fit-out for unit GF-11 (generic: no logo, no brand).

Writes pipeline/out/:
  boutique.glb          fixtures, garments, mannequins, floor ("M_BOU_<role>" meshes, glTF Y-up metres)
  boutique_ceiling.glb  suspended ceiling + light strips (tagged KB_Above in UE: hidden in the plan cutaway)
  boutique/             generated textures (art panels)  ->  /Game/KB/Textures
  boutique_lights.json  warm interior point lights (model metres)
and adds the walk-in viewpoints ("GF-11", "Fashion Boutique") + tenant text to out/shops.json.
Also writes KBWestWalk/RawTextures/fabric_twill (generated weave texture set, used for garments).
"""
import json, math, random
from pathlib import Path
import numpy as np
import trimesh
from shapely.geometry import Polygon
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
TEXOUT = OUT / "boutique"
TEXOUT.mkdir(parents=True, exist_ok=True)
RAW = ROOT.parent / "KBWestWalk" / "RawTextures" / "fabric_twill"
RAW.mkdir(parents=True, exist_ok=True)
rng = random.Random(11)
TOGL = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)

shops = json.load(open(OUT / "shops.json"))
shop = next(s for s in shops["shops"] if s["id"] == "GF-11")
F = shop["floor_z"]                       # 0.45
XL, XR = 77.43, 80.76                     # inner faces of the side walls (deep part of the unit)
XL_FRONT = 77.85                          # the left wall steps in near the front (column notch)
YF, YB = 32.36, 41.12                     # shop front (glass line) .. back wall
CEIL = F + 3.5                            # suspended ceiling underside
CX = (XL + XR) / 2

parts, pics = {}, {}


def add(part, m):
    parts.setdefault(part, []).append(m)


def box(part, x0, y0, z0, x1, y1, z1):
    m = trimesh.creation.box(extents=[x1 - x0, y1 - y0, z1 - z0])
    m.apply_translation([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    add(part, m)
    return m


def cyl(part, p0, p1, r, sections=14):
    m = trimesh.creation.cylinder(radius=r, segment=[p0, p1], sections=sections)
    add(part, m)
    return m


def lathe(part, profile, sections=20, sx=1.0, sy=1.0, at=(0, 0)):
    """Surface of revolution from (radius, z) pairs, optionally squashed into an ellipse."""
    pts = np.array(profile, float)
    m = trimesh.creation.revolve(pts, sections=sections)
    m.vertices[:, 0] *= sx
    m.vertices[:, 1] *= sy
    m.apply_translation([at[0], at[1], 0])
    add(part, m)
    return m


# ---------------------------------------------------------------- textures (generated)
def fabric_twill(size=512):
    """Neutral grey twill weave: diffuse, roughness, normal (tinted per garment in the material)."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    period = 8.0
    diag = np.sin((x + y) / period * 2 * np.pi)             # twill diagonal ribs
    weft = np.sin(y / (period / 2) * 2 * np.pi) * 0.35
    noise = np.asarray(Image.effect_noise((size, size), 40).filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255 - 0.5
    h = diag * 0.6 + weft + noise * 0.8
    diff = (0.62 + h * 0.06).clip(0, 1)
    Image.fromarray((np.dstack([diff] * 3) * 255).astype(np.uint8)).save(RAW / "fabric_twill_diff.jpg", quality=92)
    rough = (0.86 + noise * 0.1).clip(0, 1)
    Image.fromarray((np.dstack([rough] * 3) * 255).astype(np.uint8)).save(RAW / "fabric_twill_rough.jpg", quality=92)
    gx = np.roll(h, -1, 1) - np.roll(h, 1, 1)
    gy = np.roll(h, -1, 0) - np.roll(h, 1, 0)
    n = np.dstack([-gx * 0.8, -gy * 0.8, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8)).save(RAW / "fabric_twill_nor.jpg", quality=95)


def art_panel(name, palette, seed, w=1024, h=576):
    """Quiet abstract composition (arches, discs, soft gradient) - typical boutique wall art."""
    r = random.Random(seed)
    top, bot = palette[0], palette[1]
    g = np.linspace(0, 1, h)[:, None, None]
    img = (np.array(top) * (1 - g) + np.array(bot) * g) * np.ones((h, w, 3))
    im = Image.fromarray(img.astype(np.uint8))
    d = ImageDraw.Draw(im)
    for _ in range(3):
        c = palette[r.randint(2, len(palette) - 1)]
        cx, cy, rad = r.uniform(0.15, 0.85) * w, r.uniform(0.35, 0.8) * h, r.uniform(0.12, 0.3) * h
        if r.random() < 0.5:   # arch
            d.rectangle([cx - rad, cy, cx + rad, h], fill=c)
            d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=c)
        else:                  # disc
            d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=c)
    d.line([(w * 0.08, h * 0.88), (w * 0.92, h * 0.88)], fill=palette[2], width=3)
    im = im.filter(ImageFilter.GaussianBlur(1.2))
    grain = Image.effect_noise((w, h), 14).convert("RGB")
    im = Image.blend(im, grain, 0.05)
    im.save(TEXOUT / f"{name}.png")


# ---------------------------------------------------------------- floor, walls, ceiling
poly = Polygon(shop["poly"]).buffer(-0.02, join_style=2)
fl = trimesh.creation.extrude_polygon(poly, 0.03)
fl.apply_translation([0, 0, F - 0.015])                   # top 1.5 cm above the bare shop floor
add("Floor", fl)
box("Rug", CX - 0.85, 35.9, F + 0.015, CX + 0.85, 38.4, F + 0.025)

PANEL_TOP = F + 3.05
for x0, x1, ya in ((XL, XL + 0.04, 34.8), (XR - 0.04, XR, 32.5)):
    box("Walnut", x0, ya, F, x1, YB - 0.04, PANEL_TOP)
    box("Plaster", x0, ya, PANEL_TOP, x1, YB - 0.04, CEIL)
    inner = x1 + 0.006 if x0 == XL else x0 - 0.006
    for y in np.arange(ya + 1.2, YB - 0.3, 1.2):          # brass reveal lines
        box("Brass", min(inner, x1 if x0 == XL else x0) - 0.003, y - 0.012, F + 0.1, max(inner, x1 if x0 == XL else x0) + 0.003, y + 0.012, PANEL_TOP - 0.05)
box("Walnut", XL_FRONT, 32.5, F, XL_FRONT + 0.04, 34.8, PANEL_TOP)     # short front return of the left wall
box("Plaster", XL_FRONT, 32.5, PANEL_TOP, XL_FRONT + 0.04, 34.8, CEIL)
box("Walnut", XL + 0.04, YB - 0.05, F, XR - 0.04, YB - 0.01, PANEL_TOP)
box("Plaster", XL + 0.04, YB - 0.05, PANEL_TOP, XR - 0.04, YB - 0.01, CEIL)
box("Walnut", XL + 0.04, YB - 0.06, F, XR - 0.04, YB - 0.05, F + 0.12)  # skirting shadow-gap look

ceiling = []
cm = trimesh.creation.box(extents=[XR - XL, YB - YF - 0.1, 0.05])
cm.apply_translation([CX, (YF + 0.1 + YB) / 2, CEIL + 0.025])
ceiling.append(("Ceiling", cm))
for x in (XL + 0.22, XR - 0.22):                          # cove light strips
    s = trimesh.creation.box(extents=[0.05, YB - YF - 0.8, 0.012])
    s.apply_translation([x, (YF + YB) / 2 + 0.2, CEIL - 0.006])
    ceiling.append(("LightStrip", s))
for y in np.arange(33.6, 40.8, 1.4):                      # downlights over the aisle
    d = trimesh.creation.cylinder(radius=0.055, height=0.012, sections=20)
    d.apply_translation([CX, y, CEIL - 0.006])
    ceiling.append(("LightStrip", d))

# ---------------------------------------------------------------- hanging rails + garments
GARMENT = {"Camel": (0.42, 0.27, 0.15), "Black": (0.018, 0.018, 0.02), "Ivory": (0.78, 0.74, 0.66),
           "Olive": (0.13, 0.14, 0.07), "Burgundy": (0.22, 0.03, 0.05), "Navy": (0.03, 0.045, 0.1)}
RAILS = [  # wall x, inward sign, y range, colour mix
    (XL + 0.04, +1, (35.1, 37.6), ["Camel", "Camel", "Ivory"]),
    (XL + 0.04, +1, (38.2, 40.6), ["Black", "Black", "Black", "Ivory"]),
    (XR - 0.04, -1, (34.9, 37.4), ["Olive", "Navy", "Navy"]),
    (XR - 0.04, -1, (38.0, 40.6), ["Burgundy", "Burgundy", "Ivory"]),
]
RAIL_Z = F + 1.72
for wx, s, (ya, yb), mix in RAILS:
    rx = wx + s * 0.32
    cyl("Brass", [rx, ya, RAIL_Z], [rx, yb, RAIL_Z], 0.014)
    for y in (ya + 0.05, yb - 0.05):
        cyl("Brass", [wx, y, RAIL_Z], [rx, y, RAIL_Z], 0.01)
    y = ya + 0.08
    k = 0
    while y < yb - 0.06:
        col = mix[(k // 3) % len(mix)]          # small colour blocks, the way boutiques merchandise
        L = rng.choice((0.72, 0.78, 0.95, 1.05)) if col != "Black" else rng.choice((0.95, 1.1, 1.15))
        th = rng.uniform(0.035, 0.055)
        top = RAIL_Z - 0.06
        d0, d1 = 0.10, 0.54                      # garment spans this far out from the wall
        prof = [(d0 + 0.08, top), (d1 - 0.08, top), (d1, top - 0.13), (d1 + 0.025, top - L),
                (d0 - 0.025, top - L), (d0, top - 0.13)]
        pg = Polygon([(p, z) for p, z in prof])
        g = trimesh.creation.extrude_polygon(pg, th)       # in (d, z) plane, extruded along +3rd axis
        # map local (d, z, t) -> world (x, y, z)
        v = g.vertices.copy()
        g.vertices = np.column_stack([wx + s * v[:, 0], y + v[:, 2] - th / 2, v[:, 1]])
        if s < 0:
            g.invert()
        add(f"Fabric{col}", g)
        # hanger bar + hook
        box("Walnut", min(wx + s * 0.12, wx + s * 0.52), y - 0.006, top - 0.005, max(wx + s * 0.12, wx + s * 0.52), y + 0.006, top + 0.012)
        cyl("Brass", [rx, y, top + 0.012], [rx, y, RAIL_Z + 0.01], 0.003, sections=6)
        y += rng.uniform(0.085, 0.12)
        k += 1

# framed art above the rails
for i, (x0, s) in enumerate(((XL + 0.04, +1), (XR - 0.04, -1))):
    for j, yc in enumerate((36.4, 39.4)):
        name = f"art_{i}{j}"
        pal = [(196, 182, 160), (160, 138, 112), (90, 64, 44), (40, 52, 40), (220, 206, 182), (120, 40, 36)] if (i + j) % 2 == 0 \
            else [(52, 58, 54), (24, 28, 26), (176, 146, 96), (200, 190, 170), (110, 78, 50)]
        art_panel(name, pal, seed=i * 10 + j)
        w, hgt, z0 = 1.9, 1.07, F + 2.0
        box("Brass", min(x0, x0 + s * 0.03), yc - w / 2 - 0.03, z0 - 0.03, max(x0, x0 + s * 0.03), yc + w / 2 + 0.03, z0 + hgt + 0.03)
        xf = x0 + s * 0.035
        verts = np.array([[xf, yc - s * w / 2, z0], [xf, yc + s * w / 2, z0], [xf, yc + s * w / 2, z0 + hgt], [xf, yc - s * w / 2, z0 + hgt]])
        q = trimesh.Trimesh(verts, [[0, 1, 2], [0, 2, 3]], process=False,
                            visual=trimesh.visual.TextureVisuals(uv=np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)))
        pics[f"Art_{name}"] = q

# ---------------------------------------------------------------- back wall: mirror + lit shelving
box("Brass", CX - 0.6, YB - 0.075, F + 0.12, CX + 0.6, YB - 0.05, F + 2.75)
box("Mirror", CX - 0.56, YB - 0.08, F + 0.16, CX + 0.56, YB - 0.075, F + 2.71)
for xa, xb in ((XL + 0.1, CX - 0.72), (CX + 0.72, XR - 0.1)):
    box("Walnut", xa - 0.03, YB - 0.42, F, xa, YB - 0.05, F + 2.75)
    box("Walnut", xb, YB - 0.42, F, xb + 0.03, YB - 0.05, F + 2.75)
    box("Walnut", xa, YB - 0.42, F, xb, YB - 0.05, F + 0.32)                 # plinth drawer
    for z in (F + 0.95, F + 1.45, F + 1.95, F + 2.45):
        box("Brass", xa, YB - 0.42, z - 0.025, xb, YB - 0.4, z)                # brass shelf edge
        box("ShelfGlass", xa, YB - 0.4, z - 0.02, xb, YB - 0.05, z)
        box("LightStrip", xa + 0.02, YB - 0.39, z - 0.024, xb - 0.02, YB - 0.37, z - 0.02)   # LED under shelf
        # products
        n = 2 if (xb - xa) < 1.0 else 3
        for t in range(n):
            px = xa + (t + 0.5) * (xb - xa) / n
            kind = rng.choice(("shoes", "bag", "stack"))
            if kind == "shoes":
                c = rng.choice(("Black", "Camel", "Ivory"))
                for dx in (-0.07, 0.07):
                    box(f"Leather{c}", px + dx - 0.045, YB - 0.33, z, px + dx + 0.045, YB - 0.07, z + 0.09)
            elif kind == "bag":
                c = rng.choice(("Black", "Camel", "Burgundy"))
                box(f"Leather{c}", px - 0.15, YB - 0.26, z, px + 0.15, YB - 0.12, z + 0.22)
                cyl("Brass", [px - 0.08, YB - 0.19, z + 0.22], [px + 0.08, YB - 0.19, z + 0.22], 0.006, sections=6)
            else:
                c = rng.choice(list(GARMENT))
                for layer in range(rng.randint(4, 7)):
                    box(f"Fabric{c}", px - 0.15, YB - 0.33, z + layer * 0.035, px + 0.15, YB - 0.1, z + layer * 0.035 + 0.032)

# ---------------------------------------------------------------- centre table, ottoman, mannequins
TY0, TY1 = 36.3, 37.9
box("Walnut", CX - 0.36, TY0 + 0.12, F, CX + 0.36, TY1 - 0.12, F + 0.82)     # solid walnut plinth
box("Brass", CX - 0.37, TY0 + 0.11, F, CX + 0.37, TY1 - 0.11, F + 0.04)      # brass kick
box("MarbleTop", CX - 0.45, TY0, F + 0.82, CX + 0.45, TY1, F + 0.86)
for i, yc in enumerate((TY0 + 0.3, TY0 + 0.8, TY1 - 0.3)):
    if i == 1:   # handbag
        box("LeatherCamel", CX - 0.16, yc - 0.07, F + 0.86, CX + 0.16, yc + 0.07, F + 1.1)
        cyl("Brass", [CX - 0.09, yc, F + 1.1], [CX - 0.03, yc, F + 1.18], 0.006, 6)
        cyl("Brass", [CX - 0.03, yc, F + 1.18], [CX + 0.03, yc, F + 1.18], 0.006, 6)
        cyl("Brass", [CX + 0.03, yc, F + 1.18], [CX + 0.09, yc, F + 1.1], 0.006, 6)
        continue
    c = ["Ivory", "Navy"][i // 2]
    for layer in range(5):
        box(f"Fabric{c}", CX - 0.18, yc - 0.14, F + 0.86 + layer * 0.034, CX + 0.18, yc + 0.14, F + 0.86 + layer * 0.034 + 0.032)
box("Velvet", CX - 0.5, 39.55, F + 0.1, CX + 0.5, 40.05, F + 0.44)           # ottoman
box("Brass", CX - 0.46, 39.59, F, CX + 0.46, 40.01, F + 0.1)

for mx, coat in ((78.55, "Camel"), (79.95, "Black")):
    my = 33.15
    cyl("Brass", [mx, my, F], [mx, my, F + 0.02], 0.2, 24)
    cyl("Brass", [mx, my, F + 0.02], [mx, my, F + 0.48], 0.012, 8)
    for lx in (-0.06, 0.06):
        lathe("Mannequin", [(0.0, F + 0.04), (0.045, F + 0.05), (0.06, F + 0.5), (0.075, F + 0.95), (0.0, F + 0.96)], 14, at=(mx + lx, my))
    # coat: flared from shoulders to knee, slightly elliptical (deeper side-to-side than front-to-back)
    lathe(f"Fabric{coat}", [(0.0, F + 1.5), (0.17, F + 1.49), (0.2, F + 1.42), (0.18, F + 1.2), (0.2, F + 1.0),
                            (0.25, F + 0.66), (0.0, F + 0.65)], 24, sx=1.0, sy=0.62, at=(mx, my))
    lathe("Mannequin", [(0.0, F + 1.49), (0.05, F + 1.5), (0.045, F + 1.6), (0.0, F + 1.61)], 14, at=(mx, my))   # neck
    lathe("Mannequin", [(0.0, F + 1.6), (0.07, F + 1.63), (0.095, F + 1.71), (0.075, F + 1.8), (0.0, F + 1.84)], 18, at=(mx, my))
    for sx_ in (-1, 1):   # arms (sleeves)
        cyl(f"Fabric{coat}", [mx + sx_ * 0.2, my, F + 1.42], [mx + sx_ * 0.23, my + 0.03, F + 0.98], 0.045, 10)

# ---------------------------------------------------------------- export
sc = trimesh.Scene()
for k, lst in parts.items():
    mm = trimesh.util.concatenate(lst)
    mm.vertices = mm.vertices @ TOGL.T
    sc.add_geometry(mm, node_name=f"M_BOU_{k}", geom_name=f"M_BOU_{k}")
for k, q in pics.items():
    q.vertices = q.vertices @ TOGL.T
    sc.add_geometry(q, node_name=f"M_BOU_{k}", geom_name=f"M_BOU_{k}")
sc.export(OUT / "boutique.glb")
cs = trimesh.Scene()
for role in ("Ceiling", "LightStrip"):
    mm = trimesh.util.concatenate([m for r, m in ceiling if r == role])
    mm.vertices = mm.vertices @ TOGL.T
    cs.add_geometry(mm, node_name=f"M_BOU_{role}Ceil", geom_name=f"M_BOU_{role}Ceil")
cs.export(OUT / "boutique_ceiling.glb")
fabric_twill()

lights = [{"x": CX, "y": y, "z": CEIL - 0.25, "lumens": 1400, "radius_cm": 650, "kelvin": 3200} for y in (33.8, 36.4, 39.0)]
lights += [{"x": CX, "y": YB - 0.9, "z": F + 2.6, "lumens": 700, "radius_cm": 400, "kelvin": 3000}]
json.dump(lights, open(OUT / "boutique_lights.json", "w"), indent=1)

# viewpoints + tenant text
eye = [CX, YF + 0.9, F + 1.62]
vps = [v for v in shops["viewpoints"] if v["name"] not in ("GF-11", "Fashion Boutique")]
vps.append({"name": "Fashion Boutique", "loc": eye, "yaw": 90.0, "pitch": -6, "fov": 78})
vps.append({"name": "GF-11", "loc": eye, "yaw": 90.0, "pitch": -6, "fov": 78})
shops["viewpoints"] = vps
shop["tenant"] = "Premium fashion boutique (indicative fit-out)"
json.dump(shops, open(OUT / "shops.json", "w"), indent=1)
print({k: len(v) for k, v in parts.items()}, "pics", len(pics))
