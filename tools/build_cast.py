"""软陶 Q 版角色：在 Blender 里搭素体、服装、骨架与动作，导出 characters.glb.gz。

骨架沿用 Mixamo 命名（mixamorig:*），所以之后可以整只上传 Mixamo 重新绑动作。
角色朝向 +Z，脚底在 y=0，单位米。

    python -E tools/blender_cli.py tools/build_cast.py
    python -E tools/blender_cli.py tools/preview_cast.py -- santa
"""
import json
import math
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector, Quaternion

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "world"

MATS = {}


def srgb(hex_color):
    raw = hex_color.lstrip("#")
    out = []
    for index in range(0, 6, 2):
        channel = int(raw[index:index + 2], 16) / 255
        out.append(channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4)
    return tuple(out)


def material(hex_color, rough=0.94, alpha=1.0):
    key = (hex_color, round(rough, 2), round(alpha, 2))
    if key in MATS:
        return MATS[key]
    mat = bpy.data.materials.new("clay_" + hex_color.lstrip("#"))
    mat.use_nodes = True
    node = mat.node_tree.nodes["Principled BSDF"]
    red, green, blue = srgb(hex_color)
    node.inputs["Base Color"].default_value = (red, green, blue, 1)
    node.inputs["Roughness"].default_value = rough
    node.inputs["Metallic"].default_value = 0.0
    for name in ("Specular IOR Level", "Specular"):
        if name in node.inputs:
            node.inputs[name].default_value = 0.16
    if alpha < 0.999:
        node.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
    MATS[key] = mat
    return mat


def smooth(obj):
    for polygon in obj.data.polygons:
        polygon.use_smooth = True


def apply(obj):
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def finish(obj, name, color, bone, rough=0.94, alpha=1.0, smooth_shade=True):
    obj.name = name
    obj.data.materials.clear()
    obj.data.materials.append(material(color, rough, alpha))
    apply(obj)
    if smooth_shade:
        smooth(obj)
    obj["bind"] = bone
    return obj


def sphere(name, center, radii, color, bone, seg=24, ring=14, rot=(0, 0, 0), rough=0.94):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=ring, radius=1.0, location=center)
    obj = bpy.context.object
    obj.scale = radii
    obj.rotation_euler = rot
    return finish(obj, name, color, bone, rough)


def capsule(name, a, b, r0, r1, color, bone, sides=18, caps=True, rough=0.94):
    start, end = Vector(a), Vector(b)
    axis = end - start
    length = axis.length
    bpy.ops.mesh.primitive_cylinder_add(vertices=sides, radius=1.0, depth=1.0, location=(start + end) / 2)
    obj = bpy.context.object
    obj.scale = ((r0 + r1) / 2, (r0 + r1) / 2, length)
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(axis.normalized())
    obj.name = name
    obj.data.materials.clear()
    obj.data.materials.append(material(color, rough))
    apply(obj)
    smooth(obj)
    obj["bind"] = bone
    extra = []
    if caps:
        extra.append(sphere(name + "_a", start, (r0, r0, r0), color, bone, 16, 10, rough=rough))
        extra.append(sphere(name + "_b", end, (r1, r1, r1), color, bone, 16, 10, rough=rough))
    return [obj] + extra


def rbox(name, center, size, color, bone, bevel=0.012, rot=(0, 0, 0), rough=0.94, seg=2):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    obj = bpy.context.object
    obj.scale = size
    obj.rotation_euler = rot
    obj.name = name
    obj.data.materials.clear()
    obj.data.materials.append(material(color, rough))
    apply(obj)
    if bevel > 0:
        mod = obj.modifiers.new("soft", "BEVEL")
        mod.width = bevel
        mod.segments = seg
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
    smooth(obj)
    obj["bind"] = bone
    return obj


def lathe(name, profile, color, bone, sides=18, sx=1.0, sz=1.0, rough=0.94):
    """profile: [(y, radius)] 从下到上；做成圆润的旋转体。"""
    verts, faces = [], []
    for y, radius in profile:
        for index in range(sides):
            angle = math.tau * index / sides
            verts.append((math.cos(angle) * radius * sx, y, math.sin(angle) * radius * sz))
    rings = len(profile)
    for ring in range(rings - 1):
        for index in range(sides):
            nxt = (index + 1) % sides
            a = ring * sides + index
            b = ring * sides + nxt
            c = (ring + 1) * sides + nxt
            d = (ring + 1) * sides + index
            faces.append((d, c, b, a))
    faces.append(tuple(range(sides)))
    top = (rings - 1) * sides
    faces.append(tuple(top + index for index in reversed(range(sides))))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj["bind"] = bone
    obj.data.materials.append(material(color, rough))
    smooth(obj)
    return obj


def arc(name, center, radius, tube, color, bone, a0, a1, steps=14, sides=6, rough=0.94, plane="xy"):
    verts, faces = [], []
    for step in range(steps + 1):
        angle = a0 + (a1 - a0) * step / steps
        if plane == "xy":
            origin = Vector((center[0] + math.cos(angle) * radius, center[1] + math.sin(angle) * radius, center[2]))
            radial = Vector((math.cos(angle), math.sin(angle), 0))
            normal = Vector((0, 0, 1))
        else:
            origin = Vector((center[0] + math.cos(angle) * radius, center[1], center[2] + math.sin(angle) * radius))
            radial = Vector((math.cos(angle), 0, math.sin(angle)))
            normal = Vector((0, 1, 0))
        for index in range(sides):
            around = math.tau * index / sides
            offset = radial * (math.cos(around) * tube) + normal * (math.sin(around) * tube)
            verts.append(origin + offset)
    for step in range(steps):
        for index in range(sides):
            nxt = (index + 1) % sides
            a = step * sides + index
            b = step * sides + nxt
            c = (step + 1) * sides + nxt
            d = (step + 1) * sides + index
            faces.append((a, b, c, d))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj["bind"] = bone
    obj.data.materials.append(material(color, rough))
    smooth(obj)
    return obj


def torus(name, center, major, minor, color, bone, rot=(math.pi / 2, 0, 0), rough=0.94, minor_seg=6, major_seg=16):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor, major_segments=major_seg,
                                     minor_segments=minor_seg, location=center, rotation=rot)
    obj = bpy.context.object
    return finish(obj, name, color, bone, rough)


class Cast:
    def __init__(self, cid, height):
        self.id = cid
        self.H = height
        self.parts = []
        self.rigid = {}

    def add(self, item, bone=None):
        items = item if isinstance(item, list) else [item]
        for obj in items:
            self.parts.append(obj)
            if bone:
                self.rigid[obj.name] = bone
        return item


def head_metrics(H):
    r = 0.225 * H
    return r, H - r


