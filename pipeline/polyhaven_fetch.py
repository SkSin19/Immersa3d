"""Download CC0 Poly Haven texture sets (2K JPG: diffuse, roughness, GL normal).

Output: KBWestWalk/RawTextures/<asset>/<asset>_{diff,rough,nor}.jpg  + credits.json
"""
import json, sys, urllib.request
from pathlib import Path

UA = {"User-Agent": "kb-poc-texture-fetch/1.0"}
ASSETS = ["concrete_floor_02", "concrete_wall_003", "marble_01", "interior_tiles", "concrete_tiles_02",
          "asphalt_02", "aerial_grass_rock", "metal_plate", "oak_veneer_01", "plastered_wall"]
MAPS = {"Diffuse": "diff", "Rough": "rough", "nor_gl": "nor"}
OUT = Path(__file__).resolve().parent.parent / "KBWestWalk" / "RawTextures"
OUT.mkdir(parents=True, exist_ok=True)

def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60)

total = 0
credits = {}
for a in ASSETS:
    files = json.load(get(f"https://api.polyhaven.com/files/{a}"))
    d = OUT / a; d.mkdir(exist_ok=True)
    for key, short in MAPS.items():
        try:
            info = files[key]["2k"]["jpg"]
        except KeyError:
            print("  missing", a, key); continue
        url = info["url"]
        if not url.startswith("https://dl.polyhaven.org/"):
            print("  skip unexpected host", url); continue
        data = get(url).read()
        if not (data[:3] == b"\xff\xd8\xff"):
            print("  not a jpeg, skipped", url); continue
        (d / f"{a}_{short}.jpg").write_bytes(data)
        total += len(data)
    credits[a] = f"https://polyhaven.com/a/{a} (CC0)"
    print(a, "ok", flush=True)
json.dump(credits, open(OUT / "credits.json", "w"), indent=1)
print(f"downloaded {total/1e6:.1f} MB")
