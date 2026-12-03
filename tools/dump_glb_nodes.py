"""Extract node names and translations from the exported GLB files."""
import gzip
import json
import struct
import sys
from pathlib import Path


def glb_json(path: Path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as handle:
        data = handle.read()
    magic, version, length = struct.unpack("<III", data[:12])
    assert magic == 0x46546C67, "not a GLB"
    offset = 12
    while offset < length:
        size, kind = struct.unpack("<II", data[offset:offset + 8])
        if kind == 0x4E4F534A:  # JSON
            return json.loads(data[offset + 8:offset + 8 + size])
        offset += 8 + size
    raise ValueError("no JSON chunk")


def summarize(document, keyword=None):
    nodes = document.get("nodes", [])
    scenes = document.get("scenes", [])
    roots = set()
    for scene in scenes:
        roots.update(scene.get("nodes", []))
    rows = []
    for index, node in enumerate(nodes):
        name = node.get("name", "")
        if keyword and keyword.lower() not in name.lower():
            continue
        translation = node.get("translation", None)
        rows.append((index, name, translation, index in roots, node.get("children") is not None))
    return rows


if __name__ == "__main__":
    world = Path(__file__).resolve().parent.parent / "web" / "world"
    target = sys.argv[1] if len(sys.argv) > 1 else "town"
    keyword = sys.argv[2] if len(sys.argv) > 2 else None
    path = world / (target + ".glb.gz")
    document = glb_json(path)
    print(f"nodes: {len(document.get('nodes', []))}, meshes: {len(document.get('meshes', []))}")
    for index, name, translation, root, has_children in summarize(document, keyword):
        where = " ROOT" if root else ""
        position = "" if translation is None else " @[" + ", ".join(f"{value:.2f}" for value in translation) + "]"
        print(f"{index:4d} {name}{position}{where}")