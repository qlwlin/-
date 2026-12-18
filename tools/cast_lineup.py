"""从游戏实际加载的 GLB 渲染双排角色图，不使用 Blender 源场景。"""
import gzip
import json
import math
import struct
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector, Quaternion

ROOT = Path(__file__).resolve().parent.parent
world = ROOT / "web" / "world"
cast = json.loads((world / "characters.json").read_text(encoding="utf-8"))["cast"]
bpy.ops.wm.read_factory_settings(use_empty=True)
with tempfile.TemporaryDirectory() as stage:
    asset = Path(stage) / "cast.glb"
    raw = gzip.decompress((world / "characters.glb.gz").read_bytes())
    asset.write_bytes(raw)
    nodes = json.loads(raw[20:20+struct.unpack_from("<I",raw,12)[0]])["nodes"]
    bpy.ops.import_scene.gltf(filepath=str(asset))

scene = bpy.context.scene
hair_sheet = "--" in sys.argv and "hair" in sys.argv[sys.argv.index("--")+1:]
wardrobe_sheet = "--" in sys.argv and "wardrobe" in sys.argv[sys.argv.index("--")+1:]
residents = [cid for cid in cast if cid != "santa"]
for i, (cid, info) in enumerate(cast.items()):
    rig = bpy.data.objects[cid]
    assert rig.type == "ARMATURE" and rig.animation_data, cid
    assert {t.name for t in rig.animation_data.nla_tracks} >= {
        cid + "_" + clip for clip in ("idle", "walk", "run", "talk")}, cid
    rig.animation_data_clear()
    for bone in rig.pose.bones:
        bone.matrix_basis.identity()
    rig.location.x += (i % 5 - 2) * 1.16
    rig.location.z += 0.02 if i < 5 else -2.0
    rig.rotation_euler.z += .10 if i % 2 == 0 else -.10
    if wardrobe_sheet:
        rig.scale /= info["height"]
        rig.location = ((i%5-2)*.67,0,(.5-i//5)*1.07-.5)
    if hair_sheet:
        if cid == "santa":
            for child in rig.children_recursive:
                child.hide_render = True
            continue
        j = residents.index(cid)
        # Normalise head sizes on the review sheet, not in the game.
        rig.scale /= info["height"]
        rig.location = ((j%3-1)*.81,0,(1-j//3)*1.09-.5)
        rig.rotation_euler.z = .12

shades = bpy.data.objects.get("sunglasses")
if shades:
    for child in shades.children_recursive:
        child.hide_render = True
# Blender reparents skinned glasses meshes to their rig on import.
for idx in next(n for n in nodes if n.get("name")=="sunglasses").get("children",[]):
    child = bpy.data.objects.get(nodes[idx]["name"])
    if child:
        child.hide_render = True

def point(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()

def lamp(pos, power, size):
    data = bpy.data.lights.new("棚灯", "AREA")
    data.energy, data.shape, data.size = power, "DISK", size
    obj = bpy.data.objects.new("棚灯", data)
    scene.collection.objects.link(obj)
    obj.location = pos
    point(obj, (0, 0, 0))

lamp((-3, -4, 5), 440, 5)
lamp((4, -4, 1), 250, 4)
lamp((0, 2, 4), 400, 4)
scene.world = bpy.data.worlds.new("背景")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.22, .26, .25, 1)
cam = bpy.data.cameras.new("群像")
cam.type, cam.ortho_scale = "ORTHO", 5.85
obj = bpy.data.objects.new("群像", cam)
scene.collection.objects.link(obj)
obj.location = (0, -10, .18)
point(obj, (0, 0, -.06))
scene.camera = obj
scene.render.engine = "CYCLES"
scene.cycles.samples = 5
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1500, 1060
scene.render.resolution_percentage = 100
scene.render.filepath = str(ROOT / "展示图" / "角色群像.png")
if hair_sheet:
    cam.ortho_scale = 3.32
    scene.render.resolution_x, scene.render.resolution_y = 1200, 1500
    obj.location = (0,-10,.035)
    point(obj,(0,0,.035))
    base = {cid:bpy.data.objects[cid].matrix_local.to_quaternion() for cid in residents}
    for label, angle in [("正面",.12),("背侧",math.radians(145))]:
        for cid in residents:
            rig = bpy.data.objects[cid]
            rig.rotation_mode = "QUATERNION"
            rig.rotation_quaternion = Quaternion((0,0,1),angle) @ base[cid]
        scene.render.filepath = str(ROOT / "展示图" / ("九位配角_发型"+label+".png"))
        bpy.ops.render.render(write_still=True)
elif wardrobe_sheet:
    cam.ortho_scale = 3.50
    scene.render.resolution_x,scene.render.resolution_y = 2400,1540
    obj.location = (0,-10,.005)
    point(obj,(0,0,.005))
    scene.render.filepath = str(ROOT / "展示图" / "十位角色_冬装细节.png")
    bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(write_still=True)
