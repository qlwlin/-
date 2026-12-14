"""从 town.glb 重算室外可行走格子。

只有建筑、植被、围栏、山脉挡路。路面、积雪、路牙、台阶、旋转木马和许愿井可以踩上去。
"""
import gzip
import json
import math
import shutil
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GLB = ROOT / "web" / "world" / "town.glb.gz"
TOWN = ROOT / "web" / "world" / "town.json"
BLOCKED = -32768
# 广场上的大圣诞树。模型被并进地块后认不出名字，按原来的树坑挡住。
CHRISTMAS_TREE = (-7.95, -3.75, -6.67, -2.77)

POINTS = {
    "spawn": (36.08, 39.96),
    "glasses": (20.0, 25.5),
    "kids": (7.0, -5.0),
    "nora": (8.0, -6.0),
    "carousel": (3.9, 0.5),
    "well": (-3.4, -4.9),
    "flower": (-30.16, -20.52),
    "bakery": (20.72, -15.72),
    "workshop": (-5.2, -9.8),
    "library": (20.72, 14.8),
    "community": (-8.08, 1.3),
    "chimney": (-30.9, -19.0),
    "tree": (20.4, 5.3),
}


def load_glb(path):
    data = gzip.open(path, "rb").read()
    offset = 12
    document = buffer = None
    while offset < len(data):
        size, kind = struct.unpack_from("<II", data, offset)
        chunk = data[offset + 8:offset + 8 + size]
        if kind == 0x4E4F534A:
            document = json.loads(chunk)
        elif kind == 0x004E4942:
            buffer = chunk
        offset += 8 + size
    return document, buffer


def mul(a, b):
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            out[col * 4 + row] = (
                a[row] * b[col * 4]
                + a[4 + row] * b[col * 4 + 1]
                + a[8 + row] * b[col * 4 + 2]
                + a[12 + row] * b[col * 4 + 3]
            )
    return out


def trs(node):
    if "matrix" in node:
        return node["matrix"]
    tx, ty, tz = node.get("translation", (0, 0, 0))
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = node.get("scale", (1, 1, 1))
    x2, y2, z2 = x + x, y + y, z + z
    xx, xy, xz = x * x2, x * y2, x * z2
    yy, yz, zz = y * y2, y * z2, z * z2
    wx, wy, wz = w * x2, w * y2, w * z2
    return [
        (1 - (yy + zz)) * sx, (xy + wz) * sx, (xz - wy) * sx, 0,
        (xy - wz) * sy, (1 - (xx + zz)) * sy, (yz + wx) * sy, 0,
        (xz + wy) * sz, (yz - wx) * sz, (1 - (xx + yy)) * sz, 0,
        tx, ty, tz, 1,
    ]


def apply(matrix, x, y, z):
    return (
        matrix[0] * x + matrix[4] * y + matrix[8] * z + matrix[12],
        matrix[1] * x + matrix[5] * y + matrix[9] * z + matrix[13],
        matrix[2] * x + matrix[6] * y + matrix[10] * z + matrix[14],
    )


def game_point(x, y, z):
    return x, -z, y


def read_accessor(document, buffer, index):
    accessor = document["accessors"][index]
    view = document["bufferViews"][accessor["bufferView"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    count = accessor["count"]
    kind = accessor["componentType"]
    width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[accessor["type"]]
    fmt, size = {
        5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2),
        5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4),
    }[kind]
    stride = view.get("byteStride", size * width)
    values = []
    for i in range(count):
        values.append(struct.unpack_from("<" + fmt * width, buffer, start + i * stride))
    return values


def mesh_triangles(document, buffer, mesh_index, cache):
    if mesh_index in cache:
        return cache[mesh_index]
    primitive = document["meshes"][mesh_index]["primitives"][0]
    positions = read_accessor(document, buffer, primitive["attributes"]["POSITION"])
    if "indices" in primitive:
        indices = [item[0] for item in read_accessor(document, buffer, primitive["indices"])]
    else:
        indices = list(range(len(positions)))
    cache[mesh_index] = (positions, indices)
    return cache[mesh_index]


