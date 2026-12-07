"""Read the 'SHOP GF-xx' / 'SHOP B-xx' label inside each segmented region.

Input : out/deck/gf_img0.png, out/plan/regions_px.json, out/plan/labels.npy
Output: out/plan/labels_ocr.json  {region_id: {"label": "GF-60", "raw": [...]}}
"""
import json, re, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import numpy as np
from PIL import Image
from rapidocr import RapidOCR

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent
P = ROOT / "out" / "plan"
img = np.asarray(Image.open(ROOT / "out" / "deck" / "gf_img0.png").convert("RGB"))
regs = json.load(open(P / "regions_px.json"))["regions"]
lab = np.load(P / "labels.npy")
eng = RapidOCR()
PAT = re.compile(r"\b(GF|G\.F|6F|B|8)\s*[-–_.]?\s*(\d{1,3})\b", re.I)

out = {}
for r in regs:
    x0, y0, x1, y1 = r["bbox"]
    crop = img[y0:y1, x0:x1].copy()
    # blank everything outside this region so neighbours' labels don't leak in
    m = lab[y0:y1, x0:x1] == r["id"]
    crop[~m] = 255
    # upscale small crops for OCR
    h, w = crop.shape[:2]
    s = 1.0 if min(h, w) > 220 else 220.0 / max(1, min(h, w))
    im = Image.fromarray(crop)
    if s > 1:
        im = im.resize((int(w * s), int(h * s)), Image.BICUBIC)
    res = eng(np.asarray(im))
    texts = list(res.txts) if res is not None and res.txts is not None else []
    joined = " ".join(texts).upper().replace("O", "0") if texts else ""
    label, uncertain = None, False
    for t in texts:
        t2 = t.strip().replace(" ", "")
        mm = re.fullmatch(r"(GF|G\.F|6F|[ABC8])[-–_.~]?([0-9A-Za-z?|]{1,3})", t2, re.I)
        if not mm:
            continue
        pre = mm.group(1).upper()
        pre = "GF" if pre in ("GF", "G.F", "6F") else ("B" if pre == "8" else pre)
        dig = mm.group(2).translate(str.maketrans({"i": "1", "I": "1", "l": "1", "|": "1", "o": "0", "O": "0", "S": "5", "s": "5", "Z": "2", "z": "2"}))
        if dig.isdigit():
            label = f"{pre}-{int(dig):02d}"
        else:
            label, uncertain = f"{pre}-{dig}", True
        break
    out[r["id"]] = {"label": label, "uncertain": uncertain, "raw": texts}
    print(r["id"], label, texts, flush=True)

json.dump(out, open(P / "labels_ocr.json", "w"), indent=1)
found = [v["label"] for v in out.values() if v["label"]]
print("labelled", len(found), "of", len(out), "dupes", sorted({x for x in found if found.count(x) > 1}))
