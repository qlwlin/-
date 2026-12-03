"""Outdoor collision: only pavement, snow and ladders can be walked.

Everything else is solid. Buildings that have no interior stay closed;
the five modeled interiors keep a doorway you can stand in.
"""
import json
import math
import re
from collections import deque

import bpy
from mathutils.bvhtree import BVHTree

BLEND = r"C:\Users\Justin\Desktop\苹果镇的圣诞夜素材库\圣诞夜Blender工程打包_20261201\town_square.blend"
TOWN = r"C:\Users\Justin\Desktop\苹果镇的圣诞夜\web\world\town.json"
BLOCKED = -32768
PAVEMENT = re.compile(
    r"^Terrain$|^Cobblestone_Plaza$|^Snow_Patches$|Alley_[NS]_(floor|base|step)|"
    r"^(UL_|Park|RingRoad|BakeryForecourt|FlowerShopWest).*?(slab|ground|floor|deck|step|pad|base)|"
    r"^BakeryGravel_base$|^TH_(mound|bank|deck)$|Road_.*(floor|slab)|RoadSurface|"
    r"paving|approach|_pave|lawn|turf",
    re.I,
)
SHELL = re.compile(r"body|walls|wall|facade|plinth|base", re.I)
NOT_SHELL = re.compile(
    r"snow|ivy|leaf|pine|tree|lamp|window|glass|door|sign|eave|roof|chimney|railing|rail|rim",
    re.I,
)
DOORS = {
    "flower": (-30.16, -20.52),
    "bakery": (20.72, -15.72),
    "workshop": (-5.2, -9.8),
    "library": (20.72, 14.8),
    "community": (-8.08, 1.3),
    "chimney": (-30.9, -19.0),
}
CHECK = {
    "spawn": (36.08, 39.96),
    "glasses": (20.0, 25.5),
    "kids": (7.0, -5.0),
    "nora": (8.0, -6.0),
    **DOORS,
}


def visible(obj):
    return (obj.type == "MESH" and not obj.hide_render
            and not any(col.hide_render or col.name.startswith("09_") for col in obj.users_collection))


def kind(obj):
    name = obj.name
    if "flake" in name.lower():
        return "skip"
    if "ladder" in name.lower():
        return "ladder"
    if "snow" in name.lower():
        return "snow"
    if PAVEMENT.search(name):
        return "pavement"
    return "solid"


def surface(objects):
    points, faces = [], []
    for obj in objects:
        obj.data.calc_loop_triangles()
        offset = len(points)
        transform = obj.matrix_world
        points.extend(transform @ v.co for v in obj.data.vertices)
        faces.extend(tuple(index + offset for index in tri.vertices) for tri in obj.data.loop_triangles)
    if not faces:
        return None
    return BVHTree.FromPolygons(points, faces, all_triangles=True)


