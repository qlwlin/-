"""Blender CLI: sample sagittal limb directions, independent of FBX bone rolls.

Pass the folder containing Walking_21.fbx (Male Standard Walk), Running_8.fbx
(Running Forward Quickly), Jump.fbx (Jumping In Place), in that order by name.
Source catalogue: Linzhan/Mixamo-Animations-Characters, metadata.csv.
Only the reduced motion measurements are used by the character builder.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

source = Path(sys.argv[sys.argv.index("--")+1])
motions = {}
for clip, filename in (("walk","Walking_21"),("run","Running_8"),("jump","Jump")):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    bpy.ops.import_scene.fbx(filepath=str(source/(filename+".fbx")))
    arm = next(o for o in scene.objects if o.type=="ARMATURE")
    bones = {b.name.split(":")[-1]:b for b in arm.pose.bones}
    start,end = map(round,arm.animation_data.action.frame_range)
    def at(name):
        return arm.matrix_world @ bones[name].head
    scene.frame_set(start)
    up=Vector((0,0,1))
    forward=sum((at(s+"ToeBase")-at(s+"Foot") for s in ("Left","Right")),Vector())
    forward.z=0
    forward.normalize()
    frames=[]
    for frame in range(start,end+1):
        scene.frame_set(frame)
        data=[]
        for side in ("Left","Right"):
            for a,b in (("UpLeg","Leg"),("Leg","Foot"),("Foot","ToeBase"),("Arm","ForeArm"),("ForeArm","Hand")):
                d=at(side+b)-at(side+a)
                angle=math.atan2(d.dot(forward),-d.dot(up))
                data.append(round(math.degrees(angle),2))
        frames.append(data)
    motions[clip]=frames
    print("CAPTURE",clip,len(frames),frames[0],frames[len(frames)//2],flush=True)
path=Path(__file__).with_name("locomotion_samples.json")
path.write_text(json.dumps(motions,separators=(",",":")),encoding="ascii")
