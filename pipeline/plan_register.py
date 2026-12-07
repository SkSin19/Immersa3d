"""Register plan pixels -> model metres by matching column centres.

Model columns: small square loops in the 1.5 m section (out/section_1.5.json).
Plan columns : white squares (out/plan/columns_px.json).
Transform    : X = s*px + tx,  Y = -s*py + ty  (plans are axis-aligned, north up)
Output       : out/plan/register.json {s, tx, ty, inliers, rms_m}
               out/plan/register_check.png (model section in black, plan columns mapped in red)
"""
import json, itertools
from pathlib import Path
import numpy as np
from shapely.geometry import LineString
from shapely.ops import polygonize, unary_union
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
P = ROOT / "out" / "plan"
segs = json.load(open(ROOT / "out" / "section_1.5.json"))
lines = unary_union([LineString([(a, b), (c, d)]) for a, b, c, d in segs if (a, b) != (c, d)])
mcols = []
for poly in polygonize(lines):
    x0, y0, x1, y1 = poly.bounds
    w, h = x1 - x0, y1 - y0
    if 0.3 < w < 1.3 and 0.3 < h < 1.3 and 0.6 < w / h < 1.7 and poly.area > 0.8 * w * h:
        c = poly.centroid
        mcols.append((c.x, c.y, w, h))
# dedupe (inner/outer loops)
M = []
for c in mcols:
    if all((c[0] - d[0]) ** 2 + (c[1] - d[1]) ** 2 > 0.25 for d in M):
        M.append(c)
M = np.array(M)
I = np.array(json.load(open(P / "columns_px.json")))
print("model columns", len(M), "plan columns", len(I))

s0 = 0.0207
best = (0, None)
tol = 0.45
for i in range(len(I)):
    for j in range(len(M)):
        tx = M[j, 0] - s0 * I[i, 0]
        ty = M[j, 1] + s0 * I[i, 1]
        X = s0 * I[:, 0] + tx; Y = -s0 * I[:, 1] + ty
        d = np.sqrt(((X[:, None] - M[None, :, 0]) ** 2 + (Y[:, None] - M[None, :, 1]) ** 2).min(axis=1))
        n = int((d < tol).sum())
        if n > best[0]:
            best = (n, (tx, ty))
print("coarse inliers", best[0])
tx, ty = best[1]
s = s0
for it in range(6):
    X = s * I[:, 0] + tx; Y = -s * I[:, 1] + ty
    D = (X[:, None] - M[None, :, 0]) ** 2 + (Y[:, None] - M[None, :, 1]) ** 2
    j = D.argmin(axis=1); d = np.sqrt(D.min(axis=1))
    ok = d < (tol if it < 2 else 0.3)
    # least squares: [px 1 0; -py 0 1] [s tx ty]^T = [X Y]
    A = np.zeros((2 * ok.sum(), 3)); bvec = np.zeros(2 * ok.sum())
    A[0::2, 0] = I[ok, 0]; A[0::2, 1] = 1; bvec[0::2] = M[j[ok], 0]
    A[1::2, 0] = -I[ok, 1]; A[1::2, 2] = 1; bvec[1::2] = M[j[ok], 1]
    (s, tx, ty), *_ = np.linalg.lstsq(A, bvec, rcond=None)
    rms = float(np.sqrt(np.mean(d[ok] ** 2)))
    print(f"iter {it}: s={s:.6f} m/px  inliers={ok.sum()}  rms={rms:.3f} m")
json.dump({"s": s, "tx": tx, "ty": ty, "inliers": int(ok.sum()), "rms_m": rms}, open(P / "register.json", "w"), indent=1)

# check image: 10 px per metre
PPM, X0, Y1 = 10, 0.0, 140.0
img = Image.new("RGB", (1400, 1300), "white"); dr = ImageDraw.Draw(img)
for a, b, c, d in segs:
    dr.line([((a - X0) * PPM, (Y1 - b) * PPM), ((c - X0) * PPM, (Y1 - d) * PPM)], fill="black")
for px, py, *_ in I:
    X = s * px + tx; Y = -s * py + ty
    dr.ellipse([(X - X0) * PPM - 4, (Y1 - Y) * PPM - 4, (X - X0) * PPM + 4, (Y1 - Y) * PPM + 4], outline="red", width=2)
img.save(P / "register_check.png")
