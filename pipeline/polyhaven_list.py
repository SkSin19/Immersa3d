"""List the most-downloaded Poly Haven textures per category (CC0)."""
import json, sys, urllib.request

UA = {"User-Agent": "kb-poc-texture-fetch/1.0"}
def get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))

for cat in sys.argv[1:]:
    d = get(f"https://api.polyhaven.com/assets?t=textures&c={cat}")
    top = sorted(d.items(), key=lambda kv: -kv[1].get("download_count", 0))[:6]
    print(cat, "->", [(k, v.get("name")) for k, v in top])
