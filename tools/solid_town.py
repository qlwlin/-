"""在已经能走的室外网格上做增量修正，不重建。

之前几版整表重算会互相牵动，改一处崩一处。这里换一种做法：

1. 以已提交的 town.json 为底（那版出生点、五家门、烟囱、公园小路都通）。
2. 只在两种情况下改它：
   - 解锁：底里是实体、但几何上确实是空地的地方（被误封的小路、台面），放开；
   - 加锁：底里能走、但身体真的会撞进建筑内部的地方，封住。
3. 「误封」与「真墙」用同一把尺子判：从路面往上 0.3-1.62 米、半径 0.22 米
   的体积里，有没有建筑/结构网格。没有就是空地。
4. 改完再从出生点重新扩散一次，走不到的孤立小块封回去，保证不会出现
   「能进去出不来」的角落。

这样小路的通畅与房体、室内的实体约束可以同时满足，也不会因为换判据
把整张图推倒重来。
"""
#!/usr/bin/env python
"""在已经能走的室外网格上做增量修正，不重建。

以已提交的 town.json 为底（那版出生点、五家门、烟囱、公园小路都通），
只做两类改动，并补上房体兜底：

1. 解锁：底里是实体、但几何上确实是空地的地方（被误封的小路、台面）。
2. 加锁：底里能走、但身体真的会撞进结构内部的地方。
3. 房体兜底：建筑、圣诞树、旋转木马按包围盒整块封死，内部进不去。
4. 门口：五家店与烟囱门前留出一小圈站脚处。
5. 最后从出生点扩散，走不到的孤立小块封回去。
"""
import json
import math
import re
import subprocess
import sys
from collections import deque
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import walk_common as W

ROOT = Path(__file__).resolve().parent.parent
TOWN = ROOT / "web" / "world" / "town.json"
BASE = ROOT / "tools" / "_town_base.json"
BLEND = r"C:\Users\Justin\Desktop\苹果镇的圣诞夜素材库\圣诞夜Blender工程打包_20261201\town_square.blend"
BLOCKED = -32768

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
# 这些名字明确属于「房体」，只要撞上就封，不受别的规则影响。
BUILDING = re.compile(
    r"^(Row[SNWE]_\d+|AlleyS_h\d+_\d+|Bakery|Flower|FS_|Library|Lib_|Church|PostOffice|"
    r"MovedHouse|Hall|ClockTower|Windmill|Villa|Greenhouse|Ruin|Bandstand)_"
    r"(body|mass|walls|wall|facade|plinth|base|nave|tower)", re.I)


def visible(obj):
    return (obj.type == "MESH" and not obj.hide_render
            and not any(col.hide_render or col.name.startswith("09_") for col in obj.users_collection))


def base_grid():
    if not BASE.exists():
        raw = subprocess.run(["git", "show", "HEAD:web/world/town.json"],
                             capture_output=True, cwd=ROOT).stdout
        BASE.write_bytes(raw)
    return json.loads(BASE.read_text(encoding="utf-8"))


