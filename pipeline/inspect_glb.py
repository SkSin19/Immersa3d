"""Quick look at the harness GLB structure and index.json objects (read-only)."""
import json, os, struct, sys, collections

GLB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "harness", "out", "kb", "model.glb")
IDX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "harness", "out", "kb", "index.json")

with open(GLB, "rb") as f:
    magic, ver, length = struct.unpack("<III", f.read(12))
    clen, ctype = struct.unpack("<II", f.read(8))
    gj = json.loads(f.read(clen))

print("nodes", len(gj.get("nodes", [])), "meshes", len(gj.get("meshes", [])),
      "materials", len(gj.get("materials", [])), "accessors", len(gj.get("accessors", [])))
print("scenes", gj.get("scenes")[:1] if len(json.dumps(gj.get("scenes"))) < 500 else "big")
for n in gj["nodes"][:15]:
    print({k: (v if k != "children" else f"[{len(v)}]") for k, v in n.items()})
print("materials sample:", [m.get("name") for m in gj["materials"][:40]])
print("mesh sample:", [m.get("name") for m in gj["meshes"][:10]])
print("extras keys:", list(gj["nodes"][1].get("extras", {}).keys()) if len(gj["nodes"]) > 1 else None)

idx = json.load(open(IDX, encoding="utf-8"))
print("index keys:", list(idx.keys()))
objs = idx.get("objects", [])
print("objects", len(objs))
for o in objs[:5]:
    print(o)
c = collections.Counter(o.get("layer") for o in objs)
print(c.most_common(30))
