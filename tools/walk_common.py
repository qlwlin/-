"""行走网格的公共判定：哪里是地面，哪里是实体。

不靠名字白名单，靠几何：

1. 铺地类网格（朝上面积占一半以上）集合成「地面」；其余是「结构」。
   用面积而不是面数，是因为广场铺地由几千块小石头组成，侧面比顶面多得多。
2. 每格先用地面集合算「脚下这一层」，再用结构集合做碰撞。
   地面集合不含屋顶、雨棚、屋檐这些立面为主的网格，所以它们不会把人抬上去。
3. 实体碰撞分三块，都是几何判据：
   - 身体体积：离地 0.30-1.62 米、半径 0.22 米，撞到结构就挡；
   - 头顶：离地 1.70 米向上 1 米，撞到结构说明这里有横梁/拱顶，挡。
     （拱门净高 3.6 米，人从下面过得去；雨棚 2.0 米，也过得去。）
   - 地面集合里的「高台」：某块地面比其他地面高出 0.8 米以上，就当成台体挡住，
     台阶类的高差低于这个值，照常能上。
4. 雪另算：踩到雪的上表面，但只抬 1.25 米以内，屋顶的雪不会把人送上去。
5. 从出生点做一次扩散，爬升 0.75 米以内算能过。到不了的格子一律封住，
   所以没做室内的房子即便有地板也进不去。
"""
import math

from mathutils import Vector
from mathutils.bvhtree import BVHTree

BODY_LOW = 0.30
BODY_HIGH = 1.62
BODY_RADIUS = 0.22
HEAD_CLEAR = 1.70
HEAD_SPAN = 1.05
SNOW_LIFT = 1.25
CLIMB = 0.75
DROP = 1.60
UP_FRACTION = 0.82
PLATFORM = 0.85


def is_snow(obj):
    low = obj.name.lower()
    return "snow" in low and "flake" not in low


def is_ladder(obj):
    return "ladder" in obj.name.lower()


def up_fraction(obj):
    """朝上的三角面积占全部面积的比例。"""
    obj.data.calc_loop_triangles()
    turn = obj.matrix_world.to_3x3()
    up = 0.0
    total = 0.0
    for polygon in obj.data.polygons:
        area = polygon.area
        if area <= 0.0:
            continue
        total += area
        normal = (turn @ polygon.normal).normalized()
        if abs(normal.z) >= 0.62:
            up += area
    return (up / total) if total > 0 else 0.0


def classify(objects):
    """拆成 地面 / 结构 / 雪 / 梯子。Terrain 一律算地面。"""
    ground, structure, snow, ladders = [], [], [], []
    for obj in objects:
        if is_ladder(obj):
            ladders.append(obj)
            continue
        if is_snow(obj):
            snow.append(obj)
            continue
        if obj.name == "Terrain" or up_fraction(obj) >= UP_FRACTION:
            ground.append(obj)
        else:
            structure.append(obj)
    return ground, structure, snow, ladders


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


def up_hits(tree, x, y, top=40.0, deepest=-8.0, limit=12):
    """从高空往下收集朝上的落点，返回从高到低的 z 列表。"""
    if tree is None:
        return []
    found = []
    z = top
    for _ in range(limit):
        remain = z - deepest
        if remain <= 0:
            break
        hit, normal, _, _ = tree.ray_cast(Vector((x, y, z)), Vector((0, 0, -1)), remain)
        if hit is None:
            break
        if normal.z >= 0.62:
            found.append(hit.z)
        z = hit.z - 0.02
    return found


def standing(tree, x, y, top=40.0, deepest=-8.0):
    """从高空往下，跳过明显高悬的屋面，落到脚下这一层。

    判据：某一层之上 2.4 米内再没有别的朝上面，就说明它是「露天的那一层」；
    屋顶下面还有房间，屋顶就不算，会继续往下落到地板。
    """
    hits = up_hits(tree, x, y, top, deepest)
    if not hits:
        return None
    ordered = sorted(hits, reverse=True)
    for z in ordered:
        if z < deepest:
            break
        above = [h for h in ordered if h > z + 0.02]
        if above and above[0] - z < 2.4:
            continue
        return z
    return ordered[-1]


def body_blocked(tree, x, y, floor, radius=BODY_RADIUS):
    """身体体积有没有撞上结构。中心 + 四方各探一次，薄墙也挡得住。"""
    if tree is None:
        return False
    span = BODY_HIGH - BODY_LOW
    probes = [(0.0, 0.0)]
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        probes.append((math.cos(angle) * radius, math.sin(angle) * radius))
    for dx, dy in probes:
        hit, _, _, _ = tree.ray_cast(Vector((x + dx, y + dy, floor + BODY_HIGH)), Vector((0, 0, -1)), span)
        if hit is not None:
            return True
    return False


def head_blocked(tree, x, y, floor):
    """头顶有没有横梁、拱顶之类的结构。"""
    if tree is None:
        return False
    hit, _, _, _ = tree.ray_cast(Vector((x, y, floor + HEAD_CLEAR)), Vector((0, 0, 1)), HEAD_SPAN)
    return hit is not None


def platform_above(flats, x, y, floor):
    """这块地面是不是高台（比周围地面高出 PLATFORM 以上）。"""
    if not flats:
        return False
    return any(z > floor + PLATFORM for z in flats)


def snow_top(tree, x, y, floor):
    if tree is None:
        return None
    hit, normal, _, _ = tree.ray_cast(Vector((x, y, floor + SNOW_LIFT)), Vector((0, 0, -1)), SNOW_LIFT)
    if hit is not None and normal.z > 0.4 and floor + 0.03 < hit.z <= floor + SNOW_LIFT:
        return hit.z
    return None


def ladder_top(tree, x, y, floor):
    if tree is None:
        return None
    hit, _, _, _ = tree.ray_cast(Vector((x, y, floor + 2.4)), Vector((0, 0, -1)), 2.4)
    if hit is not None and hit.z > floor - 0.05:
        return hit.z
    return None


def reachable(open_cells, start, columns, rows, climb=CLIMB, drop=DROP):
    """从起点扩散。爬升超过 climb 的台阶上不去，落差超过 drop 的也不下。"""
    seen = bytearray(columns * rows)
    if start is None or start < 0 or open_cells[start] is None:
        return seen
    seen[start] = 1
    stack = [start]
    while stack:
        index = stack.pop()
        here = open_cells[index]
        col, row = index % columns, index // columns
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nc, nr = col + dc, row + dr
            if nc < 0 or nr < 0 or nc >= columns or nr >= rows:
                continue
            nxt = nr * columns + nc
            if seen[nxt]:
                continue
            there = open_cells[nxt]
            if there is None:
                continue
            if there - here > climb or here - there > drop:
                continue
            seen[nxt] = 1
            stack.append(nxt)
    return seen
