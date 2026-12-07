"""Summarise loose CAD lines: by layer and by top path, with z range and segment count."""
import json, collections
from pathlib import Path

C = json.load(open(Path(__file__).parent / "cache" / "curves.json"))
by = collections.defaultdict(lambda: {"runs": 0, "segs": 0, "zmin": 1e9, "zmax": -1e9, "xmin": 1e9, "xmax": -1e9, "ymin": 1e9, "ymax": -1e9})
for c in C:
    top = " / ".join(p.strip() for p in c["path"].split("/")[:3])
    key = (c["layer"], top)
    e = by[key]
    e["runs"] += 1
    e["segs"] += max(0, len(c["pts"]) - 1)
    for x, y, z in c["pts"]:
        e["zmin"] = min(e["zmin"], z); e["zmax"] = max(e["zmax"], z)
        e["xmin"] = min(e["xmin"], x); e["xmax"] = max(e["xmax"], x)
        e["ymin"] = min(e["ymin"], y); e["ymax"] = max(e["ymax"], y)
for (layer, top), e in sorted(by.items(), key=lambda kv: -kv[1]["segs"])[:60]:
    print(f"{e['segs']:>7} segs {e['runs']:>6} runs z[{e['zmin']:.2f},{e['zmax']:.2f}] x[{e['xmin']:.0f},{e['xmax']:.0f}] y[{e['ymin']:.0f},{e['ymax']:.0f}]  {layer[:28]:28} {top[:90]}")
