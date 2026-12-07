"""Contact sheet of region crops for manual label review: python plan_review.py 45 47 61 ..."""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent
P = ROOT / "out" / "plan"
img = Image.open(ROOT / "out" / "deck" / "gf_img0.png").convert("RGB")
regs = {str(r["id"]): r for r in json.load(open(P / "regions_px.json"))["regions"]}
ids = sys.argv[1:]
T = 260
sheet = Image.new("RGB", (T * min(6, len(ids)), T * ((len(ids) + 5) // 6)), "white")
for k, i in enumerate(ids):
    x0, y0, x1, y1 = regs[i]["bbox"]
    pad = 60
    c = img.crop((x0 - pad, y0 - pad, x1 + pad, y1 + pad))
    c.thumbnail((T, T - 20))
    sheet.paste(c, ((k % 6) * T, (k // 6) * T + 20))
    ImageDraw.Draw(sheet).text(((k % 6) * T + 4, (k // 6) * T + 4), f"#{i}", fill=(255, 0, 0))
sheet.save(P / "review.png")
