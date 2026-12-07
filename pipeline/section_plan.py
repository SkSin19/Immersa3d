"""Horizontal section cuts of the baked scene -> top-down PNGs (pipeline/out/section_<z>.png).

Usage: python section_plan.py 1.5 3.0 ...   (heights in metres, Z-up)
Draws every triangle edge crossing the plane (black), plus the CAD loose lines
within +-0.3 m of the plane (red). 10 px per metre over the site crop.
Also writes section_<z>.json with the segments (model metres) for later use.
"""
import json, pickle, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"; OUT.mkdir(exist_ok=True)
X0, Y0, X1, Y1 = 0.0, 10.0, 140.0, 140.0
PPM = 10

sys.setrecursionlimit(100000)
scene = pickle.load(open(ROOT / "cache" / "scene.pkl", "rb"))
curves = json.load(open(ROOT / "cache" / "curves.json"))
meta = scene.mesh_index


def to_px(x, y):
    return ((x - X0) * PPM, (Y1 - y) * PPM)


for zs in sys.argv[1:] or ["1.5"]:
    z = float(zs)
    img = Image.new("RGB", (int((X1 - X0) * PPM), int((Y1 - Y0) * PPM)), "white")
    d = ImageDraw.Draw(img)
    segs = []
    for p in scene.surface_primitives:
        path = getattr(meta.get(p.geom_name), "path", "") or ""
        if "Clipping" in path:
            continue
        v = np.asarray(p.positions, dtype=np.float64).reshape(-1, 3)
        if len(v) == 0:
            continue
        h = v[:, 1]  # Y-up height
        if h.min() > z or h.max() < z:
            continue
        P = np.column_stack([v[:, 0], -v[:, 2], h])
        f = np.asarray(p.indices, dtype=np.int64).reshape(-1, 3)
        tri = P[f]                      # (n,3,3)
        s = np.sign(tri[:, :, 2] - z)
        cross = (s.min(axis=1) < 0) & (s.max(axis=1) > 0)
        for t in tri[cross]:
            pts = []
            for a, b in ((0, 1), (1, 2), (2, 0)):
                za, zb = t[a, 2] - z, t[b, 2] - z
                if za * zb < 0:
                    u = za / (za - zb)
                    pts.append(t[a, :2] + u * (t[b, :2] - t[a, :2]))
            if len(pts) == 2:
                (ax, ay), (bx, by) = pts
                if X0 <= ax <= X1 and Y0 <= ay <= Y1:
                    segs.append([round(ax, 4), round(ay, 4), round(bx, 4), round(by, 4)])
                    d.line([to_px(ax, ay), to_px(bx, by)], fill="black", width=1)
    for c in curves:
        pts = c["pts"]
        if not pts or abs(np.mean([q[2] for q in pts]) - z) > 0.3 and not (abs(z) < 2 and abs(np.mean([q[2] for q in pts])) < 0.2):
            continue
        d.line([to_px(q[0], q[1]) for q in pts], fill=(220, 30, 30), width=1)
    # 10 m grid ticks
    for gx in range(int(X0), int(X1) + 1, 10):
        d.text(to_px(gx, Y1 - 1), str(gx), fill=(0, 120, 255))
    for gy in range(int(Y0), int(Y1) + 1, 10):
        d.text(to_px(X0 + 0.5, gy), str(gy), fill=(0, 120, 255))
    img.save(OUT / f"section_{zs}.png")
    json.dump(segs, open(OUT / f"section_{zs}.json", "w"))
    print(zs, "segments", len(segs), flush=True)
