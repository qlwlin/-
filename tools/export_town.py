"""Convert the supplied Blender scenes into local, navigable web assets."""

import argparse
from collections import defaultdict
import gzip
import json
import math
from pathlib import Path
import re
import shutil
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inside_walk as IW


FILES = {
    "town": "outside/town_square.blend",
    "flower": "inside/flower_shop_sample.blend",
    "bakery": "inside/bakery_sample.blend",
    "workshop": "inside/workshop_sample.blend",
    "library": "inside/library_refined.blend",
    "community": "inside/community_center.blend",
}

# The door points refer to meshes in the original outdoor scene. The offset
# points stand in front of the door on the exterior side of its threshold.
DOORS = {
    "flower": ("FS_door_mul", (1.35, 0), "花店"),
    "bakery": ("Bakery_doorx_leaf", (1.30, 0), "面包房"),
    "workshop": ("RowS_01_door_leaf", (0, 1.10), "手作坊"),
    "library": ("Library_doorleafx.001", (1.20, 0), "图书馆"),
    "community": ("Hall_Door", (1.35, 0), "社区中心"),
}
ROOMS = {
    "flower": ((-7.87, 4.90, -3.92, 6.92), (3.30, -3.24), 0.0, "Shop_Door_Glass"),
    "bakery": ((-5.30, 5.30, -4.32, 4.35), (3.6, -3.92), 0.0, "Shop_Door_Glass.001"),
    "workshop": ((-4.32, 4.32, -3.31, 3.30), (1.1, -2.78), 0.0, "Front_Door_Leaf.001"),
    "library": ((-5.78, 5.78, -4.27, 4.27), (2.40, -3.72), 0.0, "Front_Door_Leaf"),
    "community": ((-7.77, 7.77, -5.77, 5.76), (0, -4.93), 0.0, "Hall_Door_Leaf"),
}
UPPER = ("Loft_", "Nora_", "Stair_Hall_")
GEOMETRY = {"MESH", "CURVE", "FONT", "SURFACE"}
FLOORS = re.compile(
    r"^Terrain$|^Cobblestone_Plaza$|^Snow_Patches$|^Alley_S_(floor|base|step)|"
    r"^(UL_|Park|RingRoad|BakeryForecourt|FlowerShopWest).*?(slab|ground|floor|deck|step|pad|base)|"
    r"^BakeryGravel_base$|^TH_mound$|^TH_bank$|^Road_.*(floor|slab)|^RoadSurface", re.I
)
BUILDINGS = re.compile(r"^(?:Row[SNWE]_\d+|AlleyS_h\d+_\d+|Bakery|Flower|Library|Church|"
                       r"PostOffice|MovedHouse|Hall|ClockTower|Windmill)_(?:plinth|base)$", re.I)


def cli():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("maps", nargs="+", choices=FILES)
    arg.add_argument("--source", required=True, type=Path)
    arg.add_argument("--output", required=True, type=Path)
    arg.add_argument("--nav-only", action="store_true")
    arg.add_argument("--wood-library", type=Path, help="花店楼板使用的木材库 .blend")
    return arg.parse_args(sys.argv[sys.argv.index("--") + 1:])


def matrix(obj):
    # Cutaway objects may be excluded from the evaluated view layer.
    return obj.matrix_world if obj.visible_get() else obj.matrix_basis


def bounds(obj):
    corners = [matrix(obj) @ Vector(v) for v in obj.bound_box]
    return tuple(min(v[i] for v in corners) for i in range(3)), tuple(max(v[i] for v in corners) for i in range(3))


def center(obj):
    low, high = bounds(obj)
    return [(a + b) / 2 for a, b in zip(low, high)]


def rectangle(obj, padding=0):
    lo, hi = bounds(obj)
    return [lo[0] - padding, lo[1] - padding, hi[0] + padding, hi[1] + padding]


def inside(x, y, region):
    return region[0] <= x <= region[2] and region[1] <= y <= region[3]