def role(node_name):
    name = node_name or ""
    if "Carousel" in name:
        return "carousel"
    if "Hill" in name:
        return "mountain"
    if any(part in name for part in ("FR_", "Pine_", "Grove", "shrub", "Spruce", "Park_tree")):
        return "vegetation"
    return "tile"


def upward(a, b, c):
    ux, uy, uh = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vh = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx = uy * vh - uh * vy
    ny = uh * vx - ux * vh
    nh = ux * vy - uy * vx
    length = math.sqrt(nx * nx + ny * ny + nh * nh)
    return 0 if length < 1e-8 else nh / length


def cell_range(bounds, origin, step, columns, rows):
    minx, miny, maxx, maxy = bounds
    c0 = max(0, math.floor((minx - origin[0]) / step))
    c1 = min(columns - 1, math.ceil((maxx - origin[0]) / step))
    r0 = max(0, math.floor((miny - origin[1]) / step))
    r1 = min(rows - 1, math.ceil((maxy - origin[1]) / step))
    return c0, c1, r0, r1


def barycentric(px, py, a, b, c):
    den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if abs(den) < 1e-9:
        return None
    w1 = ((b[1] - c[1]) * (px - c[0]) + (c[0] - b[0]) * (py - c[1])) / den
    w2 = ((c[1] - a[1]) * (px - c[0]) + (a[0] - c[0]) * (py - c[1])) / den
    w3 = 1 - w1 - w2
    if min(w1, w2, w3) < -0.02:
        return None
    return w1 * a[2] + w2 * b[2] + w3 * c[2]


def crosses(ax, ay, bx, by, minx, miny, maxx, maxy):
    dx, dy = bx - ax, by - ay
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - minx), (dx, maxx - ax), (-dy, ay - miny), (dy, maxy - ay)):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            if t > t1:
                return False
            t0 = max(t0, t)
        else:
            if t < t0:
                return False
            t1 = min(t1, t)
    return True


def triangle_hits(a, b, c, minx, miny, maxx, maxy):
    for x, y, _ in (a, b, c):
        if minx <= x <= maxx and miny <= y <= maxy:
            return True
    for x, y in ((minx, miny), (maxx, miny), (minx, maxy), (maxx, maxy)):
        if barycentric(x, y, a, b, c) is not None:
            return True
    return (crosses(a[0], a[1], b[0], b[1], minx, miny, maxx, maxy)
            or crosses(b[0], b[1], c[0], c[1], minx, miny, maxx, maxy)
            or crosses(c[0], c[1], a[0], a[1], minx, miny, maxx, maxy))


def transformed(document, buffer, node, matrix, cache):
    positions, indices = mesh_triangles(document, buffer, node["mesh"], cache)
    points = []
    for x, y, z in positions:
        points.append(game_point(*apply(matrix, x, y, z)))
    return points, indices


def seal_pine_trunks(layer, document):
    """最后标记树根，避免修路和台阶烘焙重新放开树干所在格。"""
    ox, oy = layer["origin"]
    step, cols, rows = layer["step"], layer["columns"], layer["rows"]
    for node in document["nodes"]:
        if not node.get("name", "").startswith(("Model_FR_", "Model_Pine_")):
            continue
        if node["name"] == "Model_Pine_Park_tree0":
            x, y = 22.15, 32.65
        else:
            x, _, z = node["translation"]
            y = -z
        c, r = round((x - ox) / step), round((y - oy) / step)
        if 0 <= c < cols and 0 <= r < rows:
            layer["height"][r * cols + c] = BLOCKED