def bones_for(H):
    def p(x, y, z=0.0):
        return (x * H, y * H, z * H)
    bones = {
        "Hips": (p(0, 0.17), p(0, 0.25)),
        "Spine": (p(0, 0.25), p(0, 0.35)),
        "Spine1": (p(0, 0.35), p(0, 0.45)),
        "Spine2": (p(0, 0.45), p(0, 0.55)),
        "Neck": (p(0, 0.55), p(0, 0.62)),
        "Head": (p(0, 0.62), p(0, 0.98)),
        "HeadTop_End": (p(0, 0.98), p(0, 1.06)),
    }
    for side, sign in (("Left", 1), ("Right", -1)):
        bones[side + "Shoulder"] = (p(sign * 0.02, 0.52), p(sign * 0.145, 0.52))
        bones[side + "Arm"] = (p(sign * 0.145, 0.52), p(sign * 0.175, 0.39))
        bones[side + "ForeArm"] = (p(sign * 0.175, 0.39), p(sign * 0.19, 0.28))
        bones[side + "Hand"] = (p(sign * 0.19, 0.28), p(sign * 0.196, 0.222))
        bones[side + "UpLeg"] = (p(sign * 0.065, 0.17), p(sign * 0.068, 0.10))
        bones[side + "Leg"] = (p(sign * 0.068, 0.10), p(sign * 0.07, 0.035))
        bones[side + "Foot"] = (p(sign * 0.07, 0.035), p(sign * 0.07, 0.02, 0.055))
        bones[side + "ToeBase"] = (p(sign * 0.07, 0.02, 0.055), p(sign * 0.07, 0.02, 0.10))
    order = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "HeadTop_End"]
    for side in ("Left", "Right"):
        order += [side + "Shoulder", side + "Arm", side + "ForeArm", side + "Hand",
                  side + "UpLeg", side + "Leg", side + "Foot", side + "ToeBase"]
    return [(name, bones[name]) for name in order]


PARENT = {
    "Spine": "Hips", "Spine1": "Spine", "Spine2": "Spine1", "Neck": "Spine2", "Head": "Neck",
    "HeadTop_End": "Head",
}
for _side in ("Left", "Right"):
    PARENT[_side + "Shoulder"] = "Spine2"
    PARENT[_side + "Arm"] = _side + "Shoulder"
    PARENT[_side + "ForeArm"] = _side + "Arm"
    PARENT[_side + "Hand"] = _side + "ForeArm"
    PARENT[_side + "UpLeg"] = "Hips"
    PARENT[_side + "Leg"] = _side + "UpLeg"
    PARENT[_side + "Foot"] = _side + "Leg"
    PARENT[_side + "ToeBase"] = _side + "Foot"