def nav_grid(extent, step, height, obstacles):
    x0, x1, y0, y1 = extent
    columns, rows = math.floor((x1-x0)/step)+1, math.floor((y1-y0)/step)+1
    values = []
    for row in range(rows):
        y = y0 + row*step
        for col in range(columns):
            x = x0 + col*step
            h = None if any(inside(x, y, wall) for wall in obstacles) else height(x, y)
            values.append(-32768 if h is None else round(h*100))
    return {"origin":[x0,y0], "step":step, "columns":columns, "rows":rows, "height":values}


def socket_named(node, *names):
    for name in names:
        if name in node.inputs:
            return node.inputs[name]
    return None


def constant_color(socket):
    value = getattr(socket, "default_value", None)
    if value is None or isinstance(value, (int, float)):
        return None
    comps = tuple(float(channel) for channel in value)
    if len(comps) < 3:
        return None
    return comps[:4] if len(comps) >= 4 else comps + (1.0,)


def linked_color(socket, depth=0):
    """Color a glTF file can keep. None means an image texture is already in the chain."""
    if socket is None or depth > 12:
        return None
    if not socket.is_linked:
        return constant_color(socket)
    node = socket.links[0].from_node
    if node.type == "TEX_IMAGE":
        return None
    if node.type == "VALTORGB":
        return tuple(float(channel) for channel in node.color_ramp.evaluate(0.5))
    if node.type == "TEX_BRICK":
        return linked_color(socket_named(node, "Color1"), depth + 1)
    if node.type == "HUE_SAT":
        return linked_color(socket_named(node, "Color"), depth + 1)
    if node.type in {"MIX", "MIX_RGB"}:
        first = linked_color(socket_named(node, "A", "Color1"), depth + 1)
        second = linked_color(socket_named(node, "B", "Color2"), depth + 1)
        if first is None or second is None:
            return None
        factor = socket_named(node, "Factor", "Fac")
        if factor is not None and not factor.is_linked:
            raw = factor.default_value
            amount = float(raw[0] if hasattr(raw, "__len__") else raw)
            return tuple(a + (b - a) * amount for a, b in zip(first, second))
        # 噪波、砖缝这类细节铺在主体色上。主体色接在 Color2。
        return second
    if node.type == "RGB":
        return tuple(float(channel) for channel in node.outputs[0].default_value)
    for entry in node.inputs:
        if getattr(entry, "type", "") == "RGBA":
            found = linked_color(entry, depth + 1)
            if found is not None:
                return found
    return None


def textured_materials(objects):
    """材质里已经接了图片的，贴图要跟着导出，不能再压成纯色。"""
    found = set()
    for obj in objects:
        if obj.type != "MESH":
            continue
        for slot in obj.data.materials:
            if slot and slot.node_tree:
                if any(node.type == "TEX_IMAGE" and node.image for node in slot.node_tree.nodes):
                    found.add(slot.name)
    return found


def mapping_scale(material):
    """材质里「映射」节点的缩放，用来决定贴图在模型上铺多大。"""
    for node in material.node_tree.nodes:
        if node.type == "MAPPING":
            return tuple(float(v) for v in node.inputs["Scale"].default_value)
    return (1.0, 1.0, 1.0)


def uses_object_coordinates(material, image_node):
    """贴图坐标是不是从物体的空间取（而不是已有 UV）。"""
    if not image_node.inputs["Vector"].is_linked:
        return True
    node = image_node.inputs["Vector"].links[0].from_node
    seen = 0
    while node is not None and seen < 12:
        seen += 1
        if node.type == "TEX_COORD":
            return True
        if node.type == "UVMAP":
            return False
        vector = node.inputs.get("Vector")
        if vector is None or not vector.is_linked:
            return True
        node = vector.links[0].from_node
    return True


