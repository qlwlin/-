"""85 mm product photograph from the same rigged source used for the game."""
from pathlib import Path
import math
import sys
import bpy
from mathutils import Vector, Matrix

root=Path(__file__).resolve().parents[1]
clay="clay" in sys.argv
bpy.ops.wm.open_mainfile(filepath=str(root/("tools/clay_cast.blend" if clay else "tools/cast_source.blend")))
scene=bpy.context.scene
for obj in scene.objects:
    if obj.type=="ARMATURE":
        obj.data.pose_position="REST"
    if obj.type=="MESH":
        obj.hide_render=not ((obj.name.startswith("santa.") and obj.parent.name!="sunglasses") if clay else obj.name=="santa_body")

def aim(obj, target):
    back=(obj.location-Vector(target)).normalized()
    right=Vector((0,1,0)).cross(back).normalized()
    obj.rotation_euler=Matrix((right,back.cross(right),back)).transposed().to_euler()

def area(pos,energy,size,color):
    data=bpy.data.lights.new("softbox","AREA")
    data.energy,data.size,data.color=energy,size,color
    obj=bpy.data.objects.new("softbox",data)
    scene.collection.objects.link(obj)
    obj.location=pos
    aim(obj,(0,.8,0))

area((-2.5,3.8,3.5),340,3.4,(1,.935,.85))
area((2.6,2.0,2.7),155,3.0,(.96,.97,1))
area((.4,3.2,-2.4),330,2.8,(1,.90,.78))
scene.world=bpy.data.worlds.new("Ivory studio")
scene.world.use_nodes=True
bg=next(n for n in scene.world.node_tree.nodes if n.type=="BACKGROUND")
bg.inputs[0].default_value=(.84,.77,.67,1)
bg.inputs[1].default_value=.6
profile=[(0,8),(0,-2)]+[(2-2*math.cos(i*math.pi/32),-2-2*math.sin(i*math.pi/32))
                           for i in range(1,17)]+[(10,-4)]
mesh=bpy.data.meshes.new("seamless sweep")
mesh.from_pydata([(x,y,z) for y,z in profile for x in (-12,12)],[],
                 [(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(profile)-1)])
floor=bpy.data.objects.new("Cyclorama",mesh)
scene.collection.objects.link(floor)
for polygon in mesh.polygons:
    polygon.use_smooth=True
mat=bpy.data.materials.new("Warm seamless paper")
mat.use_nodes=True
mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value=(.90,.76,.55,1)
floor.data.materials.append(mat)
cam=bpy.data.cameras.new("85mm")
cam.lens=85
eye=bpy.data.objects.new("product camera",cam)
scene.collection.objects.link(eye)
eye.location=(1.45,1.44,4.86)
aim(eye,(0,.84,0))
scene.camera=eye
scene.render.engine="CYCLES"
scene.cycles.samples=36
scene.cycles.use_denoising=True
scene.render.resolution_x,scene.render.resolution_y=768,1024
scene.render.resolution_percentage=100
for label,location,target in [
    ("圣诞老人手办",(1.20,1.37,4.85),(0,.84,0)),
    ("圣诞老人_眉眼与胡须",(.24,1.34,1.57),(0,1.245,.19)),
    ("圣诞老人_手部",(.84,.61,.60),(.38,.555,.045)),
]:
    if clay:
        if label!="圣诞老人手办":continue
        label="软陶系列_圣诞老人"
    eye.location=location
    aim(eye,target)
    scene.render.filepath=str(root/"展示图"/(label+".png"))
    bpy.ops.render.render(write_still=True)