def main():
    document, buffer = load_glb(GLB)
    town = json.loads(TOWN.read_text(encoding="utf-8"))
    layer = town["levels"][0]
    origin = layer["origin"]
    step = layer["step"]
    columns, rows = layer["columns"], layer["rows"]
    count = columns * rows
    nodes = document["nodes"]
    worlds = [None] * len(nodes)
    identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]

    def walk(index, parent):
        worlds[index] = mul(parent, trs(nodes[index]))
        for child in nodes[index].get("children", []):
            walk(child, worlds[index])

    scene = document["scenes"][document.get("scene", 0)]
    for index in scene["nodes"]:
        walk(index, identity)

    cache = {}
    samples = [[] for _ in range(count)]
    wall = bytearray(count)
    solid = bytearray(count)
    half = step * 0.5

    def index_at(x, y):
        col = int(round((x - origin[0]) / step))
        row = int(round((y - origin[1]) / step))
        if col < 0 or row < 0 or col >= columns or row >= rows:
            return -1
        return row * columns + col

    def mark_disc(x, y, radius):
        c0, c1, r0, r1 = cell_range((x - radius, y - radius, x + radius, y + radius), origin, step, columns, rows)
        for row in range(r0, r1 + 1):
            for col in range(c0, c1 + 1):
                cx, cy = origin[0] + col * step, origin[1] + row * step
                if (cx - x) ** 2 + (cy - y) ** 2 <= radius * radius:
                    solid[row * columns + col] = 1

    def mark_box(x0, y0, x1, y1):
        c0, c1, r0, r1 = cell_range((x0, y0, x1, y1), origin, step, columns, rows)
        for row in range(r0, r1 + 1):
            cy = origin[1] + row * step
            if not (y0 - half <= cy <= y1 + half):
                continue
            for col in range(c0, c1 + 1):
                cx = origin[0] + col * step
                if x0 - half <= cx <= x1 + half:
                    solid[row * columns + col] = 1

    for index, node in enumerate(nodes):
        if worlds[index] is None or "mesh" not in node:
            continue
        kind = role(node.get("name", ""))
        if kind == "vegetation":
            gx, gy, _ = game_point(*apply(worlds[index], 0, 0, 0))
            mark_disc(gx, gy, 0.42)
            continue
        points, indices = transformed(document, buffer, node, worlds[index], cache)
        triangles = []
        for cursor in range(0, len(indices), 3):
            tri = (points[indices[cursor]], points[indices[cursor + 1]], points[indices[cursor + 2]])
            triangles.append(tri)
        if kind == "mountain":
            for tri in triangles:
                xs = [p[0] for p in tri]
                ys = [p[1] for p in tri]
                c0, c1, r0, r1 = cell_range((min(xs), min(ys), max(xs), max(ys)), origin, step, columns, rows)
                for row in range(r0, r1 + 1):
                    for col in range(c0, c1 + 1):
                        cx, cy = origin[0] + col * step, origin[1] + row * step
                        if triangle_hits(*tri, cx - half, cy - half, cx + half, cy + half):
                            solid[row * columns + col] = 1
            continue
        for tri in triangles:
            up = upward(*tri)
            heights = [p[2] for p in tri]
            low, high = min(heights), max(heights)
            xs = [p[0] for p in tri]
            ys = [p[1] for p in tri]
            if kind == "carousel":
                mesh_name = document["meshes"][node["mesh"]].get("name", "")
                if abs(up) < 0.7 or not any(part in mesh_name for part in ("Deck", "Step")):
                    continue
            elif abs(up) < 0.58:
                span = high - low
                if span < 0.85 or low > 4.5:
                    continue
                c0, c1, r0, r1 = cell_range((min(xs), min(ys), max(xs), max(ys)), origin, step, columns, rows)
                for row in range(r0, r1 + 1):
                    for col in range(c0, c1 + 1):
                        cx, cy = origin[0] + col * step, origin[1] + row * step
                        if triangle_hits(*tri, cx - half, cy - half, cx + half, cy + half):
                            wall[row * columns + col] = 1
                continue
            c0, c1, r0, r1 = cell_range((min(xs), min(ys), max(xs), max(ys)), origin, step, columns, rows)
            for row in range(r0, r1 + 1):
                for col in range(c0, c1 + 1):
                    cx, cy = origin[0] + col * step, origin[1] + row * step
                    height_here = barycentric(cx, cy, *tri)
                    if height_here is not None and -4 < height_here < 12:
                        samples[row * columns + col].append((height_here, up))

    mark_box(*CHRISTMAS_TREE)

    seen = bytearray(count)
    for start in range(count):
        if not wall[start] or seen[start]:
            continue
        stack = [start]
        seen[start] = 1
        group = []
        while stack:
            current = stack.pop()
            group.append(current)
            col, row = current % columns, current // columns
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = col + dc, row + dr
                if nc < 0 or nr < 0 or nc >= columns or nr >= rows:
                    continue
                nxt = nr * columns + nc
                if wall[nxt] and not seen[nxt]:
                    seen[nxt] = 1
                    stack.append(nxt)
        if len(group) >= 3:
            for item in group:
                solid[item] = 1
                wall[item] = 1
        else:
            for item in group:
                wall[item] = 0

    height = [None] * count
    mountain = bytearray(count)
    for i, group in enumerate(samples):
        upward_flats = [item for item in group if item[1] >= 0.72]
        flats = upward_flats or [item for item in group if item[1] <= -0.72]
        if flats:
            lowest = min(item[0] for item in flats)
            near = [item[0] for item in flats if item[0] <= lowest + 0.45]
            height[i] = max(near)
            continue
        steep = [item for item in group if item[1] >= 0.35]
        if not steep:
            continue
        top = max(item[0] for item in steep)
        if top >= 1.5:
            mountain[i] = 1
        else:
            height[i] = top

    # 三角形之间的缝用附近的路面补上。只向低处借高度，避免把山坡填进街道。
    for _ in range(4):
        changed = False
        for i, value in enumerate(height):
            if value is not None or solid[i] or mountain[i]:
                continue
            col, row = i % columns, i // columns
            best = None
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = col + dc, row + dr
                if nc < 0 or nr < 0 or nc >= columns or nr >= rows:
                    continue
                sample = height[nr * columns + nc]
                if sample is None or sample >= 2.4:
                    continue
                if best is None or sample < best:
                    best = sample
            if best is not None:
                height[i] = best
                changed = True
        if not changed:
            break

    # 墙体先加厚一格，把门洞暂时闭上，再从地图边缘灌水。
    # 灌不到、但脚下有地面的格子就是房子或围栏里面。
    barrier = bytearray(wall)
    for i in range(count):
        if not wall[i]:
            continue
        col, row = i % columns, i // columns
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                nc, nr = col + dc, row + dr
                if 0 <= nc < columns and 0 <= nr < rows:
                    barrier[nr * columns + nc] = 1
    outside = bytearray(count)
    stack = []
    for col in range(columns):
        stack.append(col)
        stack.append((rows - 1) * columns + col)
    for row in range(rows):
        stack.append(row * columns)
        stack.append(row * columns + columns - 1)
    for start in stack:
        if outside[start] or barrier[start]:
            continue
        outside[start] = 1
        flood = [start]
        while flood:
            current = flood.pop()
            col, row = current % columns, current // columns
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = col + dc, row + dr
                if nc < 0 or nr < 0 or nc >= columns or nr >= rows:
                    continue
                nxt = nr * columns + nc
                if outside[nxt] or barrier[nxt]:
                    continue
                outside[nxt] = 1
                flood.append(nxt)
    interior = 0
    for i, value in enumerate(height):
        if value is None or outside[i] or solid[i] or mountain[i]:
            continue
        solid[i] = 1
        interior += 1
    raised = 0
    for i, value in enumerate(height):
        # 高出街道的坡和屋顶是山脉或房顶，不能当平地踩上去。
        if value is not None and value >= 2.4 and not solid[i]:
            mountain[i] = 1
            raised += 1
    print("interior", interior, "raised", raised)

    values = []
    for i in range(count):
        if solid[i] or mountain[i] or height[i] is None:
            values.append(BLOCKED)
        else:
            values.append(max(-32767, min(32767, round(height[i] * 100))))

    def nearest_open(x, y, radius=2.2):
        center = index_at(x, y)
        best = None
        reach = int(radius / step) + 1
        col = int(round((x - origin[0]) / step))
        row = int(round((y - origin[1]) / step))
        for dr in range(-reach, reach + 1):
            for dc in range(-reach, reach + 1):
                nc, nr = col + dc, row + dr
                if nc < 0 or nr < 0 or nc >= columns or nr >= rows:
                    continue
                if values[nr * columns + nc] == BLOCKED:
                    continue
                dist = math.hypot(origin[0] + nc * step - x, origin[1] + nr * step - y)
                if dist <= radius and (best is None or dist < best):
                    best = dist
        return best if center < 0 or values[center] == BLOCKED else 0.0

    print("cells", count, "blocked", values.count(BLOCKED), "wall cells", sum(wall), "solid", sum(solid), "mountain", sum(mountain))
    for name, point in POINTS.items():
        gap = nearest_open(*point)
        print(f"  {name:12} {point}  gap {None if gap is None else round(gap, 2)}")

    # 门口若离主路超过一臂，就朝已经能走到的格子开一条门洞。
    # 不能朝封闭院子里的空格开，否则门会开在墙里面。
    linked = bytearray(count)
    spawn_index = index_at(*POINTS["spawn"])
    if spawn_index >= 0 and values[spawn_index] != BLOCKED:
        linked[spawn_index] = 1
        stack = [spawn_index]
        while stack:
            current = stack.pop()
            col, row = current % columns, current // columns
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                nc, nr = col + dc, row + dr
                if nc < 0 or nr < 0 or nc >= columns or nr >= rows:
                    continue
                nxt = nr * columns + nc
                if linked[nxt] or values[nxt] == BLOCKED:
                    continue
                if dc and dr and (values[row * columns + nc] == BLOCKED or values[nr * columns + col] == BLOCKED):
                    continue
                linked[nxt] = 1
                stack.append(nxt)
    for name in ("flower", "bakery", "workshop", "library", "community", "chimney"):
        x, y = POINTS[name]
        start = index_at(x, y)
        if start >= 0 and linked[start]:
            continue
        previous = [-1] * count
        queue = [start]
        previous[start] = start
        found = -1
        head = 0
        while head < len(queue):
            current = queue[head]
            head += 1
            if current != start and linked[current]:
                found = current
                break
            col, row = current % columns, current // columns
            if abs(col - start % columns) + abs(row - start // columns) > 10:
                continue
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = col + dc, row + dr
                if nc < 0 or nr < 0 or nc >= columns or nr >= rows:
                    continue
                nxt = nr * columns + nc
                if previous[nxt] >= 0 or mountain[nxt]:
                    continue
                previous[nxt] = current
                queue.append(nxt)
        if found < 0:
            print("door still sealed", name)
            continue
        print("clear", name,
              "to", round(origin[0] + (found % columns) * step, 2), round(origin[1] + (found // columns) * step, 2))
        current = previous[found]
        while current != start:
            if values[current] == BLOCKED:
                values[current] = values[found]
                linked[current] = 1
            current = previous[current]
        if values[start] == BLOCKED:
            values[start] = values[found]
        linked[start] = 1

    backup = ROOT / "tools" / "_town.json.prev"
    if backup.exists():
        previous = json.loads(backup.read_text(encoding="utf-8"))["levels"][0]["height"]
        if len(previous) == len(values):
            for i, old in enumerate(previous):
                if values[i] != BLOCKED and old != BLOCKED:
                    values[i] = old
    else:
        shutil.copyfile(TOWN, backup)
    layer["height"] = values
    if __package__:
        from .ring_road_stairs import bake
    else:
        from ring_road_stairs import bake
    bake(layer, document, buffer)
    seal_pine_trunks(layer, document)
    TOWN.write_text(json.dumps(town, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("wrote", TOWN, "blocked", values.count(BLOCKED))
    for name, point in POINTS.items():
        gap = nearest_open(*point)
        print(f"  {name:12} gap {None if gap is None else round(gap, 2)}")


if __name__ == "__main__":
    main()
