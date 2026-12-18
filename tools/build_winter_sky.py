"""Blender background build for Apple Town's little winter sky."""
import gzip
from math import cos, sin, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
bpy.ops.wm.read_factory_settings(use_empty=True)


def paint(name, color):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.roughness = .96
    material.use_nodes = True
    surface = material.node_tree.nodes.get("Principled BSDF")
    surface.inputs["Base Color"].default_value = (*color, 1)
    surface.inputs["Roughness"].default_value = .96
    return material


cream = paint("Porcelain", (1, .94, .76))
rim = paint("Moonstone", (.65, .61, .5))
basin = paint("Moon shadow", (.38, .395, .36))
snow = paint("Cloud white", (.98, .99, 1))


def oval(center, size, material, segments=16):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=segments//2, location=center)
    piece = bpy.context.object
    piece.scale = size
    piece.data.materials.append(material)
    for face in piece.data.polygons:
        face.use_smooth = True
    return piece


def assemble(name, pieces, location):
    bpy.ops.object.select_all(action="DESELECT")
    for piece in pieces:
        piece.select_set(True)
    bpy.context.view_layer.objects.active = pieces[0]
    bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
    obj.location = location


# Blender -Y faces the viewer. Shallow raised rims sit tangent to the disc.
parts = [oval((0, 0, 0), (1, 1, 1), cream, 64)]
for x, z, radius in [(-.41,.4,.18),(-.16,.24,.065),(.48,-.25,.2),(.27,-.5,.085),
                     (-.62,-.26,.105),(.48,.54,.09),(.04,.7,.05),(-.22,-.62,.06)]:
    normal = Vector((x, -sqrt(1-x*x-z*z), z))
    for factor, depth, mat in [(1,.996,rim),(.78,1.008,basin)]:
        rock = oval(normal*depth, (radius*factor, radius*factor, .027), mat, 24)
        rock.rotation_euler = normal.to_track_quat("Z", "Y").to_euler()
        parts.append(rock)
assemble("WinterMoon", parts, (0, 0, 3))

for i, profile in enumerate([
    [(-1.66,.36,.61),(-.94,.59,.83),(-.2,.79,1.04),(.79,.47,.81),(1.52,.3,.54)],
    [(-1.9,.29,.58),(-1.21,.4,.74),(-.38,.43,.72),(.42,.74,1.02),(1.45,.35,.69)],
    [(-1.79,.26,.55),(-1,.55,.85),(0,.35,.68),(.76,.44,.79),(1.6,.25,.52)],
]):
    parts = [oval((0,0,.12), (2.24,.71,.37), snow)]
    for j, (x,z,radius) in enumerate(profile):
        parts.append(oval((x,.12*cos(j*2),z), (radius,radius*.89,radius*.9), snow))
        parts.append(oval((x*.84,-.49,.18), (radius*.76,.46,.38+.09*sin(j)), snow))
    assemble("Cloud"+str(i), parts, ((i-1)*5,0,0))

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "tools/winter_sky.blend"))
with TemporaryDirectory() as tmp:
    path = Path(tmp) / "winter_sky.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_animations=False)
    (ROOT / "web/world/winter_sky.glb.gz").write_bytes(gzip.compress(path.read_bytes(), mtime=0))
