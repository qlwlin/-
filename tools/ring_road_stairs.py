"""只把环路石阶的可见踏面烘焙到已有导航层，不改变周围山坡和街巷。"""
import json

if __package__:
    from . import rebuild_town_nav as nav
else:
    import rebuild_town_nav as nav


def bake(layer, document, buffer):
    origin, step = layer["origin"], layer["step"]
    columns, rows = layer["columns"], layer["rows"]
    surfaces = {}
    for node in document["nodes"]:
        if node.get("name") != "Model_2_-1":
            continue
        for part in document["meshes"][node["mesh"]]["primitives"]:
            material = document["materials"][part["material"]]["name"]
            if not material.startswith("TS_vcol_flagstone"):
                continue
            vertices = [nav.game_point(*p) for p in nav.read_accessor(
                document, buffer, part["attributes"]["POSITION"])]
            indices = [i for i, in nav.read_accessor(document, buffer, part["indices"])]
            for i in range(0, len(indices), 3):
                tri = [vertices[j] for j in indices[i:i + 3]]
                if nav.upward(*tri) < .94:
                    continue
                xs, ys, _ = zip(*tri)
                if min(xs) < 37 or max(xs) > 41 or min(ys) < -27 or max(ys) > 3:
                    continue
                c0, c1, r0, r1 = nav.cell_range(
                    (min(xs), min(ys), max(xs), max(ys)), origin, step, columns, rows)
                for r in range(r0, r1 + 1):
                    for c in range(c0, c1 + 1):
                        z = nav.barycentric(origin[0] + c * step, origin[1] + r * step, *tri)
                        if z is not None:
                            k = r * columns + c
                            surfaces[k] = max(surfaces.get(k, -32768), round(z * 100))
    if not surfaces or max(surfaces.values()) < 850:
        raise ValueError("未找到完整的环路石阶踏面")
    for k, height in surfaces.items():
        layer["height"][k] = height
    return len(surfaces)


if __name__ == "__main__":
    town = json.loads(nav.TOWN.read_text(encoding="utf-8"))
    print(bake(town["levels"][0], *nav.load_glb(nav.GLB)))
    nav.TOWN.write_text(json.dumps(town, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