def ensure_uvs(objects):
    """glTF 只认 UV。带贴图的网格若没有 UV，就按材质的映射比例用物体坐标生成一套。

    原材质用「物体坐标 × 缩放」平铺贴图。这里按每个面的朝向选投影轴（正对上下用 XY、
    朝侧面用 ZY 或 XZ），竖直的墙和台阶才不会把贴图拉成条状。
    """
    textured = textured_materials(objects)
    done = 0
    for obj in objects:
        if obj.type != "MESH" or not obj.data.polygons:
            continue
        names = {slot.name for slot in obj.data.materials if slot and slot.name in textured}
        if not names:
            continue
        if obj.data.uv_layers:
            continue
        slots = [slot for slot in obj.data.materials if slot and slot.name in names]
        mesh = obj.data
        layer = mesh.uv_layers.new(name="UVMap")
        transform = obj.matrix_world
        normal_matrix = transform.to_3x3().inverted_safe().transposed()
        for polygon in mesh.polygons:
            index = polygon.material_index
            material = obj.data.materials[index] if index < len(obj.data.materials) else None
            scale = mapping_scale(material if material and material.name in textured else slots[0])
            normal = (normal_matrix @ polygon.normal).normalized()
            axis = max(range(3), key=lambda i: abs(normal[i]))
            for loop_index in polygon.loop_indices:
                co = transform @ mesh.vertices[mesh.loops[loop_index].vertex_index].co
                if axis == 1:
                    u, v = co.x, co.z
                elif axis == 0:
                    u, v = co.y, co.z
                else:
                    u, v = co.x, co.y
                layer.data[loop_index].uv = (u * scale[0], v * scale[1])
        done += 1
    print("UVS", len(textured), "textured materials,", done, "meshes given UVs", flush=True)


