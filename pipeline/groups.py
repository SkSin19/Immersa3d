"""Summarise index.json objects by top-level path groups: count, tris, bbox."""
import json, os, sys, collections

IDX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "harness", "out", "kb", "index.json")
depth = int(sys.argv[1]) if len(sys.argv) > 1 else 2
objs = json.load(open(IDX, encoding="utf-8"))["objects"]
g = {}
for o in objs:
    parts = [p.strip() for p in o["path"].split("/")]
    key = " / ".join(parts[1:1 + depth]) if len(parts) > 1 else "(root faces)"
    e = g.setdefault(key, {"n": 0, "tris": 0, "min": [1e9] * 3, "max": [-1e9] * 3})
    e["n"] += 1
    e["tris"] += o["tris"]
    for i in range(3):
        e["min"][i] = min(e["min"][i], o["min"][i])
        e["max"][i] = max(e["max"][i], o["max"][i])
rows = sorted(g.items(), key=lambda kv: -kv[1]["tris"])
for k, e in rows[: int(sys.argv[2]) if len(sys.argv) > 2 else 80]:
    mn = ",".join(f"{v:.1f}" for v in e["min"]); mx = ",".join(f"{v:.1f}" for v in e["max"])
    print(f"{e['tris']:>8} tris {e['n']:>6} obj  [{mn}] .. [{mx}]  {k[:110]}")
print("groups:", len(g))
