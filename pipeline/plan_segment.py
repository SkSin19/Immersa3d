"""Segment shop regions in the high-res ground-floor plan (full resolution).

Shops are the light-blue fill (220,233,249). Walls are ~7 px navy bands; door
arcs and text are thin (<=3 px) strokes. We build a barrier mask of thick
non-fill structure (opening removes thin strokes), then label fill regions.

Output (out/plan/):
  regions_px.json  - per region: id, area_px, bbox, centroid (full-res px)
  labels.npy       - int32 label image (full res; 0 = not a shop)
  columns_px.json  - white column squares [cx, cy, w_px, h_px]
  regions_preview.png
"""
import json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out" / "plan"; OUT.mkdir(parents=True, exist_ok=True)

a = np.asarray(Image.open(ROOT / "out" / "deck" / "gf_img0.png").convert("RGB")).astype(np.int16)
H, W, _ = a.shape
FILL = np.array([220, 233, 249], np.int16)
fill = (np.abs(a - FILL).max(axis=2) <= 8)
del_dark = ~fill
# thick barrier only: opening with 5x5 removes strokes thinner than ~5 px
barrier = ndi.binary_opening(del_dark, structure=np.ones((5, 5), bool))
free = fill | (del_dark & ~barrier)          # thin strokes become passable
free &= ~barrier
lab, n = ndi.label(free)
print("raw components", n, flush=True)

# keep components whose majority is shop fill and area >= ~3 m2 (at ~1.5 cm/px)
idx = np.arange(1, n + 1)
area = ndi.sum(np.ones((H, W), np.uint8), lab, idx)
fill_share = ndi.mean(fill.astype(np.float32), lab, idx)
PX_M = 0.0207  # measured: 1800 mm corridor = 87 px
keep =(area >= 1.2 / PX_M ** 2) & (fill_share > 0.6) & (area < 2500 / PX_M ** 2)
remap = np.zeros(n + 1, np.int32)
remap[1:][keep] = np.arange(1, keep.sum() + 1)
lab = remap[lab]
print("shop regions", int(keep.sum()), flush=True)

regions = []
for i, sl in enumerate(ndi.find_objects(lab)):
    if sl is None:
        continue
    comp = lab[sl] == (i + 1)
    ys, xs = np.nonzero(comp)
    regions.append({"id": i + 1, "area_px": int(comp.sum()),
                    "bbox": [int(sl[1].start), int(sl[0].start), int(sl[1].stop), int(sl[0].stop)],
                    "centroid": [float(xs.mean() + sl[1].start), float(ys.mean() + sl[0].start)]})
json.dump({"size": [W, H], "regions": regions}, open(OUT / "regions_px.json", "w"))
np.save(OUT / "labels.npy", lab)

# columns: near-white blobs, square, 30..90 px
white = (a.min(axis=2) > 245)
wl, wn = ndi.label(white)
cols = []
for i, sl in enumerate(ndi.find_objects(wl)):
    h = sl[0].stop - sl[0].start; w = sl[1].stop - sl[1].start
    if 25 < w < 95 and 25 < h < 95 and 0.75 < w / h < 1.33:
        if (wl[sl] == i + 1).mean() > 0.85:
            cols.append([(sl[1].start + sl[1].stop) / 2, (sl[0].start + sl[0].stop) / 2, w, h])
print("column candidates", len(cols))
json.dump(cols, open(OUT / "columns_px.json", "w"))

S = 4
prev = (a[::S, ::S] * 0.55).astype(np.uint8)
rng = np.random.default_rng(1)
pal = rng.integers(60, 255, (lab.max() + 1, 3)).astype(np.uint8)
ls = lab[::S, ::S]
prev[ls > 0] = pal[ls[ls > 0]]
for x, y, w, h in cols:
    xi, yi = int(x / S), int(y / S)
    prev[max(0, yi - 4):yi + 4, max(0, xi - 4):xi + 4] = [255, 0, 0]
Image.fromarray(prev).save(OUT / "regions_preview.png")
