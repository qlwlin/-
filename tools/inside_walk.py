"""室内行走网格：地板能走，家具、柜台、墙、楼梯扶手一律挡人。

不依赖名字：对每个格子从地板往上 1.6 米、半径 0.18 米的范围打射线，
撞到任何网格（排除地板本身与门扇）就算过不去。这样室内的沙发、衣架、
柜台、壁炉都会挡人，也不会因为模型命名不同而漏判。
"""
import math

from mathutils import Vector
from mathutils.bvhtree import BVHTree

BODY_LOW = 0.28
BODY_HIGH = 1.62
BODY_RADIUS = 0.17
FLOOR_TOLERANCE = 0.06
DOOR_WORDS = ("door", "_leaf", "doorleaf", "door_glass")


def surface(objects):
    points, faces = [], []
    for obj in objects:
        obj.data.calc_loop_triangles()
        offset = len(points)
        transform = obj.matrix_world
        points.extend(transform @ v.co for v in obj.data.vertices)
        faces.extend(tuple(index + offset for index in tri.vertices) for tri in obj.data.loop_triangles)
    if not faces:
        return None, []
    owners = []
    for obj in objects:
        owners.extend([obj.name] * len(obj.data.loop_triangles))
    return BVHTree.FromPolygons(points, faces, all_triangles=True), owners


def is_door(name):
    low = name.lower()
    return any(word in low for word in DOOR_WORDS)


def build_nav(objects, extent, step, floor, extra_height=None, skip=()):
    """用几何碰撞生成一层行走网格。

    objects 是这个房间里所有可见网格；地板用 floor 给出的高度，
    其余网格当障碍。
    """
    # Discard pass-through meshes before casting; a door or rug must not mask
    # a cabinet or wall behind it by consuming the first hit.
    tree, _ = surface([obj for obj in objects if not is_door(obj.name)
                       and not any(word in obj.name for word in skip)])
    x0, x1, y0, y1 = extent
    columns = math.floor((x1 - x0) / step) + 1
    rows = math.floor((y1 - y0) / step) + 1
    values = []
    probes = [(0.0, 0.0)]
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        probes.append((math.cos(angle) * BODY_RADIUS, math.sin(angle) * BODY_RADIUS))

    for row in range(rows):
        y = y0 + row * step
        for col in range(columns):
            x = x0 + col * step
            level = floor(x, y) if callable(floor) else floor
            if level is None:
                values.append(-32768)
                continue
            if extra_height is not None:
                lifted = extra_height(x, y, level)
                if lifted is not None:
                    level = lifted
            blocked = False
            if tree is not None:
                # 地板那一层以下的网格（楼梯下方、地面装饰）不算障碍。
                low = level + BODY_LOW
                span = BODY_HIGH - BODY_LOW
                for dx, dy in probes:
                    hit, _, _, _ = tree.ray_cast(Vector((x + dx, y + dy, level + BODY_HIGH)),
                                                    Vector((0, 0, -1)), span)
                    if hit is None:
                        continue
                    blocked = True
                    break
                if not blocked:
                    blocked = any(tree.find_nearest((x, y, level + h), BODY_RADIUS)[0] is not None
                                  for h in (.46, .76, 1.06, 1.36))
            values.append(-32768 if blocked else round(level * 100))
    return {"origin": [x0, y0], "step": step, "columns": columns, "rows": rows, "height": values}