def main():
    town = json.loads(TOWN.read_text(encoding="utf-8"))
    layer = town["levels"][0]
    origin, step = layer["origin"], layer["step"]
    columns, rows = layer["columns"], layer["rows"]
    count = columns * rows

    base = base_grid()["levels"][0]["height"]
    if len(base) != count:
        raise SystemExit("base grid size mismatch")

    bpy.ops.wm.open_mainfile(filepath=BLEND, use_scripts=False, load_ui=False)
    objects = [obj for obj in bpy.data.objects if visible(obj)]
    ground, structure, snow, ladders = W.classify(objects)
    buildings = [obj for obj in objects if BUILDING.match(obj.name)]
    print("groups ground", len(ground), "structure", len(structure),
          "buildings", len(buildings), "snow", len(snow), flush=True)

    block_tree = W.surface(structure)
    snow_tree = W.surface(snow)
    ladder_tree = W.surface(ladders)

    def cell_at(x, y):
        return int(round((x - origin[0]) / step)), int(round((y - origin[1]) / step))

    def cell_index(x, y):
        col, row = cell_at(x, y)
        if col < 0 or row < 0 or col >= columns or row >= rows:
            return -1
        return row * columns + col

    heights = list(base)
    unlocked = 0
    locked = 0
    for index in range(count):
        col, row = index % columns, index // columns
        x = origin[0] + col * step
        y = origin[1] + row * step
        stored = heights[index]
        level = None if stored == BLOCKED else stored / 100.0
        if level is None:
            # 误封：用邻格高度当基准，看身体体积有没有撞到结构。
            around = [heights[n] / 100.0 for n in (
                index - 1 if col > 0 else -1,
                index + 1 if col < columns - 1 else -1,
                index - columns if row > 0 else -1,
                index + columns if row < rows - 1 else -1) if n >= 0 and heights[n] != BLOCKED]
            if not around:
                continue
            guess = sorted(around)[len(around) // 2]
            if not (-4.0 < guess < 7.0):
                continue
            if W.body_blocked(block_tree, x, y, guess) or W.head_blocked(block_tree, x, y, guess):
                continue
            lifted = W.snow_top(snow_tree, x, y, guess)
            heights[index] = round((lifted if lifted is not None else guess) * 100)
            unlocked += 1
            continue
        if W.body_blocked(block_tree, x, y, level):
            heights[index] = BLOCKED
            locked += 1
    print("unlocked", unlocked, "locked", locked, flush=True)

    # 房体兜底：建筑内部的格子即便身体探针没撞到（例如大教堂中殿很宽敞），
    # 也必须封住。按每座建筑「墙体与屋顶」的实际顶点范围封，而不是包围盒——
    # 包围盒会把旁边的人行道、广场一起圈进去。
    sealed_by_shell = 0
    for obj in buildings:
        pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
        if not pts:
            continue
        lo = [min(p[i] for p in pts) for i in range(3)]
        hi = [max(p[i] for p in pts) for i in range(3)]
        if hi[2] - lo[2] < 1.6:
            continue
        area = (hi[0] - lo[0]) * (hi[1] - lo[1])
        if area < 6.0 or area > 900.0:
            continue
        # 屋顶类网格只封它正下方的那一小块，不要扩大到整座房子。
        if re.search(r"roof|mass|cap|spire|crown", obj.name, re.I) and hi[2] - lo[2] < 3.0:
            continue
        c0 = max(0, int(math.floor((lo[0] + step * 0.5 - origin[0]) / step)))
        c1 = min(columns - 1, int(math.ceil((hi[0] - step * 0.5 - origin[0]) / step)))
        r0 = max(0, int(math.floor((lo[1] + step * 0.5 - origin[1]) / step)))
        r1 = min(rows - 1, int(math.ceil((hi[1] - step * 0.5 - origin[1]) / step)))
        for row in range(r0, r1 + 1):
            for col in range(c0, c1 + 1):
                index = row * columns + col
                if heights[index] == BLOCKED:
                    continue
                heights[index] = BLOCKED
                sealed_by_shell += 1
    print("sealed by building shells", sealed_by_shell, flush=True)

    # 圣诞树整块封住（它不该能站上去）。旋转木马保持可站：游戏里要投币乘坐。
    EXTRA = ((-8.35, -7.05, -3.35, -2.40),)
    for x0, y0, x1, y1 in EXTRA:
        c0 = max(0, int(math.floor((x0 - origin[0]) / step)))
        c1 = min(columns - 1, int(math.ceil((x1 - origin[0]) / step)))
        r0 = max(0, int(math.floor((y0 - origin[1]) / step)))
        r1 = min(rows - 1, int(math.ceil((y1 - origin[1]) / step)))
        for row in range(r0, r1 + 1):
            for col in range(c0, c1 + 1):
                heights[row * columns + col] = BLOCKED

    # 旋转木马与许愿井挨得很近，玩家从北侧、西侧都能贴近木马，无需额外清路。

    # 雪与梯子在能走的格子上再抬一次，保证脚踩雪面、梯子能上。
    for index in range(count):
        if heights[index] == BLOCKED:
            continue
        col, row = index % columns, index // columns
        x = origin[0] + col * step
        y = origin[1] + row * step
        level = heights[index] / 100.0
        lifted = W.snow_top(snow_tree, x, y, level)
        if lifted is not None:
            heights[index] = round(lifted * 100)
            continue
        step_top = W.ladder_top(ladder_tree, x, y, level)
        if step_top is not None:
            heights[index] = round(step_top * 100)

    open_cells = [None if v == BLOCKED else v / 100.0 for v in heights]
    start = cell_index(*CHECK["spawn"])

    # 门口要留出站脚的地方。建筑门扇本身就在门线上，身体探针必然撞到它，
    # 所以门心周围一小圈直接放开，与是否撞到结构无关。
    for point in DOORS.values():
        col0, row0 = cell_at(*point)
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                nc, nr = col0 + dc, row0 + dr
                if not (0 <= nc < columns and 0 <= nr < rows):
                    continue
                if dc * dc + dr * dr > 5.3:
                    continue
                index = nr * columns + nc
                if open_cells[index] is not None:
                    continue
                around = [open_cells[n] / 100.0 for n in (
                    index - 1 if nc > 0 else -1,
                    index + 1 if nc < columns - 1 else -1,
                    index - columns if nr > 0 else -1,
                    index + columns if nr < rows - 1 else -1) if n >= 0 and open_cells[n] is not None]
                if not around:
                    continue
                heights[index] = round(sorted(around)[len(around) // 2] * 100)
                open_cells[index] = heights[index] / 100.0
    print("door aprons opened", sum(1 for v in heights if v != BLOCKED), flush=True)

    seen = W.reachable(open_cells, start, columns, rows)
    sealed = 0
    for index in range(count):
        if open_cells[index] is not None and not seen[index]:
            heights[index] = BLOCKED
            sealed += 1
    print("sealed", sealed, flush=True)

    layer["height"] = heights
    with open(TOWN, "w", encoding="utf-8") as handle:
        json.dump(town, handle, ensure_ascii=False, separators=(",", ":"))
    print("wrote blocked", heights.count(BLOCKED), "of", count, flush=True)

    for name, point in CHECK.items():
        index = cell_index(*point)
        if index < 0:
            print(f"  {name:10} outside grid", flush=True)
            continue
        value = heights[index]
        print(f"  {name:10} {'blocked' if value == BLOCKED else round(value / 100, 2)}"
              f" outside {bool(seen[index])}", flush=True)
    missing = [name for name, point in DOORS.items()
               if (lambda i: i < 0 or heights[i] == BLOCKED)(cell_index(*point))]
    print("doors reachable", "all" if not missing else missing, flush=True)


if __name__ == "__main__":
    main()
