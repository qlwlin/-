"""Check the actual shipped GLB, including finger weights and clip bindings."""
import gzip
import json
from pathlib import Path
import re
import struct

world = Path(__file__).resolve().parents[1] / "web/world"
raw = gzip.decompress((world / "characters.glb.gz").read_bytes())
size = struct.unpack_from("<I", raw, 12)[0]
doc = json.loads(raw[20:20+size])
binary = memoryview(raw)[28+size:]
manifest = json.loads((world / "characters.json").read_text("utf-8"))
nodes = doc["nodes"]
clips = {a["name"]: a for a in doc["animations"]}


def rows(i):
    a = doc["accessors"][i]
    view = doc["bufferViews"][a["bufferView"]]
    start = a.get("byteOffset", 0) + view.get("byteOffset", 0)
    reader = struct.Struct("<4" + {5121:"B", 5123:"H", 5126:"f"}[a["componentType"]])
    stride = view.get("byteStride", reader.size)
    return (reader.unpack_from(binary, start+n*stride) for n in range(a["count"]))


for cid, meta in manifest["cast"].items():
    body = next(n for n in nodes if n["name"] == cid+"_body")
    joints = doc["skins"][body["skin"]]["joints"]
    fingers = {i for i in joints if re.search(r"(?:Index|Middle|Ring|Pinky|Thumb)[123]",nodes[i]["name"])}
    weighted = set()
    triangles = 0
    for p in doc["meshes"][body["mesh"]]["primitives"]:
        attrs = p["attributes"]
        triangles += doc["accessors"][p["indices"]]["count"]//3
        for js, ws in zip(rows(attrs["JOINTS_0"]), rows(attrs["WEIGHTS_0"])):
            weighted.update(joints[j] for j,w in zip(js,ws) if w>0)
    assert triangles <= 28000 and len(fingers)==22 and fingers<=weighted, (cid, triangles, fingers-weighted)
    for clip in manifest["clips"]:
        targets = {c["target"]["node"] for c in clips[cid+"_"+clip]["channels"] if c["target"]["path"]=="rotation"}
        assert fingers<=targets, (cid, clip, fingers-targets)
    print(f"{cid}: {triangles} triangles, 22 weighted fingers joints, 4 bound clips")
