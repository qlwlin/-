"""单个角色棚拍预览：正面与侧面各一张，用于核对软陶 Q 版造型。

几何按 Y 轴朝上构建、朝向 +Z，所以正面相机站在 +Z 一侧。
"""
import math
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent
NAME = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "santa"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.open_mainfile(filepath=str(ROOT / "tools" / "cast_source.blend"))
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1000
    scene.render.resolution_y = 1000
    world = bpy.data.worlds.new("studio")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.88, 0.86, 0.82, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 1.25

    for obj in list(bpy.data.objects):
        if obj.type in ("LIGHT", "CAMERA"):
            bpy.data.objects.remove(obj)

    def area(location, energy, size):
        data = bpy.data.lights.new("area", "AREA")
        data.energy = energy
        data.size = size
        obj = bpy.data.objects.new("area", data)
        obj.location = location
        direction = -obj.location.normalized()
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(obj)

    area((-2.4, 3.4, 3.0), 900, 3.2)
    area((2.6, 2.0, 2.4), 300, 4.0)
    area((0.5, 2.8, -3.0), 260, 3.0)

    # 只留下目标角色。
    keep = set()
    arm = bpy.data.objects.get(NAME)
    for obj in bpy.data.objects:
        if obj is arm or obj.name.startswith(NAME) or obj.name == "sunglasses":
            keep.add(obj.name)
        if arm and obj.parent is arm:
            keep.add(obj.name)
    for obj in bpy.data.objects:
        if obj.type in ("MESH", "ARMATURE", "EMPTY") and obj.name not in keep:
            obj.hide_render = True

    height = 1.6
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.name in keep:
            for vertex in obj.data.vertices:
                height = max(height, vertex.co.y) if obj.name.startswith(NAME) else height

    data = bpy.data.cameras.new("cam")
    data.type = "ORTHO"
    data.ortho_scale = height * 1.22
    cam = bpy.data.objects.new("cam", data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    focus = height * 0.5

    for label, position, rotation in (("front", (0, focus, 6), (0, 0, 0)),
                                      ("side", (6, focus, 0), (0, math.radians(90), 0))):
        cam.location = position
        cam.rotation_euler = rotation
        scene.render.filepath = str(ROOT / "tools" / ("cast_" + NAME + "_" + label + ".png"))
        bpy.ops.render.render(write_still=True)
    print("PREVIEW", NAME, round(height, 3), flush=True)


if __name__ == "__main__":
    main()
