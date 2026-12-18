"""Build the clay reindeer and its joint rig, then export four glTF animation clips."""
import gzip
from math import cos, sin, tau
from pathlib import Path
import sys
import tempfile

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_clay_cast import paint, cream, gold, ink, PALETTE

red = PALETTE["santa"][1]
fur, mane, horn, pine = "#bd7851", "#864833", "#71422d", "#306253"
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30


def joint(name, pos, parent=None):
    obj = bpy.data.objects.new(name, None)
    scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = pos
    obj.empty_display_size = .05
    return obj


def oval(parent, name, pos, radii, color, tilt=0):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10)
    obj = bpy.context.object
    obj.name = name
    obj.parent = parent
    obj.location = pos
    obj.scale = radii
    obj.rotation_euler.y = tilt
    obj.data.materials.append(paint(color))
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj


def link(parent, name, start, end, radius, color):
    a, b = Vector(start), Vector(end)
    obj = oval(parent, name, (a+b)/2, (radius, radius, (b-a).length/2+radius*.65), color)
    obj.rotation_euler = (b-a).to_track_quat("Z", "Y").to_euler()


body = joint("Withers", (0, 0, .82))
oval(body, "Chestnut", (0, 0, 0), (.345, .78, .36), fur)
oval(body, "Belly", (0, 0, -.17), (.315, .63, .215), cream)
oval(body, "Ruff", (0, -.525, .13), (.32, .33, .445), cream)
oval(body, "Neck", (0, -.555, .32), (.275, .29, .4), fur)
oval(body, "Blanket", (0, .08, .186), (.375, .42, .194), pine)
oval(body, "Piping", (0, .08, .242), (.352, .4, .155), gold)
oval(body, "Saddle", (0, .08, .278), (.34, .39, .15), mane)
joint("Seat", (0, .08, .427), body)
tail = joint("Tail", (0, .685, .08), body)
oval(tail, "Flag", (0, .097, .065), (.102, .168, .105), cream).rotation_euler.x = .49
oval(body, "Scarf", (0, -.565, .393), (.315, .33, .115), red)
oval(body, "Bell", (0, -.89, .312), (.087, .08, .09), gold)
oval(body, "Bell_slot", (0, -.964, .284), (.038, .009, .013), horn)
head = joint("Brow", (0, -.63, .55), body)
oval(head, "Head", (0, -.08, .175), (.382, .366, .367), fur)
oval(head, "Muzzle", (0, -.39, .08), (.274, .19, .168), cream)
oval(head, "Nose", (0, -.55, .146), (.118, .092, .093), "#bf3832")
oval(head, "Glint", (-.04, -.632, .183), (.023, .009, .014), "#ffe3cf")
legs = []
for side in (-1, 1):
    def mirror(x, y, z):
        return (side*x, y, z)
    oval(head, "Ear", mirror(.39, -.02, .37), (.19, .072, .095), fur, -.47*side)
    oval(head, "Ear_pad", mirror(.417, -.08, .38), (.12, .025, .052), "#e9a186", -.47*side)
    oval(head, "Eye", mirror(.203, -.375, .218), (.042, .038, .058), ink)
    oval(head, "Spark", mirror(.195, -.407, .239), (.012, .01, .013), cream)
    oval(head, "Blush", mirror(.267, -.325, .136), (.061, .029, .03), "#e99478")
    for x, z in ((.06,.39), (.135,.367), (.1,.435)):
        oval(head, "Star", mirror(x,-.08-(.366**2-x*x-(z-.175)**2)**.5,z),
             (.022,.012,.024), cream)
    for branch in ([(.17,.41),(.23,.632),(.39,.756),(.466,.948)],
                   [(.26,.66),(.16,.77),(.155,.867)], [(.39,.756),(.566,.8),(.63,.88)]):
        for a, b in zip(branch, branch[1:]):
            start, end = [mirror(x, .015, z) for x,z in (a,b)]
            link(head, "Antler", start, end, .049, horn)
            oval(head, "Velvet", end, (.048,)*3, horn)
    for y, z in [(.504,.148),(.59,.057),(.505,.012),(-.42,.07)]:
        x = .345 * (1-(y/.78)**2-(z/.36)**2)**.5
        oval(body, "Dapple", mirror(x,y,z), (.019,.043,.036), cream)
    for j in range(3):
        oval(body, "Stitch", mirror(.366,.08+(j-1)*.092,.187), (.01,.027,.026), gold)
    for front in (-1, 1):
        thigh = joint("Shoulder_%d_%d" % (front,side), mirror(.193,front*.445,-.01), body)
        knee = joint("Knee_%d_%d" % (front,side), (0,0,-.38), thigh)
        oval(thigh, "Haunch", (0,0,-.157), (.14,.157,.283), fur)
        oval(knee, "Shin", (0,0,-.124), (.096,.1,.242), mane)
        oval(knee, "Sock", (0,0,-.255), (.099,.105,.084), cream)
        oval(knee, "Hoof", (0,-.028,-.35), (.108,.138,.08), ink)
        legs.append((thigh, knee, side, front))

# Weld the rigid pieces per pivot. Keep the named saddle socket for the rider.
for pivot in [o for o in scene.objects if o.type == "EMPTY"]:
    parts = [o for o in pivot.children if o.type == "MESH"]
    if len(parts) < 2:
        continue
    bpy.ops.object.select_all(action="DESELECT")
    for part in parts:
        part.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()


def animate(name, frames, stride):
    for frame in range(frames+1):
        phase = tau*frame/frames
        pet = name == "nuzzle"
        body.location.z = .82 + (.012*sin(phase) if not stride else stride*.12*sin(phase)**2)
        head.rotation_euler.x = (.31 if pet else .04)*sin(phase) + (.20 if pet else 0)
        head.rotation_euler.z = (.22 if pet else .055)*sin(phase)
        tail.rotation_euler.z = (.68 if pet else .28)*sin(phase*2)
        for thigh, knee, side, front in legs:
            beat = phase + (0 if front*side > 0 else tau/2)
            thigh.rotation_euler.x = stride*sin(beat)
            knee.rotation_euler.x = stride*.88*max(0,cos(beat))
            for part in (thigh, knee):
                part.keyframe_insert("rotation_euler", frame=frame+1)
        body.keyframe_insert("location", frame=frame+1)
        for part in (tail,head):
            part.keyframe_insert("rotation_euler", frame=frame+1)
    for obj in scene.objects:
        data = obj.animation_data
        if data and data.action:
            action = data.action
            action.name = name + "_" + obj.name
            data.action = None
            track = data.nla_tracks.new()
            track.name = name
            track.strips.new(name, 1, action)
            track.mute = name != "amble"


for clip in [("rest",90,0), ("amble",42,.32), ("nuzzle",51,0), ("ride",16,.72)]:
    animate(*clip)
scene.frame_end = 42
scene.frame_set(1)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/"tools/reindeer.blend"))
with tempfile.TemporaryDirectory() as temp:
    glb = Path(temp)/"reindeer.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb), export_animation_mode="NLA_TRACKS",
                              export_optimize_animation_size=False)
    (ROOT/"web/world/reindeer.glb.gz").write_bytes(gzip.compress(glb.read_bytes()))