def build_rig(cid, H):
    data = bpy.data.armatures.new(cid + "_rig")
    arm = bpy.data.objects.new(cid, data)
    bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    made = {}
    landmarks=dict(bones_for(H))
    parents=PARENT.copy()
    if cid=="santa":
        from santa_atelier import anatomy
        for name,(parent,a,b) in anatomy().items():
            landmarks[name]=(Vector(a)*H,Vector(b)*H)
            if parent:
                parents[name]=parent
    else:
        from resident_atelier import digits, fit
        landmarks={name:(Vector(fit(Vector(a)/H))*H,Vector(fit(Vector(b)/H))*H)
                   for name,(a,b) in landmarks.items()}
        for side,s in (("Left",1),("Right",-1)):
            for digit,pts in digits(s):
                parent=side+"Hand"
                for i,(a,b) in enumerate(zip(pts,pts[1:])):
                    name=side+digit+str(i+1)
                    landmarks[name]=(Vector(fit(a))*H,Vector(fit(b))*H)
                    parents[name]=parent
                    parent=name
    for name, (head, tail) in landmarks.items():
        bone = data.edit_bones.new("mixamorig:" + name)
        bone.head = head
        bone.tail = tail
        bone.use_deform = name != "HeadTop_End"
        made[name] = bone
    for name, parent in parents.items():
        made[name].parent = made[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    for bone in arm.pose.bones:
        bone.rotation_mode = "XYZ"
    return arm


def skin(cast, arm):
    """按分件绑定：每个零件整块跟随一根骨头，关节用圆球遮缝。"""
    body_parts = [obj for obj in cast.parts if not obj.get("shades")]
    shades = [obj for obj in cast.parts if obj.get("shades")]
    for obj in body_parts + shades:
        bone = cast.rigid.get(obj.name, obj.get("bind", "Spine1"))
        if not bone.startswith("mixamorig:"):
            bone = "mixamorig:" + bone
        group = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
        group.add(range(len(obj.data.vertices)), 1.0, "REPLACE")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in body_parts:
        obj.select_set(True)
    body = body_parts[0]
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    body.name = cast.id + "_body"
    body.data.name = cast.id + "_mesh"
    body.parent = arm
    body.matrix_parent_inverse.identity()
    body.modifiers.new("Armature", "ARMATURE").object = arm
    if shades:
        group = bpy.data.objects.new("sunglasses", None)
        group.empty_display_size = 0.05
        bpy.context.collection.objects.link(group)
        group.parent = arm
        group.matrix_parent_inverse.identity()
        for obj in shades:
            obj.parent = group
            obj.matrix_parent_inverse.identity()
            obj.modifiers.new("Armature", "ARMATURE").object = arm
    return body


# ---------------- 动作 ----------------

def ease(t):
    return 0.5 - 0.5 * math.cos(math.tau * t)


def clip_idle(t):
    sway = math.sin(math.tau * t)
    return {
        "Spine1": (1.6 * sway, 0, 0),
        "Spine2": (0.8 * sway, 0, 0),
        "Neck": (-0.9 * sway, 0, 0),
        "Head": (-0.9 * sway, 0.9 * math.sin(math.tau * t + 0.7), 0),
        "LeftArm": (2.4 * sway, 0, -2.0),
        "RightArm": (-2.4 * sway, 0, 2.0),
        "LeftForeArm": (3.0 + 1.4 * sway, 0, 0),
        "RightForeArm": (3.0 - 1.4 * sway, 0, 0),
    }


def clip_walk(t):
    swing = math.sin(math.tau * t)
    lift = math.cos(math.tau * t * 2)
    knee_l = -22 * max(0.0, -swing) - 6
    knee_r = -22 * max(0.0, swing) - 6
    return {
        "Hips": (0, 0, 2.0 * swing),
        "Spine": (2.0, 0, -1.6 * swing),
        "Spine1": (1.2, 0, -1.0 * swing),
        "Head": (-2.0, 0, 1.2 * swing),
        "LeftUpLeg": (26 * swing, 0, 0),
        "RightUpLeg": (-26 * swing, 0, 0),
        "LeftLeg": (knee_l, 0, 0),
        "RightLeg": (knee_r, 0, 0),
        "LeftFoot": (-8 * swing, 0, 0),
        "RightFoot": (8 * swing, 0, 0),
        "LeftArm": (-24 * swing, 0, -4),
        "RightArm": (24 * swing, 0, 4),
        "LeftForeArm": (10 + 6 * max(0, swing), 0, 0),
        "RightForeArm": (10 + 6 * max(0, -swing), 0, 0),
        "Hips_lift": (0, 0.006 * lift, 0),
    }


def clip_run(t):
    swing = math.sin(math.tau * t)
    lift = math.cos(math.tau * t * 2)
    return {
        "Hips": (4, 0, 3.0 * swing),
        "Spine": (5.0, 0, -2.4 * swing),
        "Spine1": (3.0, 0, -1.6 * swing),
        "Head": (-7.0, 0, 1.8 * swing),
        "LeftUpLeg": (44 * swing, 0, 0),
        "RightUpLeg": (-44 * swing, 0, 0),
        "LeftLeg": (-40 * max(0.0, -swing) - 12, 0, 0),
        "RightLeg": (-40 * max(0.0, swing) - 12, 0, 0),
        "LeftFoot": (-14 * swing, 0, 0),
        "RightFoot": (14 * swing, 0, 0),
        "LeftArm": (-46 * swing, 0, -8),
        "RightArm": (46 * swing, 0, 8),
        "LeftForeArm": (34, 0, 0),
        "RightForeArm": (34, 0, 0),
        "Hips_lift": (0, 0.018 * lift, 0),
    }


def clip_talk(t):
    nod = math.sin(math.tau * t)
    beat = math.sin(math.tau * t * 2)
    return {
        "Spine1": (1.2 * nod, 0, 0),
        "Head": (-3.0 - 2.2 * nod, 2.4 * beat, 1.4 * nod),
        "RightArm": (2.0 + 16 * max(0.0, beat) * 0.5, 0, 10),
        "RightForeArm": (26 + 10 * beat, 0, 0),
        "LeftArm": (1.4 * nod, 0, -3),
    }


MOTION=json.loads(Path(__file__).with_name("locomotion_samples.json").read_text("ascii"))
CLIPS = (("idle", clip_idle, 48), ("walk", clip_walk, 30), ("run", clip_run, 18),
         ("talk", clip_talk, 48), ("jump", lambda t:{}, 52))


def retarget(arm,name,t):
    """Convert global sagittal angles to rest-relative rotations on each unique bone roll."""
    frames=MOTION[name]
    u=t*(len(frames)-1)
    i=int(u)
    angles=[a+(b-a)*(u-i) for a,b in zip(frames[i],frames[min(i+1,len(frames)-1)])]
    offsets={}
    feet=[]
    for n,side in enumerate(("Left","Right")):
        prev=0
        ankle=arm.data.bones["mixamorig:"+side+"UpLeg"].head_local.y
        for j,(joint,child) in enumerate((("UpLeg","Leg"),("Leg","Foot"),("Foot","ToeBase"),("Arm","ForeArm"),("ForeArm","Hand"))):
            b=arm.data.bones["mixamorig:"+side+joint]
            d=arm.data.bones["mixamorig:"+side+child].head_local-b.head_local
            rest=math.atan2(d.z,-d.y)
            target=math.radians(angles[n*5+j])
            if j==2:target=rest+target-math.radians(61)  # planted foot pitch in the reference rig
            if name=="jump" and j==0:target=min(target,math.radians(85))
            delta=rest-target
            axis=b.matrix_local.to_quaternion().inverted() @ Vector((1,0,0))
            offsets[side+joint]=Quaternion(axis,delta-(prev if j not in (0,3) else 0)).to_euler()
            prev=delta
            if j<2:ankle-=math.hypot(d.y,d.z)*math.cos(target)
            if j==2:
                # Rotate the shoe contact points as well as the ankle.
                h=b.head_local.y
                feet.append(ankle-h*math.cos(delta)+min(.45*h*math.sin(delta),-1.5*h*math.sin(delta)))
    airborne=name=="jump" and .32<t<.60
    weight=1 if not airborne else max(0,1-min((t-.32)/.055,(.60-t)/.055))
    return offsets,-min(feet)*weight


def curves_of(action):
    """Blender 5 的分层动作把曲线放在 slot 里，旧版直接挂在 action 上。"""
    if hasattr(action, "fcurves"):
        return action.fcurves
    found = []
    for layer in action.layers:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                found.extend(bag.fcurves)
    return found


def make_actions(cid, arm):
    arm.animation_data_create()
    scene = bpy.context.scene
    for name, builder, length in CLIPS:
        action = bpy.data.actions.new(cid + "_" + name)
        arm.animation_data.action = action
        for frame in range(0, length + 1, 2):
            t = frame / length if name=="jump" else (frame % length) / length
            pose = builder(t)
            motion,root=retarget(arm,name,t) if name in MOTION else ({},0)
            if motion:
                # Keep the axial reference in character space, independent of torso sway.
                pose={k:v for k,v in pose.items() if k not in motion and k not in ("Hips","Spine","Spine1")}
                pose["Hips_lift"]=(0,root,0)
                pose.update({k:tuple(map(math.degrees,v)) for k,v in motion.items()})
            if arm.pose.bones.get("mixamorig:LeftIndex1"):
                for side,phase in (("Left",0),("Right",.5)):
                    for digit in ("Index","Middle","Ring","Pinky","Thumb"):
                        for joint in range(1,4 if digit=="Thumb" else 3):
                            pose[side+digit+str(joint)]=(3+2*math.sin(math.tau*(t+phase)),0,0)
            bpy.context.scene.frame_set(frame + 1)
            for bone_name, value in pose.items():
                if bone_name == "Hips_lift":
                    bone = arm.pose.bones.get("mixamorig:Hips")
                    if bone:
                        bone.location = (0, 0, 0)
                        bone.location.y = value[1]
                        bone.keyframe_insert("location", frame=frame + 1)
                    continue
                bone = arm.pose.bones.get("mixamorig:" + bone_name)
                if not bone:
                    continue
                bone.rotation_euler = tuple(math.radians(v) for v in value)
                bone.keyframe_insert("rotation_euler", frame=frame + 1)
        for curve in curves_of(action):
            for key in curve.keyframe_points:
                key.interpolation = "BEZIER"
        arm.animation_data.action = None
        track = arm.animation_data.nla_tracks.new()
        track.name = cid + "_" + name
        strip = track.strips.new(cid + "_" + name, 1, action)
        strip.name = cid + "_" + name
    scene.frame_set(1)


# ---------------- 造型 ----------------

def body_base(c, skin, top, pants, shoe, hair, sleeve=None):
    H = c.H
    r, cy = head_metrics(H)
    sleeve = sleeve or top
    for side, sign in (("Left", 1), ("Right", -1)):
        c.add(capsule("thigh" + side, (sign * 0.065 * H, 0.175 * H, 0), (sign * 0.068 * H, 0.10 * H, 0),
                      0.048 * H, 0.044 * H, pants, side + "UpLeg"))
        c.add(capsule("shin" + side, (sign * 0.068 * H, 0.10 * H, 0), (sign * 0.07 * H, 0.04 * H, 0),
                      0.044 * H, 0.040 * H, pants, side + "Leg"))
        c.add(sphere("shoe" + side, (sign * 0.07 * H, 0.028 * H, 0.022 * H),
                     (0.048 * H, 0.032 * H, 0.066 * H), shoe, side + "Foot"))
        c.add(sphere("shoulder" + side, (sign * 0.145 * H, 0.515 * H, 0),
                     (0.052 * H, 0.052 * H, 0.052 * H), sleeve, side + "Arm"))
        c.add(capsule("upper" + side, (sign * 0.15 * H, 0.50 * H, 0), (sign * 0.176 * H, 0.395 * H, 0),
                      0.045 * H, 0.040 * H, sleeve, side + "Arm"))
        c.add(sphere("elbow" + side, (sign * 0.176 * H, 0.395 * H, 0), (0.040 * H,) * 3, sleeve, side + "Arm"))
        c.add(capsule("lower" + side, (sign * 0.178 * H, 0.385 * H, 0), (sign * 0.19 * H, 0.285 * H, 0),
                      0.039 * H, 0.036 * H, sleeve, side + "ForeArm"))
        c.add(sphere("hand" + side, (sign * 0.193 * H, 0.248 * H, 0.004 * H),
                     (0.042 * H, 0.044 * H, 0.040 * H), skin, side + "Hand"))
    c.add(lathe("torso", [(0.17 * H, 0.11 * H), (0.24 * H, 0.145 * H), (0.34 * H, 0.152 * H),
                          (0.44 * H, 0.148 * H), (0.52 * H, 0.132 * H), (0.565 * H, 0.10 * H)],
                top, "Spine1", sides=20, sz=0.88))
    c.add(capsule("neck", (0, 0.55 * H, 0), (0, 0.615 * H, 0), 0.052 * H, 0.05 * H, skin, "Neck"))
    c.add(sphere("head", (0, cy, 0), (r, r, r * 0.98), skin, "Head", 32, 20))
    for side, sign in (("Left", 1), ("Right", -1)):
        c.add(sphere("ear" + side, (sign * r * 0.94, cy - 0.01 * H, -0.01 * H),
                     (0.035 * H, 0.045 * H, 0.038 * H), skin, "Head", 14, 10))
    return r, cy


def face_features(c, r, cy, ink="#2a2422", mouth="#8c4a44", brows=True, smile=True, blush=None, closed=False):
    H = c.H
    eye_y = cy + r * 0.06
    for side, sign in (("Left", 1), ("Right", -1)):
        if closed:
            c.add(arc("eye" + side, (sign * r * 0.34, eye_y, r * 0.90), r * 0.09, r * 0.016, ink, "Head",
                      math.radians(200), math.radians(340), steps=8, sides=5))
        else:
            c.add(sphere("eye" + side, (sign * r * 0.34, eye_y, r * 0.923),
                         (r * 0.068, r * 0.084, r * 0.040), ink, "Head", 16, 10, rough=0.34))
            c.add(sphere("glint" + side, ((sign * 0.34 - 0.018) * r, eye_y + 0.027 * r, r * 0.957),
                         (r * 0.020, r * 0.021, r * 0.009), "#fff3df", "Head", 10, 6))
        if brows:
            c.add(rbox("brow" + side, (sign * r * 0.34, cy + r * 0.28, r * 0.89),
                       (r * 0.15, r * 0.022, r * 0.02), ink, "Head", bevel=r * 0.008,
                       rot=(0, sign * math.radians(-9), 0)))
        if blush:
            c.add(sphere("blush" + side, (sign * r * 0.56, cy - r * 0.16, r * 0.794),
                         (r * 0.105, r * 0.052, r * 0.020), blush, "Head", 16, 8,
                         rot=(0, sign * 0.58, 0)))
    nose = {"santa": (0.20, 0.145, "#dfa08a"), "hank": (0.16, 0.12, "#cf967b")}.get(
        c.id, (0.115, 0.093, "#e8b298"))
    c.add(sphere("nose", (0, cy - r * 0.105, r * 0.973), (r * nose[0], r * nose[1], r * nose[1]),
                 nose[2], "Head", 18, 10))
    if smile:
        c.add(arc("mouth", (0, cy - r * 0.30, r * 0.914), r * 0.11, r * 0.018, mouth, "Head",
                  math.radians(205), math.radians(335), steps=10, sides=5))
    else:
        c.add(sphere("mouth", (0, cy - r * 0.33, r * 0.926), (r * 0.067, r * 0.053, r * 0.022), mouth, "Head", 12, 8))


def curved_panel(name, sections, spread, thickness, color, bone, rough=0.94, steps=9):
    """贴合身体的弧形布片：sections 是 [(y, radiusX, radiusZ)]，从下往上。"""
    verts, faces = [], []
    rows = len(sections)
    for y, rx, rz in sections:
        for index in range(steps + 1):
            angle = -spread + 2 * spread * index / steps
            verts.append((math.sin(angle) * rx, y, math.cos(angle) * rz))
    for row in range(rows - 1):
        for index in range(steps):
            a = row * (steps + 1) + index
            b = a + 1
            c = a + steps + 2
            d = a + steps + 1
            faces.append((a, b, c, d))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj["bind"] = bone
    obj.data.materials.append(material(color, rough))
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    solid = obj.modifiers.new("solid", "SOLIDIFY")
    solid.thickness = thickness
    solid.offset = 0.0
    bpy.ops.object.modifier_apply(modifier=solid.name)
    smooth(obj)
    return obj


def hair_cap(c, color, r, cy, phi1=1.35, scale=1.06, lift=0.0, nape=1.15):
    """发帽：从头顶盖到后颈，正面在额头处留出脸。"""
    cx, cyy, cz = 0.0, cy + lift, -0.006 * c.H
    rx, ry, rz = r * scale, r * scale * 1.02, r * scale * 0.99
    rows, cols = 13, 30
    verts, faces = [], []
    for row in range(rows + 1):
        phi = phi1 * row / rows
        for col in range(cols):
            theta = math.tau * col / cols
            verts.append((cx + math.sin(phi) * math.cos(theta) * rx,
                          cyy + math.cos(phi) * ry,
                          cz + math.sin(phi) * math.sin(theta) * rz))
    forehead = -0.30
    for row in range(rows):
        phi0 = phi1 * row / rows
        phi1r = phi1 * (row + 1) / rows
        for col in range(cols):
            nxt = (col + 1) % cols
            # 用四个角的平均位置判断这一小片是不是在脸那侧、额头以下。
            corners = [(row, col), (row, nxt), (row + 1, nxt), (row + 1, col)]
            heights = [math.cos(phi1 * rr / rows) for rr, _ in corners]
            front = [math.sin(phi1 * rr / rows) * math.sin(math.tau * cc / cols) for rr, cc in corners]
            if sum(heights) / 4 < forehead and sum(front) / 4 > 0.18:
                continue
            if phi1r > nape and sum(front) / 4 > -0.25:
                continue
            a = row * cols + col
            b = row * cols + nxt
            d = (row + 1) * cols + nxt
            e = (row + 1) * cols + col
            faces.append((a, b, d, e))
    mesh = bpy.data.meshes.new("hair")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new("hair", mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material(color))
    obj["bind"] = "Head"
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    solid = obj.modifiers.new("solid", "SOLIDIFY")
    solid.thickness = 0.018 * c.H
    solid.offset = 0.0
    bpy.ops.object.modifier_apply(modifier=solid.name)
    smooth(obj)
    c.add(obj)
    return obj


def toque(c, color, r, cy):
    """厨师帽要压在发帽外面，所以半径从头发外缘起算。"""
    c.add(lathe("toque", [(cy + r * 0.52, r * 0.94), (cy + r * 0.92, r * 0.86),
                          (cy + r * 1.16, r * 0.74), (cy + r * 1.26, r * 0.46)], color, "Head", sides=22))
    c.add(sphere("toquepuff", (0, cy + r * 1.30, 0), (r * 0.34, r * 0.22, r * 0.34), color, "Head", 16, 12))


def santa_beard(c, r, cy, fur):
    c.add(sphere("beard", (0, cy - r * 0.52, r * 0.30), (r * 0.78, r * 0.62, r * 0.66), fur, "Head", 24, 16))
    c.add(sphere("beardtip", (0, cy - r * 0.92, r * 0.26), (r * 0.46, r * 0.36, r * 0.42), fur, "Head", 18, 12))
    for side, sign in (("Left", 1), ("Right", -1)):
        c.add(sphere("mustache" + side, (sign * r * 0.24, cy - r * 0.30, r * 0.86),
                     (r * 0.26, r * 0.13, r * 0.13), fur, "Head", 14, 10))
        c.add(sphere("brow" + side, (sign * r * 0.34, cy + r * 0.26, r * 0.86),
                     (r * 0.17, r * 0.06, r * 0.05), fur, "Head", 12, 8))


def sunglasses(c, r, cy):
    """墨镜挂在一根小骨头上，游戏里按需切换可见。"""
    bone = "Head"
    made = []
    for side, sign in (("Left", 1), ("Right", -1)):
        made.append(torus("ring" + side, (sign * r * 0.32, cy + r * 0.07, r * 0.93),
                          r * 0.20, r * 0.028, "#1b1d21", bone, rot=(0, 0, 0), rough=0.45))
        made.append(sphere("lens" + side, (sign * r * 0.32, cy + r * 0.07, r * 0.977),
                           (r * 0.175, r * 0.175, r * 0.03), "#16181c", bone, 16, 10))
    made.append(rbox("bridge", (0, cy + r * 0.14, r * 0.93), (r * 0.28, r * 0.03, r * 0.03),
                     "#1b1d21", bone, bevel=r * 0.01))
    for obj in made:
        obj["bind"] = bone
        obj["shades"] = 1
    c.add(made)
    return made


def build_santa(H=1.67):
    c = Cast("santa", H)
    skin, red, fur = "#f0c2a4", "#9d3034", "#f5f0e4"
    boot, belt, brass = "#2a2320", "#332a25", "#d8b46a"
    r, cy = body_base(c, skin, fur, fur, boot, fur, sleeve=red)
    c.parts[0].name = "santa_thighLeft"
    c.add(lathe("coat", [(0.17 * H, 0.115 * H), (0.22 * H, 0.16 * H), (0.30 * H, 0.168 * H),
                         (0.40 * H, 0.16 * H), (0.50 * H, 0.142 * H), (0.555 * H, 0.104 * H)],
                red, "Spine1", sides=20, sz=0.90))
    c.add(lathe("hem", [(0.185 * H, 0.122 * H), (0.235 * H, 0.168 * H)], fur, "Spine1", sides=20, sz=0.92))
    c.add(lathe("belt", [(0.30 * H, 0.172 * H), (0.345 * H, 0.172 * H)], belt, "Spine1", sides=20, sz=0.93))
    c.add(rbox("buckle", (0, 0.322 * H, 0.155 * H), (0.045 * H, 0.032 * H, 0.012 * H), brass, "Spine1",
               bevel=0.006 * H, rough=0.6))
    c.add(sphere("collar", (0, 0.545 * H, 0), (0.135 * H, 0.035 * H, 0.115 * H), fur, "Spine2", 20, 12))
    for side, sign in (("Left", 1), ("Right", -1)):
        c.add(sphere("cuff" + side, (sign * 0.19 * H, 0.275 * H, 0), (0.042 * H, 0.03 * H, 0.042 * H),
                     fur, side + "ForeArm"))
    for index, y in enumerate((0.47, 0.40)):
        c.add(sphere("button" + str(index), (0, y * H, 0.138 * H), (0.012 * H, 0.012 * H, 0.008 * H),
                     fur, "Spine1", 10, 8))
    face_features(c, r, cy, mouth="#7a3a34", brows=False)
    santa_beard(c, r, cy, fur)
    c.add(lathe("hat", [(cy + r * 0.70, r * 0.95), (cy + r * 1.02, r * 0.72), (cy + r * 1.30, r * 0.24)],
                red, "Head", sides=20))
    c.add(sphere("brim", (0, cy + r * 0.72, 0), (r * 0.99, r * 0.20, r * 0.95), fur, "Head", 22, 12))
    c.add(sphere("pompom", (0.02 * H, cy + r * 1.34, 0), (r * 0.18, r * 0.18, r * 0.18), fur, "Head", 14, 10))
    shades = sunglasses(c, r, cy)
    for obj in shades:
        obj.name = obj.name
    c.shades = shades
    return c


def build_nora(H=1.215):
    c = Cast("nora", H)
    skin, hair, knit, skirt = "#f3d0b6", "#6b4228", "#6e8f72", "#7a3e48"
    r, cy = body_base(c, skin, knit, "#c4a574", "#4a342c", hair)
    c.add(lathe("skirt", [(0.185 * H, 0.125 * H), (0.22 * H, 0.145 * H), (0.30 * H, 0.128 * H)],
                skirt, "Hips", sides=18))
    c.add(lathe("jumper", [(0.28 * H, 0.13 * H), (0.40 * H, 0.15 * H), (0.50 * H, 0.138 * H),
                           (0.555 * H, 0.10 * H)], knit, "Spine1", sides=18, sz=0.90))
    face_features(c, r, cy, blush="#e79a90")
    hair_cap(c, hair, r, cy, 1.28)
    c.add(sphere("bangs", (0.02 * H, cy + r * 0.78, r * 0.62), (r * 0.62, r * 0.22, r * 0.30), hair, "Head"))
    for side, sign in (("Left", 1), ("Right", -1)):
        c.add(sphere("puff" + side, (sign * r * 0.92, cy - r * 0.12, -r * 0.34),
                     (r * 0.30, r * 0.34, r * 0.28), hair, "Head", 16, 12))
    c.add(sphere("tail", (0.05 * H, cy - r * 0.95, -r * 0.68), (r * 0.26, r * 0.52, r * 0.24), hair, "Head"))
    c.add(rbox("book", (0.02 * H, 0.255 * H, 0.035 * H), (0.075 * H, 0.02 * H, 0.052 * H),
               "#6b4228", "RightHand", bevel=0.006 * H, rot=(-0.25, 0.15, 0)))
    c.add(rbox("page", (0.02 * H, 0.258 * H, 0.038 * H), (0.068 * H, 0.016 * H, 0.046 * H),
               "#f7f1e2", "RightHand", bevel=0.004 * H, rot=(-0.25, 0.15, 0)))
    return c


def build_finn(H=1.498):
    c = Cast("finn", H)
    skin, hair, wool, apron = "#e6c0a4", "#5c4034", "#3f5c49", "#f6f1e4"
    r, cy = body_base(c, skin, wool, "#4a4038", "#3a302c", hair)
    c.add(lathe("sweater", [(0.24 * H, 0.135 * H), (0.34 * H, 0.153 * H), (0.46 * H, 0.145 * H),
                            (0.555 * H, 0.104 * H)], wool, "Spine1", sides=18, sz=0.90))
    c.add(curved_panel("apron", [(0.28 * H, 0.132 * H, 0.118 * H), (0.40 * H, 0.148 * H, 0.132 * H),
                                 (0.50 * H, 0.142 * H, 0.126 * H), (0.545 * H, 0.116 * H, 0.104 * H)],
                       0.78, 0.012 * H, apron, "Spine1"))
    for side, sign in (("Left", 1), ("Right", -1)):
        c.add(rbox("strap" + side, (sign * 0.045 * H, 0.535 * H, 0.085 * H),
                   (0.016 * H, 0.06 * H, 0.010 * H), apron, "Spine2", bevel=0.005 * H,
                   rot=(0, sign * math.radians(-10), 0)))
    c.add(rbox("pocket", (0.03 * H, 0.315 * H, 0.142 * H), (0.036 * H, 0.028 * H, 0.008 * H),
               "#e7dfd2", "Spine1", bevel=0.004 * H))
    face_features(c, r, cy, blush="#e0a494")
    hair_cap(c, hair, r, cy, 1.22)
    c.add(sphere("fringe", (0.01 * H, cy + r * 0.80, r * 0.58), (r * 0.58, r * 0.20, r * 0.26), hair, "Head"))
    stem = (0.02 * H, 0.255 * H, 0.05 * H)
    c.add(capsule("stem", stem, (stem[0], stem[1] + 0.05 * H, stem[2]), 0.006 * H, 0.006 * H,
                  "#3f6b45", "RightHand", sides=8))
    c.add(sphere("bloom", (stem[0], stem[1] + 0.062 * H, stem[2]), (0.022 * H,) * 3, "#d98aa8", "RightHand", 12, 8))
    c.add(sphere("leaf", (stem[0] + 0.018 * H, stem[1] + 0.028 * H, stem[2]),
                 (0.020 * H, 0.007 * H, 0.010 * H), "#3f6b45", "RightHand", 10, 8))
    return c


def build_rose(H=1.406):
    c = Cast("rose", H)
    skin, hair, dress, apron = "#f0c4b0", "#8a4030", "#8e3a48", "#f7f1e6"
    r, cy = body_base(c, skin, dress, "#c9a882", "#5c3a34", hair, sleeve=dress)
    c.add(lathe("dress", [(0.185 * H, 0.135 * H), (0.24 * H, 0.155 * H), (0.34 * H, 0.145 * H),
                          (0.47 * H, 0.14 * H), (0.555 * H, 0.102 * H)], dress, "Spine1", sides=20, sz=0.92))
    c.add(curved_panel("apron", [(0.30 * H, 0.128 * H, 0.116 * H), (0.40 * H, 0.138 * H, 0.124 * H),
                                 (0.48 * H, 0.13 * H, 0.118 * H)], 0.72, 0.011 * H, apron, "Spine1"))
    c.add(sphere("collar", (0, 0.55 * H, 0.03 * H), (0.09 * H, 0.025 * H, 0.07 * H), "#f3e2c4", "Spine2"))
    face_features(c, r, cy, blush="#e39b8c")
    hair_cap(c, hair, r, cy, 1.30)
    c.add(sphere("bun", (0, cy - r * 0.95, -r * 0.70), (r * 0.34, r * 0.30, r * 0.30), hair, "Head", 16, 12))
    c.add(sphere("fringe", (0, cy + r * 0.76, r * 0.60), (r * 0.60, r * 0.22, r * 0.26), hair, "Head"))
    hand = (0.02 * H, 0.26 * H, 0.06 * H)
    for index, (dx, dy, color) in enumerate(((-0.02, 0.0, "#d98aa8"), (0.022, 0.012, "#e7c15a"),
                                             (0.0, 0.03, "#f4f0e8"))):
        base = (hand[0] + dx * H, hand[1] + dy * H, hand[2])
        c.add(capsule("stem" + str(index), base, (base[0], base[1] + 0.045 * H, base[2]),
                      0.005 * H, 0.005 * H, "#3f6b45", "RightHand", sides=6))
        c.add(sphere("bloom" + str(index), (base[0], base[1] + 0.055 * H, base[2]),
                     (0.019 * H,) * 3, color, "RightHand", 12, 8))
    return c


def build_hank(H=1.61):
    c = Cast("hank", H)
    skin, hair, shirt, apron, toque_col = "#e4b898", "#8a6844", "#b8895c", "#f4f0e8", "#fbf8f0"
    r, cy = body_base(c, skin, shirt, "#4a4038", "#2e2824", hair)
    c.add(lathe("shirt", [(0.22 * H, 0.14 * H), (0.34 * H, 0.158 * H), (0.46 * H, 0.148 * H),
                          (0.555 * H, 0.106 * H)], shirt, "Spine1", sides=18, sz=0.92))
    c.add(curved_panel("apron", [(0.26 * H, 0.146 * H, 0.13 * H), (0.38 * H, 0.156 * H, 0.14 * H),
                                 (0.48 * H, 0.148 * H, 0.133 * H), (0.545 * H, 0.112 * H, 0.10 * H)],
                       0.82, 0.013 * H, apron, "Spine1"))
    c.add(rbox("pocket", (-0.026 * H, 0.345 * H, 0.142 * H), (0.034 * H, 0.028 * H, 0.007 * H),
               "#e7dfd2", "Spine1", bevel=0.004 * H))
    face_features(c, r, cy, mouth="#7a3a34", brows=False)
    c.add(sphere("mustache", (0, cy - r * 0.30, r * 0.86), (r * 0.40, r * 0.12, r * 0.14), hair, "Head", 20, 12))
    c.add(sphere("mustachetip" + "L", (-r * 0.40, cy - r * 0.24, r * 0.80),
                 (r * 0.16, r * 0.10, r * 0.10), hair, "Head", 12, 8))
    c.add(sphere("mustachetipR", (r * 0.40, cy - r * 0.24, r * 0.80),
                 (r * 0.16, r * 0.10, r * 0.10), hair, "Head", 12, 8))
    hair_cap(c, hair, r, cy, 1.30)
    toque(c, toque_col, r, cy)
    c.add(capsule("pin", (0.055 * H, 0.30 * H, 0.10 * H), (0.10 * H, 0.285 * H, 0.12 * H),
                  0.016 * H, 0.016 * H, "#d8c4a4", "RightHand", sides=10))
    for side, sign in (("Left", 1), ("Right", -1)):
        c.add(sphere("pinend" + side, (sign * 0.024 * H + 0.078 * H, 0.292 * H, 0.11 * H),
                     (0.018 * H,) * 3, "#a67c52", "RightHand", 10, 8))
    return c


def build_ada(H=1.435):
    c = Cast("ada", H)
    skin, hair, cardigan, skirt = "#e8c8b0", "#8a8078", "#6d7f92", "#5c4a3e"
    r, cy = body_base(c, skin, cardigan, skirt, "#3e342e", hair)
    c.add(lathe("skirt", [(0.175 * H, 0.125 * H), (0.24 * H, 0.138 * H), (0.32 * H, 0.128 * H)],
                skirt, "Hips", sides=18))
    c.add(lathe("cardigan", [(0.30 * H, 0.132 * H), (0.42 * H, 0.148 * H), (0.50 * H, 0.14 * H),
                             (0.555 * H, 0.102 * H)], cardigan, "Spine1", sides=18, sz=0.90))
    c.add(rbox("blouse", (0, 0.42 * H, 0.108 * H), (0.032 * H, 0.115 * H, 0.01 * H), "#f2ece0", "Spine1",
               bevel=0.006 * H))
    face_features(c, r, cy, blush="#dfa294")
    hair_cap(c, hair, r, cy, 1.34)
    c.add(sphere("bun", (0, cy - r * 0.92, -r * 0.66), (r * 0.30, r * 0.26, r * 0.26), hair, "Head", 16, 12))
    for side, sign in (("Left", 1), ("Right", -1)):
        c.add(torus("ring" + side, (sign * r * 0.33, cy + r * 0.07, r * 0.982),
                    r * 0.185, r * 0.020, "#3b3128", "Head", rot=(0, 0, 0), rough=0.5))
    c.add(rbox("bridge", (0, cy + r * 0.13, r * 0.982), (r * 0.33, r * 0.022, r * 0.022),
               "#3b3128", "Head", bevel=r * 0.008))
    for index, (dx, dy) in enumerate(((-0.02, 0.0), (0.02, 0.012))):
        c.add(rbox("book" + str(index), (dx * H, (0.245 + dy) * H, 0.06 * H),
                   (0.055 * H, 0.016 * H, 0.075 * H), "#6a3a3a" if index else "#3f5a68", "LeftHand",
                   bevel=0.005 * H, rot=(0.1, 0, index * 0.2)))
    return c


def build_gwen(H=1.415):
    c = Cast("gwen", H)
    skin, hair, blouse, apron = "#efcbb4", "#3a2e2a", "#f3ece2", "#7a4450"
    r, cy = body_base(c, skin, blouse, "#5c463c", "#3a302c", hair)
    c.add(lathe("blouse", [(0.24 * H, 0.132 * H), (0.36 * H, 0.148 * H), (0.47 * H, 0.14 * H),
                           (0.555 * H, 0.102 * H)], blouse, "Spine1", sides=18, sz=0.90))
    c.add(curved_panel("apron", [(0.30 * H, 0.135 * H, 0.122 * H), (0.40 * H, 0.147 * H, 0.132 * H),
                                 (0.48 * H, 0.142 * H, 0.128 * H), (0.545 * H, 0.112 * H, 0.10 * H)],
                       0.80, 0.012 * H, apron, "Spine1"))
    c.add(rbox("strap", (0, 0.525 * H, 0.072 * H), (0.020 * H, 0.075 * H, 0.009 * H), apron, "Spine2",
               bevel=0.004 * H))
    face_features(c, r, cy, blush="#e4a08f")
    hair_cap(c, hair, r, cy, 1.42)
    c.add(sphere("bangs", (0, cy + r * 0.72, r * 0.62), (r * 0.58, r * 0.26, r * 0.28), hair, "Head"))
    spool = (0.02 * H, 0.255 * H, 0.045 * H)
    c.add(capsule("spool", (spool[0], spool[1] - 0.016 * H, spool[2]), (spool[0], spool[1] + 0.016 * H, spool[2]),
                  0.016 * H, 0.016 * H, "#e6d3a8", "RightHand", sides=12))
    c.add(capsule("thread", (spool[0], spool[1] - 0.010 * H, spool[2]), (spool[0], spool[1] + 0.010 * H, spool[2]),
                  0.022 * H, 0.022 * H, "#8e3e4c", "RightHand", sides=12, caps=False))
    return c


def build_pip(H=1.29):
    c = Cast("pip", H)
    skin, hair, knit, scarf = "#f2d2b8", "#3e342c", "#c4a06a", "#2f6a4a"
    r, cy = body_base(c, skin, knit, "#5d6e58", "#3a302c", hair)
    c.add(lathe("jumper", [(0.24 * H, 0.135 * H), (0.36 * H, 0.145 * H), (0.48 * H, 0.135 * H),
                           (0.555 * H, 0.098 * H)], knit, "Spine1", sides=18, sz=0.90))
    c.add(lathe("scarf", [(0.50 * H, 0.108 * H), (0.55 * H, 0.118 * H), (0.575 * H, 0.10 * H)],
                scarf, "Spine2", sides=18, sz=0.94))
    c.add(rbox("scarftail", (0.045 * H, 0.40 * H, 0.10 * H), (0.028 * H, 0.075 * H, 0.008 * H), scarf, "Spine1",
               bevel=0.005 * H, rot=(0, 0.12, 0)))
    face_features(c, r, cy, blush="#e0998a")
    hair_cap(c, hair, r, cy, 1.30)
    for index, (dx, dy, dz) in enumerate(((0.0, 0.30, 0.62), (-0.30, 0.20, 0.60), (0.30, 0.18, 0.60))):
        c.add(sphere("spike" + str(index), (dx * r, cy + dy * r, dz * r),
                     (r * 0.14, r * 0.26, r * 0.14), hair, "Head", 12, 8, rot=(0.4, 0, 0)))
    c.add(rbox("plan", (0.02 * H, 0.252 * H, 0.06 * H), (0.042 * H, 0.01 * H, 0.055 * H), "#f7f3ea",
               "RightHand", bevel=0.003 * H, rot=(-0.5, 0.15, 0.1)))
    return c


def build_archie(H=1.06):
    c = Cast("archie", H)
    skin, knit = "#f0c8a8", "#c45a48"
    r, cy = body_base(c, skin, knit, "#4a4038", "#2e2824", "#5c3a32")
    c.add(lathe("jumper", [(0.22 * H, 0.14 * H), (0.36 * H, 0.152 * H), (0.48 * H, 0.14 * H),
                           (0.555 * H, 0.10 * H)], knit, "Spine1", sides=18, sz=0.92))
    face_features(c, r, cy, smile=False)
    hair_cap(c, "#5c3a32", r, cy, 1.50)
    c.add(sphere("cap", (0, cy + r * 0.46, -r * 0.02), (r * 0.98, r * 0.62, r * 0.94), "#5c3a32", "Head", 24, 14))
    c.add(sphere("brim", (0, cy + r * 0.34, r * 0.72), (r * 0.62, r * 0.10, r * 0.42), "#5c3a32", "Head", 18, 10))
    return c


def build_didi(H=0.88):
    c = Cast("didi", H)
    skin, coat = "#f6d8c0", "#f6f2e8"
    r, cy = body_base(c, skin, coat, coat, "#c45a48", "#d8b07a")
    c.add(lathe("coat", [(0.20 * H, 0.14 * H), (0.34 * H, 0.155 * H), (0.48 * H, 0.14 * H),
                         (0.555 * H, 0.10 * H)], coat, "Spine1", sides=18, sz=0.92))
    for index, y in enumerate((0.40, 0.31)):
        c.add(sphere("button" + str(index), (0, y * H, 0.135 * H), (0.008 * H, 0.008 * H, 0.005 * H),
                     "#d2ae62", "Spine1", 8, 6))
    face_features(c, r, cy, blush="#e6a195")
    c.add(sphere("hood", (0, cy - r * 0.16, -r * 0.28), (r * 1.02, r * 0.94, r * 0.92), "#a33b3a", "Head", 24, 14))
    c.add(sphere("tuft", (0, cy + r * 0.92, r * 0.14), (r * 0.22, r * 0.18, r * 0.20), "#d8b07a", "Head", 12, 8))
    return c


BUILDERS = {"santa": build_santa, "nora": build_nora, "finn": build_finn, "rose": build_rose,
            "hank": build_hank, "ada": build_ada, "gwen": build_gwen, "pip": build_pip,
            "archie": build_archie, "didi": build_didi}
ORDER = ("santa", "nora", "finn", "rose", "hank", "ada", "gwen", "pip", "archie", "didi")


def tailor(c):
    """在绑定前做最后一道手工装饰；坐标按身高归一化。"""
    H = c.H
    def oval(name, pos, size, color, bone="Head", roll=0):
        c.add(sphere(name, tuple(v * H for v in pos), tuple(v * H for v in size),
                     color, bone, 14, 8, rot=(0, 0, roll)))

    def band(name, pos, size, color, bone="Spine1", roll=0):
        c.add(rbox(name, tuple(v * H for v in pos), tuple(v * H for v in size),
                   color, bone, bevel=min(size) * H * 0.28, rot=(0, 0, roll)))

    # 原道具以躯干中线为原点，整组平移到握持位置；保持各零件间的相对位置。
    offsets = {"nora": (-.22, 0, .020), "finn": (-.22, -.013, -.014),
               "rose": (-.22, -.022, -.020), "hank": (-.274, -.043, -.072),
               "ada": (.199, 0, -.013), "gwen": (-.22, -.005, -.010),
               "pip": (-.22, 0, -.012)}
    if c.id in offsets:
        for obj in c.parts:
            if obj.get("bind") in ("RightHand", "LeftHand") and not obj.name.startswith("hand"):
                offset = Vector(offsets[c.id]) * H
                for vertex in obj.data.vertices:
                    vertex.co += offset

    for side, sign in (("Left", 1), ("Right", -1)):
        oval("welt", (sign * .070, .014, .024), (.050, .013, .068), "#554039", side + "Foot")
        oval("thumb", (sign * .168, .253, .027), (.019, .027, .020), "#e8b298", side + "Hand", -sign * .38)

    if c.id == "santa":
        for i in range(7):
            t = (i - 3) / 3
            oval("beard_lock", (t * .125, .607 + .043 * t*t, .186 - .046 * t*t),
                 (.029, .058, .021), "#eee3d1", roll=-t * .42)
        band("buckle_inlay", (0, .322, .164), (.029, .018, .005), "#332a25")
        for sign in (-1, 1):
            oval("buckle_rivet", (sign * .030, .322, .161), (.004, .004, .004), "#d8b46a", "Spine1")
    elif c.id == "nora":
        for sign in (-1, 1):
            oval("ribbon_loop", (.178 + sign * .023, .793, .114), (.028, .015, .013),
                 "#a84454", roll=sign * .48)
        oval("ribbon_knot", (.178, .793, .123), (.012, .013, .010), "#deb36f")
        band("bookmark", (-.183, .251, .080), (.009, .028, .005), "#a84454", "RightHand")
    elif c.id in ("finn", "rose"):
        centers = [(-.20, .304, .036)] if c.id == "finn" else [
            (-.22, .293, .040), (-.178, .305, .040), (-.20, .323, .040)]
        for (x, y, z), color in zip(centers, ("#d98aa8", "#e7c15a", "#f4f0e8")):
            for i in range(5):
                a = math.tau * i / 5
                oval("petal", (x + .018 * math.sin(a), y + .018 * math.cos(a), z + .011),
                     (.012, .020, .009), color, "RightHand", -a)
            oval("pollen", (x, y, z + .022), (.010, .010, .006), "#d8ac61", "RightHand")
        if c.id == "rose":
            for sign in (-1, 1):
                oval("apron_bow", (sign * .030, .35, -.130), (.038, .018, .017),
                     "#eacda9", "Spine1", sign * .48)
    elif c.id == "hank":
        for i in range(10):
            a = i * math.tau / 10
            oval("toque_fold", (.143 * math.cos(a), 1.015, .143 * math.sin(a)),
                 (.059, .041, .059), "#fbf8f0")
        for x in (-.046, .046):
            for y in (.395, .446):
                oval("apron_stud", (x, y, .134), (.007, .007, .005), "#a67c52", "Spine1")
    elif c.id == "ada":
        for y, z in ((.348, .136), (.406, .133), (.465, .127)):
            oval("pearl", (0, y, z), (.009, .009, .006), "#f2ece0", "Spine1")
        for sign in (-1, 1):
            band("book_spine", (.20 + sign * .020, .252 + sign * .006, .082),
                 (.053, .006, .007), "#d5b676", "LeftHand", .1 + sign * .1)
    elif c.id == "gwen":
        for i in range(4):
            oval("winding", (-.20, .24 + i * .006, .035), (.024, .004, .024), "#ca887e", "RightHand")
        band("tape", (-.063, .411, .125), (.020, .126, .010), "#ebd3a5", roll=-.10)
        for i in range(5):
            band("tape_mark", (-.065 + .002*i, .37 + .018*i, .131), (.010, .003, .004), "#684f45")
    elif c.id == "pip":
        band("scarf_end", (.042, .428, .137), (.048, .152, .019), "#2f6a4a", roll=.16)
        for i in range(5):
            oval("tassel", (.037 + i * .009, .345 + i * .0014, .139),
                 (.004, .017, .005), "#98af87", "Spine1")
        band("paper_fold", (-.20, .256, .050), (.004, .006, .043), "#c8b697", "RightHand")
    elif c.id == "archie":
        for sign in (-1, 1):
            oval("cap_panel", (sign * .082, .909, -.018), (.109, .091, .176), "#724c40")
        oval("cap_button", (0, 1.013, -.012), (.023, .012, .023), "#c49b68")
        for sign in (-1, 1):
            band("jumper_chevron", (sign * .021, .427, .133), (.050, .010, .009),
                 "#eed2a2", roll=sign * .55)
    elif c.id == "didi":
        for i in range(9):
            a = math.pi * (1.13 + .74 * i / 8)
            oval("hood_scallop", (.222 * math.cos(a), .766 + .216 * math.sin(a), .036),
                 (.030, .028, .024), "#b9514a")
        for sign in (-1, 1):
            band("frog_loop", (sign * .016, .415, .143), (.032, .009, .009), "#a33b3a", roll=sign * .22)
        oval("toggle", (0, .415, .150), (.009, .016, .008), "#d2ae62", "Spine1", .3)


def main():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from collectible_cast import model
    from santa_atelier import sculpt
    heights = (1.67, 1.215, 1.498, 1.406, 1.61, 1.435, 1.415, 1.29, 1.06, .88)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 24
    manifest = {"asset": "characters.glb", "clips": [name for name, _, _ in CLIPS], "cast": {}}
    for cid, height in zip(ORDER, heights, strict=True):
        known = {obj.name for obj in bpy.data.objects}
        api=sys.modules[__name__]
        cast = sculpt(api,height) if cid=="santa" else model(api,cid,height)
        # 散落在场景里的零件（墨镜之类直接建出来的）也要并进身体。
        for obj in bpy.data.objects:
            if obj.name in known or obj.type != "MESH" or obj in cast.parts:
                continue
            cast.parts.append(obj)
        arm = build_rig(cid, cast.H)
        body = skin(cast, arm)
        make_actions(cid, arm)
        tris = 0
        for polygon in body.data.polygons:
            tris += max(1, len(polygon.vertices) - 2)
        low = min(v.co.y for v in body.data.vertices)
        high = max(v.co.y for v in body.data.vertices)
        manifest["cast"][cid] = {"height": round(cast.H, 3), "top": round(high, 3), "triangles": tris}
        print(f"{cid:8} H {cast.H:5.3f}  top {high:5.3f}  tris {tris:5d}  y {low:.3f}", flush=True)

    # Keep the authoring sculpture intact; simplify a temporary mesh only for shipping.
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "tools" / "cast_source.blend"))
    for cid in ORDER:
        body=bpy.data.objects[cid+"_body"]
        bpy.context.view_layer.objects.active=body
        original=manifest["cast"][cid]["triangles"]
        simplify=body.modifiers.new("Game silhouette", "DECIMATE")
        body.modifiers.move(len(body.modifiers)-1,0)
        simplify.ratio=min(1,(26500 if cid=="santa" else 27000)/original)
        bpy.ops.object.modifier_apply(modifier=simplify.name)
        body.data.calc_loop_triangles()
        manifest["cast"][cid]["triangles"]=len(body.data.loop_triangles)
    bpy.ops.object.select_all(action="SELECT")
    with tempfile.TemporaryDirectory() as staging:
        asset = Path(staging) / "characters.glb"
        bpy.ops.export_scene.gltf(
        filepath=str(asset),
        export_format="GLB",
        use_selection=True,
        export_apply=False,
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
        export_optimize_animation_size=False,
        export_skins=True,
        export_yup=False,
        )
        data = asset.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    import gzip
    with gzip.open(OUT / "characters.glb.gz", "wb", compresslevel=6) as handle:
        handle.write(data)
    (OUT / "characters.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("GLB", len(data), "gz", (OUT / "characters.glb.gz").stat().st_size, flush=True)


if __name__ == "__main__":
    main()