def footprint(obj):
    xs, ys = [], []
    transform = obj.matrix_world
    for vertex in obj.data.vertices:
        point = transform @ vertex.co
        if point.z < 1.5:
            xs.append(point.x)
            ys.append(point.y)
    if len(xs) < 3:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def main():
    bpy.ops.wm.open_mainfile(filepath=BLEND, use_scripts=False, load_ui=False)
    town = json.loads(open(TOWN, encoding="utf-8").read())
    layer = town["levels"][0]
    origin, step = layer["origin"], layer["step"]
    columns, rows = layer["columns"], layer["rows"]
    count = columns * rows
    groups = {"pavement": [], "snow": [], "ladder": [], "solid": []}
    shells = []
    shell_names = []
    for obj in bpy.data.objects:
        if not visible(obj):
            continue
        role = kind(obj)
        if role == "skip":
            continue
        groups[role].append(obj)
        if role == "solid" and SHELL.search(obj.name) and not NOT_SHELL.search(obj.name):
            box = footprint(obj)
            if box and (box[2] - box[0]) * (box[3] - box[1]) < 420:
                shells.append(box)
                shell_names.append(obj.name)
    print("groups", {key: len(value) for key, value in groups.items()}, "shells", len(shells), flush=True)
    print("shell sample", ", ".join(shell_names[:40]), flush=True)
    pavement = surface(groups["pavement"])
    snow = surface(groups["snow"])
    ladders = surface(groups["ladder"])
    blockers = surface(groups["solid"])

    def cell_at(x, y):
        col = int(round((x - origin[0]) / step))
        row = int(round((y - origin[1]) / step))
        if col < 0 or row < 0 or col >= columns or row >= rows:
            return -1
        return row * columns + col

    floor = [None] * count
    for index in range(count):
        x = origin[0] + (index % columns) * step
        y = origin[1] + (index // columns) * step
        if pavement is not None:
            z, remain = 24.0, 28.0
            for _ in range(8):
                hit, normal, _, _ = pavement.ray_cast((x, y, z), (0, 0, -1), remain)
                if hit is None:
                    break
                if abs(normal.z) > 0.42 and -4 < hit.z < 7:
                    floor[index] = hit.z
                    break
                z = hit.z - 0.05
                remain = z + 4
                if remain <= 0:
                    break
        if snow is not None and floor[index] is not None:
            hit, normal, _, _ = snow.ray_cast((x, y, floor[index] + 1.4), (0, 0, -1), 1.4)
            if hit is not None and abs(normal.z) > 0.4 and floor[index] + 0.03 < hit.z <= floor[index] + 1.25:
                floor[index] = hit.z
        if ladders is not None and floor[index] is not None:
            hit, normal, _, _ = ladders.ray_cast((x, y, floor[index] + 2.4), (0, 0, -1), 2.4)
            if hit is not None and hit.z > floor[index] - 0.05:
                floor[index] = max(floor[index], hit.z)

    prop = bytearray(count)
    blocked_by_prop = 0
    if blockers is not None:
        for index, ground in enumerate(floor):
            if ground is None:
                continue
            x = origin[0] + (index % columns) * step
            y = origin[1] + (index // columns) * step
            hit, _, _, _ = blockers.ray_cast((x, y, ground + 1.65), (0, 0, -1), 1.4)
            if hit is not None and hit.z > ground + 0.22:
                prop[index] = 1
                blocked_by_prop += 1

    shell_cell = bytearray(count)
    for box in shells:
        c0 = max(0, int(math.floor((box[0] - origin[0]) / step)))
        c1 = min(columns - 1, int(math.ceil((box[2] - origin[0]) / step)))
        r0 = max(0, int(math.floor((box[1] - origin[1]) / step)))
        r1 = min(rows - 1, int(math.ceil((box[3] - origin[1]) / step)))
        for row in range(r0, r1 + 1):
            start = row * columns
            for col in range(c0, c1 + 1):
                shell_cell[start + col] = 1
    for _ in range(2):
        thicken = [index for index, flag in enumerate(prop) if flag]
        for index in thicken:
            col, row = index % columns, index // columns
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = col + dc, row + dr
                if nc < 0 or nr < 0 or nc >= columns or nr >= rows:
                    continue
                nxt = nr * columns + nc
                if shell_cell[nxt]:
                    prop[nxt] = 1

    neighbors = ((1, 0), (-1, 0), (0, 1), (0, -1))

    def adjacent(index):
        col, row = index % columns, index // columns
        for dc, dr in neighbors:
            nc, nr = col + dc, row + dr
            if 0 <= nc < columns and 0 <= nr < rows:
                yield nr * columns + nc

    reached = bytearray(count)
    queue = deque()
    spawn_index = cell_at(36.08, 39.96)
    if spawn_index >= 0 and floor[spawn_index] is not None and not prop[spawn_index]:
        reached[spawn_index] = 1
        queue.append(spawn_index)
    for index in range(count):
        col, row = index % columns, index // columns
        if col not in (0, columns - 1) and row not in (0, rows - 1):
            continue
        if floor[index] is None or prop[index]:
            continue
        reached[index] = 1
        queue.append(index)
    while queue:
        index = queue.popleft()
        for nxt in adjacent(index):
            if reached[nxt] or floor[nxt] is None or prop[nxt]:
                continue
            if abs(floor[index] - floor[nxt]) > 1.8:
                continue
            reached[nxt] = 1
            queue.append(nxt)

    def near_door(index, point, radius):
        col, row = index % columns, index // columns
        x = origin[0] + col * step
        y = origin[1] + row * step
        return (x - point[0]) ** 2 + (y - point[1]) ** 2 <= radius * radius

    for point in DOORS.values():
        start = cell_at(*point)
        if start < 0 or floor[start] is None:
            continue
        for index in range(count):
            if near_door(index, point, 1.15):
                prop[index] = 0
        if reached[start]:
            continue
        previous = {start: None}
        door_queue = deque([start])
        found = None
        while door_queue:
            index = door_queue.popleft()
            if reached[index]:
                found = index
                break
            col, row = index % columns, index // columns
            if abs(col - start % columns) + abs(row - start // columns) > 14:
                continue
            for nxt in adjacent(index):
                if nxt in previous or floor[nxt] is None or prop[nxt]:
                    continue
                if abs(floor[index] - floor[nxt]) > 1.8:
                    continue
                previous[nxt] = index
                door_queue.append(nxt)
        while found is not None:
            reached[found] = 1
            prop[found] = 0
            found = previous[found]

    solid = bytearray(prop)
    sealed = 0
    for index in range(count):
        if floor[index] is not None and not prop[index] and not reached[index]:
            solid[index] = 1
            sealed += 1
    print("sealed interiors", sealed, flush=True)

    values = [BLOCKED if solid[i] or floor[i] is None else max(-32767, min(32767, round(floor[i] * 100)))
              for i in range(count)]
    layer["height"] = values
    with open(TOWN, "w", encoding="utf-8") as handle:
        json.dump(town, handle, ensure_ascii=False, separators=(",", ":"))
    print("wrote", "blocked", values.count(BLOCKED), "of", count, "props", blocked_by_prop, flush=True)
    for name, point in CHECK.items():
        index = cell_at(*point)
        value = None if index < 0 else values[index]
        ground = None if index < 0 else floor[index]
        covers = [shell_names[i] for i, box in enumerate(shells)
                  if box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]]
        outside = index >= 0 and reached[index]
        print(f"  {name:10} {'blocked' if value in (None, BLOCKED) else round(value / 100, 2)}"
              f" floor {None if ground is None else round(ground, 2)} outside {outside}"
              f" shells {covers[:3]}", flush=True)


if __name__ == "__main__":
    main()