def paint_export_colors(objects):
    """glTF 带不走颜色渐变、砖墙和噪波。墙面收成它自己的颜色，带贴图的保留贴图，顶点色砖石保持花纹。"""
    textured = textured_materials(objects)
    materials = {slot for obj in objects if obj.type == "MESH" for slot in obj.data.materials if slot and slot.node_tree}
    painted = 0
    for material in materials:
        principled = next((node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
        if principled is None:
            continue
        base = principled.inputs["Base Color"]
        if "vcol" in material.name.lower():
            users = [obj for obj in objects if obj.type == "MESH"
                     and any(slot and slot.name == material.name for slot in obj.data.materials)]
            with_col = [obj for obj in users if obj.data.color_attributes.get("Col")]
            if with_col:
                sample = with_col[0].data.color_attributes["Col"].data
                take = min(len(sample), 2000) or 1
                mean = tuple(sum(sample[i].color[c] for i in range(take)) / take for c in range(3)) + (1.0,)
            else:
                mean = (1.0, 1.0, 1.0, 1.0)
            for obj in users:
                if obj.data.color_attributes.get("Col"):
                    continue
                layer = obj.data.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT")
                for entry in layer.data:
                    entry.color = mean
            # 已经接了贴图的（例如花岗岩铺地）保持原样：glTF 能同时带出贴图和顶点色。
            if material.name in textured:
                continue
            for link in list(base.links):
                material.node_tree.links.remove(link)
            node = material.node_tree.nodes.new("ShaderNodeVertexColor")
            node.layer_name = "Col"
            material.node_tree.links.new(node.outputs["Color"], base)
            painted += 1
            continue
        if not base.is_linked:
            continue
        # 贴图已经跟着导出，别再被压成单色。
        if material.name in textured:
            continue
        color = linked_color(base)
        if color is None:
            continue
        for link in list(base.links):
            material.node_tree.links.remove(link)
        base.default_value = color
        painted += 1
    # 还是默认灰、又确实是外墙的材质，补一笔暖色。
    palette = ((0.64, 0.52, 0.40, 1), (0.70, 0.58, 0.46, 1), (0.52, 0.40, 0.34, 1),
               (0.48, 0.55, 0.46, 1), (0.58, 0.42, 0.38, 1))
    wall_materials = set()
    for obj in objects:
        if obj.type != "MESH" or not re.search(r"body|wall|facade|plinth", obj.name, re.I):
            continue
        for slot in obj.data.materials:
            if slot:
                wall_materials.add(slot.name)
    filled = 0
    for material in materials:
        if material.name not in wall_materials:
            continue
        if re.search(r"snow|glass|glow|light|lace|paper|chalk|frost|white_paint|ice", material.name, re.I):
            continue
        principled = next((node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
        if principled is None or principled.inputs["Base Color"].is_linked:
            continue
        color = principled.inputs["Base Color"].default_value
        if max(color[:3]) - min(color[:3]) > 0.06 or max(color[:3]) < 0.78:
            continue
        principled.inputs["Base Color"].default_value = palette[filled % len(palette)]
        filled += 1
    print("PAINTED", painted, "filled", filled, flush=True)


def surface_tree(objects):
    points, faces = [], []
    for obj in objects:
        obj.data.calc_loop_triangles()
        offset = len(points)
        transform = matrix(obj)
        points.extend(transform @ v.co for v in obj.data.vertices)
        faces.extend(tuple(v+offset for v in tri.vertices) for tri in obj.data.loop_triangles)
    return BVHTree.FromPolygons(points, faces, all_triangles=True)


def outside_nav(scene):
    floors = [o for o in scene.objects if o.type == "MESH" and FLOORS.search(o.name)]
    colliders = [rectangle(o, .25) for o in scene.objects if o.type == "MESH" and BUILDINGS.fullmatch(o.name)]
    colliders.extend([
        [-37.48,-24.10,-31.46,-16.67],  # authored detailed flower shop frontage
        [-7.95,-6.67,-3.75,-2.77],      # large Christmas tree and its planters
        [-3.30,-2.10,3.30,4.40],       # carousel platform
        [3.93,1.02,7.27,3.60],         # central well
    ])
    for obj in scene.objects:
        if obj.name.startswith(("Pine_ParkTree_", "Pine_ParkBare_", "TH_trunks")):
            if obj.name == "TH_trunks":
                colliders.append([36.3,43.1,39.9,46.6])
                continue
            x,y,_=obj.matrix_world.translation
            colliders.append([x-.30,y-.30,x+.30,y+.30])
    surface = surface_tree(floors)
    def height(x, y):
        p, normal, _, _ = surface.ray_cast((x,y,24),(0,0,-1),45)
        if p is not None and abs(normal.z) > .47 and -4 < p.z < 7:
            return p.z
        return None
    return nav_grid((-46,47,-33,53), .48, height, colliders)


def lift_snow(scene, grid):
    """脚落在雪的上表面。房顶上的雪离路面太高，不会把人抬到屋顶。"""
    snow = [obj for obj in scene.objects
            if obj.type == "MESH" and "snow" in obj.name.lower() and "flake" not in obj.name.lower()
            and not obj.hide_render
            and not any(col.hide_render or col.name.startswith("09_") for col in obj.users_collection)]
    if not snow:
        return
    tree = surface_tree(snow)
    origin, step, columns = grid["origin"], grid["step"], grid["columns"]
    raised = 0
    highest = 0
    for index, stored in enumerate(grid["height"]):
        if stored == -32768:
            continue
        ground = stored / 100
        z = ground + 2.2
        remain = 2.2
        for _ in range(6):
            hit, normal, _, _ = tree.ray_cast((origin[0] + (index % columns) * step,
                                               origin[1] + (index // columns) * step, z), (0, 0, -1), remain)
            if hit is None:
                break
            if normal.z >= 0.45 and hit.z > ground + 0.025:
                grid["height"][index] = round(hit.z * 100)
                raised += 1
                highest = max(highest, hit.z - ground)
                break
            z = hit.z - 0.03
            remain = z - ground
            if remain <= 0:
                break
    print("SNOW", raised, "cells, tallest", round(highest, 2), "m", flush=True)


def inside_nav(scene, key):
    """室内行走网格：地板能走，家具、柜台、墙体一律挡人。

    用几何碰撞而不是只认 Collider 命名的对象，沙发、衣架、壁炉、展示柜
    只要实际挡路就会拦住人，不会因为模型没起对名字而漏掉。
    """
    extent, _, floor, _ = ROOMS[key]
    def height(x,y):
        if key == "flower" and x < -4.96 and y < -3.91:
            return None
        if key == "community" and y > 2.6 and -3.1 < x < 3.1:
            return .39
        return floor
    objects = [o for o in scene.objects if o.type == "MESH" and prepared(o, False)]
    primary = IW.build_nav(objects, extent, .19, height,
                           skip=("stair", "baluster", "railing", "rail", "carpet", "rug"))
    if key != "flower":
        return [primary]
    # 一楼网格沿真实踏面转弯上升，二楼只在有楼板的位置落脚。
    treads = [o for o in objects if o.name.startswith(("Stair_A_Tread_", "Stair_B_Tread_"))
              or o.name == "Stair_Landing"]
    assert len(treads) == 21
    steps = surface_tree(treads)
    for i in range(len(primary["height"])):
        x = primary["origin"][0] + i % primary["columns"] * primary["step"]
        y = primary["origin"][1] + i // primary["columns"] * primary["step"]
        hit = steps.ray_cast((x, y, 4), (0, 0, -1))[0]
        if hit is not None:
            primary["height"][i] = round(hit.z * 100)
    deck = surface_tree([o for o in objects if o.name.startswith(("Loft_Floor_", "Loft_Plank_"))])
    def upper_floor(x, y):
        hit = deck.ray_cast((x, y, 4), (0, 0, -1))[0]
        return hit.z if hit is not None else None
    upper = IW.build_nav(objects, (-4.86, 5.05, -4.08, 3.99), .18, upper_floor,
                         skip=("stair", "baluster", "railing", "rail", "carpet", "rug"))
    return [primary, upper]


def nearest(grid, xy):
    x0,y0=grid["origin"]
    step,cols=grid["step"],grid["columns"]
    candidates=((math.hypot(x0+(i%cols)*step-xy[0],y0+(i//cols)*step-xy[1]),i)
                for i,z in enumerate(grid["height"]) if z!=-32768)
    distance,i=min(candidates)
    if distance>3.8:
        raise RuntimeError(f"No navigation point for {xy} ({distance:.1f} m)")
    return [round(x0+(i%cols)*step,4),round(y0+(i//cols)*step,4)]


def connected(grid,start,goals):
    cols,rows,values=grid["columns"],grid["rows"],grid["height"]
    x0,y0=grid["origin"]
    step=grid["step"]
    def index(point):
        return round((point[1]-y0)/step)*cols+round((point[0]-x0)/step)
    seen={index(start)}
    stack=list(seen)
    while stack:
        i=stack.pop()
        for dx,dy in ((0,1),(0,-1),(1,0),(-1,0)):
            x,y=i%cols+dx,i//cols+dy
            j=y*cols+x
            if 0<=x<cols and 0<=y<rows and j not in seen and values[j]!=-32768 and abs(values[i]-values[j])<=52:
                seen.add(j)
                stack.append(j)
    return set(name for name,p in goals.items() if index(p) not in seen)


def info(scene,key):
    camera = scene.camera
    angle = camera.matrix_world.to_quaternion() @ Vector((0,0,1))
    if key=="town":
        grid=outside_nav(scene)
        spawn=nearest(grid,(36.3,40.15))
        portals={}
        for identifier,(mesh,offset,name) in DOORS.items():
            actual=center(scene.objects[mesh])
            front=nearest(grid,[actual[i]+offset[i] for i in range(2)])
            portals[identifier]={"name":name,"mesh":mesh,"door":actual,"position":front}
        unreachable=connected(grid,spawn,{k:v["position"] for k,v in portals.items()})
        if unreachable:
            raise RuntimeError(f"Town doors disconnected from the entrance: {sorted(unreachable)}")
        return {"source":FILES[key],"levels":[grid],"spawn":spawn,"portals":portals}
    _,draft,_,exit_name=ROOMS[key]
    levels=inside_nav(scene,key)
    door=scene.objects[exit_name]
    door_center=center(door)
    if abs(door_center[2]) < .1 or not inside(door_center[0],door_center[1],
                                             (ROOMS[key][0][0]-.3,ROOMS[key][0][2]-1,
                                              ROOMS[key][0][1]+.3,ROOMS[key][0][3]+.5)):
        door_center=[draft[0],ROOMS[key][0][2],1.05]
    spawn=nearest(levels[0],(door_center[0],max(ROOMS[key][0][2]+.55,door_center[1]+.58)))
    out={"source":FILES[key],"levels":levels,"spawn":spawn,
         "exit":{"door":door_center,"position":spawn,"mesh":exit_name},
         "view":[round(angle.x,4),round(angle.z,4),round(-angle.y,4)],
         "span":round(camera.data.ortho_scale,3)}
    if key=="flower":
        low=nearest(levels[0],(1.65,2.1))
        high=nearest(levels[1],(1.08,2.1))
        out["stairs"]=[low,high]
        out["loftSlabs"] = [[*rectangle(o), bounds(o)[0][2]] for o in scene.objects
                            if o.name.startswith("Loft_Floor_") and o.type == "MESH"]
    lamps=[o for o in scene.objects if o.type=="LIGHT" and o.data.type in {"POINT","AREA"}]
    out["lamps"]=[{"position":[o.location.x,o.location.y,o.location.z],
                   "color":list(o.data.color),"energy":float(o.data.energy)}
                  for o in sorted(lamps,key=lambda o:o.data.energy,reverse=True)[:7]]
    return out


def restore_textures(objects, directory):
    missing=set()
    materials={m for o in objects for m in o.data.materials if m and m.node_tree}
    for material in materials:
        for node in material.node_tree.nodes:
            if node.type!="TEX_IMAGE" or not node.image or node.image.packed_file:
                continue
            path=Path(bpy.path.abspath(node.image.filepath))
            available=directory / path.name
            if path.is_file() or available.is_file():
                if not path.is_file():
                    node.image.filepath=str(available)
                    node.image.reload()
                continue
            missing.add(path.name)
            for socket in node.outputs:
                for link in list(socket.links):
                    material.node_tree.links.remove(link)
            node.image=None
    return sorted(missing)


def prepared(obj, world):
    if obj.type not in GEOMETRY or obj.hide_render or "Collider" in obj.name:
        return False
    if world:
        return not any(c.hide_render or c.name.startswith("09_") for c in obj.users_collection)
    # Authored cutaway front panels stay out of the walkable interior view.
    return not any(c.hide_render or c.name.endswith("_11_CUTAWAY") or
                   c.name=="CC_state_final_performance" for c in obj.users_collection)


def simplify_links(objects):
    groups=defaultdict(list)
    for o in objects:
        if o.type=="MESH" and len(o.data.polygons)>6500:
            groups[o.data].append(o)
    for mesh, users in groups.items():
        poly=len(mesh.polygons)
        first=users[0]
        mod=first.modifiers.new("Browser surface simplification","DECIMATE")
        limit=1700 if len(users)>2 else 5300
        mod.ratio=min(.92,limit/poly)
        deps=bpy.context.evaluated_depsgraph_get()
        simplified=bpy.data.meshes.new_from_object(first.evaluated_get(deps),preserve_all_data_layers=True,depsgraph=deps)
        first.modifiers.remove(mod)
        for obj in users:
            obj.data=simplified
        print("SIMPLIFIED",mesh.name,poly,len(simplified.polygons),len(users),flush=True)


def layer(obj,key):
    if key == "flower":
        return "Upper" if obj.name.startswith(UPPER) else "Lower"
    return "Model"


def loft_wood(objects, library):
    # 材质库的橡木和胡桃木用程序纹理，glTF 不执行 Blender 节点。
    # 保留其粗糙度和木色，木纹使用原工程打包的地板图。
    with bpy.data.libraries.load(str(library), link=False) as (source, dest):
        dest.materials = ["TS_wood_oak", "TS_wood_walnut"]
    oak, walnut = dest.materials
    for mat, image in ((oak, "floor_1.jpg"), (walnut, "floor_3.jpg")):
        shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images[image]
        uv = mat.node_tree.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "UVMap"
        mat.node_tree.links.new(uv.outputs["UV"], tex.inputs["Vector"])
        mat.node_tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
    for obj in objects:
        if obj.name.startswith(("Loft_Plank_", "Loft_Floor_")):
            obj.data = obj.data.copy()
            obj.data.materials[0] = walnut if "Walnut" in obj.data.materials[0].name else oak
    ensure_uvs([o for o in objects if o.name.startswith(("Loft_Plank_", "Loft_Floor_"))])


def bake_static_scene(original, wanted, key):
    target=bpy.data.scenes.new(f"Web_{key}")
    collection=target.collection
    bpy.context.window.scene=original
    deps=bpy.context.evaluated_depsgraph_get()
    groups=defaultdict(list)
    for src in wanted:
        if src.type=="MESH" and not src.modifiers:
            data=src.data
        else:
            data=bpy.data.meshes.new_from_object(src.evaluated_get(deps),preserve_all_data_layers=True,depsgraph=deps)
        if not data or not data.polygons:
            continue
        category=layer(src,key)
        dest=bpy.data.objects.new(category+"_"+src.name,data)
        collection.objects.link(dest)
        dest.matrix_world=matrix(src).copy()
        if key=="town" and src.name.startswith(("FR_","Pine_Park","Carousel_")):
            continue
        # Spatial batches preserve culling and keep draw calls independent of source object count.
        point=center(src) if key=="town" else (0,0,0)
        tile=(math.floor(point[0]/16),math.floor(point[1]/16))
        groups[(category,tile)].append(dest)
    bpy.context.window.scene=target
    for (category,tile), objects in sorted(groups.items()):
        if len(objects)<2:
            continue
        # A mesh used as the join destination must not share data with a sibling.
        active=objects[0]
        if active.data.users>1:
            active.data=active.data.copy()
        bpy.context.view_layer.objects.active=active
        for obj in objects:
            obj.select_set(True)
        bpy.ops.object.join()
        active.name=f"{category}_{tile[0]}_{tile[1]}"
        active.select_set(False)
    return target


def web_glb(scene,path,use_instances):
    bpy.context.window.scene=scene
    temp=path.with_suffix("")
    state=bpy.ops.export_scene.gltf(filepath=str(temp),export_format="GLB",use_active_scene=True,
                                    export_animations=False,export_cameras=False,export_lights=False,
                                    export_gpu_instances=use_instances,export_apply=False)
    if "FINISHED" not in state:
        raise RuntimeError(f"GLB exporter failed for {scene.name}")
    with temp.open("rb") as raw, gzip.open(path,"wb",compresslevel=6) as packed:
        shutil.copyfileobj(raw,packed)
    temp.unlink()
    print("GLB",path.name,path.stat().st_size,flush=True)


def player(original,out):
    group=[o for o in original.objects if o.name.startswith("Santa_Performer_") and o.type=="MESH"]
    points=[o.matrix_basis @ Vector(v) for o in group for v in o.bound_box]
    origin=Vector(((min(v.x for v in points)+max(v.x for v in points))/2,
                   (min(v.y for v in points)+max(v.y for v in points))/2,min(v.z for v in points)))
    height=max(v.z for v in points)-origin.z
    new=bpy.data.scenes.new("Santa_player")
    for src in group:
        dest=bpy.data.objects.new(src.name,src.data)
        new.collection.objects.link(dest)
        transform=src.matrix_basis.copy()
        transform.translation-=origin
        dest.matrix_world=transform
    web_glb(new,out/"player.glb.gz",False)
    (out/"player.json").write_text(json.dumps({"asset":"player.glb","scale":1.54/height}),encoding="utf-8")


def export(key,args):
    path=args.source / FILES[key]
    bpy.ops.wm.open_mainfile(filepath=str(path),use_scripts=False,load_ui=False)
    original=next(scene for scene in bpy.data.scenes if scene.camera)
    bpy.context.window.scene=original
    bpy.context.view_layer.update()
    descriptor=info(original,key)
    if key == "town":
        lift_snow(original, descriptor["levels"][0])
    descriptor["asset"]=f"{key}.glb"
    manifest = args.output / f"{key}.json"
    if args.nav_only and manifest.exists():
        previous = json.loads(manifest.read_text(encoding="utf-8"))
        descriptor["missingTextures"] = previous.get("missingTextures", [])
    if not args.nav_only:
        world=key=="town"
        meshes=[o for o in original.objects if prepared(o,world)]
        if key == "flower" and args.wood_library:
            loft_wood(meshes, args.wood_library)
        descriptor["missingTextures"]=restore_textures(meshes,args.source/"textures")
        if world:
            ensure_uvs(meshes)
            paint_export_colors(meshes)
            simplify_links(meshes)
        if key=="community":
            player(original,args.output)
        target=bake_static_scene(original,meshes,key)
        web_glb(target,args.output/f"{key}.glb.gz",world)
    manifest.write_text(json.dumps(descriptor,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print("TOWN_READY",key,flush=True)


if __name__ == "__main__":
    args=cli()
    args.output.mkdir(parents=True,exist_ok=True)
    for key in args.maps:
        export(key,args)
