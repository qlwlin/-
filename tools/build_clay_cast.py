"""Dress the existing animated armatures in a modular, matte two-head clay series."""
import gzip
import json
import math
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
WORLD = ROOT/"web/world"
sys.path.insert(0,str(ROOT/"tools"))
from collectible_cast import PALETTE
from build_cast import srgb

sin,cos,pi,tau=math.sin,math.cos,math.pi,math.tau
cream,ink,gold="#f4e7ce","#38312f","#d3af72"
materials={}


def paint(color):
    if color not in materials:
        m=bpy.data.materials.new("Porcelain "+color)
        m.diffuse_color=(*srgb(color),1)
        m.use_nodes=True
        bs=m.node_tree.nodes["Principled BSDF"]
        bs.inputs["Base Color"].default_value=m.diffuse_color
        bs.inputs["Roughness"].default_value=.99
        bs.inputs["Specular IOR Level"].default_value=.035
        materials[color]=m
    return materials[color]


def power(x,p):
    return math.copysign(abs(x)**p,x)


def model(cid,H,arm):
    hair,coat,trousers,trim=PALETTE[cid]
    skin="#efcaaa" if cid not in ("hank","finn","archie") else "#e6bb99"
    parts=[]
    def put(name,v,f,col,bone):
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(H*i for i in p) for p in v],[],f);mesh.update()
        obj=bpy.data.objects.new(cid+"."+name,mesh)
        arm.users_collection[0].objects.link(obj)
        mesh.materials.append(paint(col))
        for poly in mesh.polygons:poly.use_smooth=True
        obj.parent=arm
        group=obj.vertex_groups.new(name="mixamorig:"+bone)
        group.add(range(len(v)),1,"REPLACE")
        obj.modifiers.new("Original rig","ARMATURE").object=arm
        parts.append(obj)
        return obj
    def rings(name,fn,col,bone="Head",n=24,m=12):
        v=[fn(i/m,tau*j/n) for i in range(m+1) for j in range(n)]
        f=[(i*n+j,(i+1)*n+j,(i+1)*n+(j+1)%n,i*n+(j+1)%n) for i in range(m) for j in range(n)]
        f.extend([tuple(range(n)),tuple(m*n+j for j in reversed(range(n)))])
        return put(name,v,f,col,bone)
    # Project a welded subdivided cube to a sphere. Even the crown and chin are quads.
    def egg(name,pos,size,col,bone="Head",div=5,roll=0,p=.94):
        coords={};v=[];faces=[]
        for axis in range(3):
            for sign in (-1,1):
                ids={}
                for i in range(div+1):
                    for j in range(div+1):
                        k=[0]*3;k[axis]=sign*div;k[(axis+1)%3]=2*i-div;k[(axis+2)%3]=2*j-div
                        key=tuple(k)
                        if key not in coords:
                            a=[z/div for z in k]
                            unit=[a[l]*math.sqrt(1-a[(l+1)%3]**2/2-a[(l+2)%3]**2/2+
                                   a[(l+1)%3]**2*a[(l+2)%3]**2/3) for l in range(3)]
                            x,y,z=(size[l]*power(unit[l],p) for l in range(3))
                            coords[key]=len(v);v.append((pos[0]+x*cos(roll)-y*sin(roll),
                                                        pos[1]+x*sin(roll)+y*cos(roll),pos[2]+z))
                        ids[i,j]=coords[key]
                for i in range(div):
                    for j in range(div):
                        q=[ids[i,j],ids[i+1,j],ids[i+1,j+1],ids[i,j+1]]
                        faces.append(q if sign>0 else q[::-1])
        return put(name,v,faces,col,bone)
    def line(name,points,col,r,bone="Head",closed=False):
        pts=list(map(Vector,points));v=[];f=[];n=6
        for j,pt in enumerate(pts):
            a=pts[(j-1)%len(pts)] if closed or j else pt
            b=pts[(j+1)%len(pts)] if closed or j+1<len(pts) else pt
            tangent=(b-a).normalized()
            ref=Vector((0,0,1)) if abs(tangent.z)<.85 else Vector((1,0,0))
            u=tangent.cross(ref).normalized();w=tangent.cross(u)
            rad=r if closed else r*(.55+.45*sin(pi*j/(len(pts)-1)))
            v.extend(pt+rad*(u*cos(tau*k/n)+w*sin(tau*k/n)) for k in range(n))
        for j in range(len(pts) if closed else len(pts)-1):
            for k in range(n):
                h=(j+1)%len(pts);l=(k+1)%n
                f.append((j*n+k,j*n+l,h*n+l,h*n+k))
        return put(name,v,f,col,bone)
    def joint(side,name):
        return arm.data.bones["mixamorig:"+side+name].head_local/H
    def soft_limb(name,a,b,c,rad,col,upper,lower):
        # One continuous sleeve/trouser with a soft two-bone overlap at the bend.
        def shape(t,angle):
            u=1-t
            center=a.lerp(b,min(1,u*2)) if u<.5 else b.lerp(c,2*u-1)
            width=rad*(1.08-.26*u)*max(.015,sin(pi*t))**.25
            return center.x+width*cos(angle),center.y,center.z+width*1.04*sin(angle)
        obj=rings(name,shape,col,upper,n=20,m=14)
        group=obj.vertex_groups.new(name="mixamorig:"+lower)
        for i in range(15):
            w=min(1,max(0,(1-i/14-.37)/.26));w=w*w*(3-2*w)
            row=list(range(20*i,20*i+20))
            obj.vertex_groups[0].add(row,1-w,"REPLACE");group.add(row,w,"REPLACE")
    hero=cid=="santa"
    for side,s in (("Left",1),("Right",-1)):
        hip,knee,ankle,toe,shoulder,elbow,wrist=[joint(side,n) for n in
            ("UpLeg","Leg","Foot","ToeBase","Arm","ForeArm","Hand")]
        soft_limb("trouser",hip+Vector((0,.016,0)),knee,ankle-Vector((0,.032,0)),
                  .057,trousers,side+"UpLeg",side+"Leg")
        egg("slipper",(ankle.x,.047,.025),(.060,.047,.078),coat if hero else "#94765f",side+"Foot",5,p=.81)
        soft_limb("sleeve",shoulder+Vector((0,.015,0)),elbow,wrist-Vector((0,.009,0)),
                  .058,coat,side+"Arm",side+"ForeArm")
        egg("turnback",wrist,(.049,.023,.052),cream if hero else trim,side+"ForeArm",4,s*.23)
        palm=joint(side,"Middle1");hcol=coat if hero else skin
        hand=egg("soft_hand",palm+Vector((0,-.001,0)),(.034,.046,.026),hcol,side+"Hand",6,roll=s*.13)
        thumb=egg("thumb",joint(side,"Thumb2"),(.016,.025,.018),hcol,side+"Hand",4,roll=-s*.38)
        for obj,names in [(hand,("Index","Middle","Ring","Pinky")),(thumb,("Thumb",))]:
            samples=[]
            for digit in names:
                for seg in range(1,4 if digit=="Thumb" else 3):
                    key=side+digit+str(seg);b=arm.data.bones["mixamorig:"+key]
                    samples.append(((b.head_local+b.tail_local)/(2*H),obj.vertex_groups.new(name="mixamorig:"+key)))
            for v in obj.data.vertices:
                p=v.co/H
                w=min(.97,max(0,(wrist.y-.012-p.y)/.052))
                near=sorted(((max(.004,(p-pos).length),g) for pos,g in samples),key=lambda pair:pair[0])[:3]
                den=sum(d**-4 for d,g in near)
                obj.vertex_groups[0].add([v.index],1-w,"REPLACE")
                for d,g in near:g.add([v.index],w*d**-4/den,"REPLACE")

    # A proper base below removable garments; no sculpted cloth texture.
    egg("base_torso",(0,.392,0),(.139,.17,.116),skin,"Spine1",6)
    wide=.175 if cid in ("hank","santa") else .154
    def coatshape(t,a):
        p=.012+(pi-.024)*t
        w=sin(p)**.56*(1.13-.26*t)
        return wide*w*cos(a),.39-.172*cos(p),wide*.85*w*sin(a)
    rings("winter_coat",coatshape,coat,"Spine1")
    if cid in ("finn","rose","hank","gwen","ada"):
        egg("apron_panel",(0,.385,.109),(.121,.126,.035),trim,"Spine1",6,p=.65)
        for s in (-1,1):
            line("apron_strap",[(s*.075,.455,.129),(s*.069,.486,.111),(s*.064,.52,.079)],trim,.009,"Spine1")
        egg("patch_pocket",(.035,.351,.144),(.045,.03,.005),trousers,"Spine1",4,p=.64)
    for s in (-1,1):
        egg("petal_collar",(s*.044,.520,.077),(.057,.024,.037),cream if hero else trim,"Spine2",4,s*.25)
    if hero:
        rings("snow_hem",lambda t,a:((.151+.010*sin(pi*t))*cos(a),.238+.029*t,
                                     (.129+.008*sin(pi*t))*sin(a)),cream,"Spine1",24,4)
    if cid=="pip":
        egg("winter_muffler",(0,.515,.007),(.142,.033,.115),trim,"Spine2",5)
        egg("scarf_tail",(.077,.447,.119),(.028,.061,.014),trim,"Spine1",4,-.24)

    egg("face",(0,.709,0),(.248,.219,.202),skin,div=9,p=.89)
    for s in (-1,1):
        egg("round_ear",(s*.242,.702,0),(.037,.045,.031),skin,div=4)
        egg("ink_eye",(s*.074,.720,.197),(.012,.015,.0036),ink,div=4,roll=s*.04)
    if not hero:
        width=.024 if cid in ("archie","rose","hank") else .018
        line("painted_smile",[(width*x/5,.664+.005*(x/5)**2,.200-.002*(x/5)**2) for x in range(-5,6)],ink,.0021)
    if hero:
        def beard(t,a):
            end=1.55+.43*max(0,sin(a))**3
            p=pi-.01+(end-pi+.01)*t
            return .258*sin(p)**.86*cos(a),.701+.220*cos(p),.221*sin(p)**.86*sin(a)
        rings("one_piece_beard",beard,cream,n=32)
        for s in (-1,1):
            egg("turned_whisker",(s*.050,.660,.202),(.058,.025,.023),"#fbf2e1",div=5,roll=s*.17)
        rings("bent_cap",lambda t,a:(.122*t*t+.228*(1-.99*t)**.69*cos(a),
              .827+.205*t-.065*t**5,-.025*t+.19*(1-.99*t)**.69*sin(a)),coat,n=32)
        rings("hat_roll",lambda t,a:((.217+.022*sin(pi*t))*cos(a),.804+.071*t-.012*cos(a),
              (.179+.020*sin(pi*t))*sin(a)),cream,n=32,m=8)
        egg("snowball",(.143,.959,-.026),(.040,.042,.04),cream,div=5)
    else:
        sidepart={"ada":-.8,"rose":-.55,"nora":.65,"hank":.25,"gwen":.40,
                  "pip":-.63,"archie":.65,"finn":-.43,"didi":.25}[cid]
        def cap(t,a):
            f=max(0,sin(a))
            edge=2.41-1.26*f**1.35+.18*cos(3*a+sidepart)*f
            p=.009+(1-t)*edge
            return .257*sin(p)**.9*cos(a),.715+.241*cos(p),.210*sin(p)**.9*sin(a)-.001
        rings("swept_hair",cap,hair,n=36,m=14)
        for s in (-1,1):
            egg("side_fringe",(s*.095,.848,.146),(.069,.089,.039),hair,div=5,roll=-s*.56+sidepart*.22)
        if cid in ("nora","rose"):
            for s in (-1,1):
                egg("nape_lock",(s*.154,.679,-.115),(.076,.117,.065),hair,div=5,roll=s*.13)
        if cid in ("ada","gwen","nora"):
            pos={"ada":(.079,.707,-.191),"gwen":(.055,.922,-.13),"nora":(.217,.813,-.119)}[cid]
            egg("hair_knot",pos,(.084,.100 if cid=="nora" else .072,.08),hair,div=5,roll=.32)
        if cid in ("archie","didi"):
            egg("wool_beret",(-.021,.900,-.010),(.232,.085,.195),trim,div=6,roll=.11)
            egg("beret_tip",(-.05,.978,-.018),(.015,.019,.016),trim,div=3)
        if cid=="hank":
            egg("toque_band",(0,.902,0),(.206,.050,.172),cream,div=6,p=.75)
            for j in range(5):
                a=tau*j/5
                egg("toque_pleat",(.108*cos(a),.949,.078*sin(a)),(.102,.054,.094),cream,div=4)
        if cid=="ada":
            for s in (-1,1):
                line("clay_spectacle",[(s*.076+.052*cos(tau*j/28),.719+.050*sin(tau*j/28),.205) for j in range(28)],"#736358",.0044,closed=True)
            line("nose_bridge",[(-.026,.724,.205),(0,.731,.208),(.026,.724,.205)],"#736358",.004)
    hand="LeftHand" if cid=="ada" else "RightHand"
    pos=joint("Left" if cid=="ada" else "Right","Middle1")
    x,y,z=pos.x,pos.y,pos.z+.036
    if cid in ("ada","nora","pip"):
        for j in range(3 if cid=="ada" else 1):
            for dy,th,col in [(-.008,.003,coat),(0,.009,cream),(.009,.003,trousers)]:
                egg("bound_book",(x,y+.022*j+dy,z+.025),(.072,th,.053),col,hand,5,p=.36)
    if cid in ("rose","finn"):
        for j in range(4):
            a=j*2.40;xx=x+.027*cos(a);yy=y+.065+.015*sin(a);zz=z+.018*sin(a)
            line("cut_stem",[(x,y-.025,z),(x,y+.01,z),(xx,yy,zz)],"#778969",.003,hand)
            for k in range(4):
                b=tau*k/4
                egg("petal",(xx+.010*cos(b),yy+.010*sin(b),zz),(.012,.012,.009),
                    ("#e99082",cream,"#e6ae83",cream)[j],hand,3)
            egg("flower_heart",(xx,yy,zz+.008),(.007,.007,.005),gold,hand,3)
    if cid=="gwen":
        for dy,rx,h,col in [(-.021,.034,.009,gold),(0,.027,.023,"#b96e57"),(.022,.034,.009,gold)]:
            egg("thread_spool",(x,y+dy,z), (rx,h,rx),col,hand,4,p=.69)
    if cid=="hank":
        egg("rolling_pin",(x,y,z),(.083,.021,.023),gold,hand,5,roll=.17,p=.65)
        for s in (-1,1):egg("pin_handle",(x+s*.08,y+s*.013,z),(.022,.011,.011),gold,hand,3,roll=.17)
    if hero:
        for name,yy,zz in [("sunglasses",.721,.205),("hat_shades",.883,.162)]:
            group=bpy.data.objects.new(name,None);arm.users_collection[0].objects.link(group);group.parent=arm
            start=len(parts)
            for s in (-1,1):
                egg("matte_lens",(s*.057,yy,zz),(.055,.032,.009),ink,div=5,roll=s*.08,p=.75)
                line("temple",[(s*.102,yy+.006,zz),(s*.137,yy-.002,zz-.018),(s*.166,yy-.026,zz-.063)],ink,.005)
            line("bridge",[(-.016,yy+.008,zz),(0,yy+.015,zz+.002),(.016,yy+.008,zz)],ink,.005)
            for o in parts[start:]:o.parent=group
    return parts


def main():
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/"tools/cast_source.blend"),use_scripts=False,load_ui=False)
    manifest=json.loads((WORLD/"characters.json").read_text("utf-8"))
    for o in list(bpy.context.scene.objects):
        if o.type!="ARMATURE":bpy.data.objects.remove(o,do_unlink=True)
    groups={}
    for cid,info in manifest["cast"].items():
        arm=bpy.data.objects[cid]
        groups[cid]=model(cid,info["height"],arm)
        body=[o for o in groups[cid] if o.parent==arm]
        info["top"]=round(max(v.co.y for o in groups[cid] for v in o.data.vertices),3)
        info["triangles"]=sum(len(p.vertices)-2 for o in body for p in o.data.polygons)
    bpy.context.preferences.filepaths.save_version=0
    bpy.context.preferences.filepaths.file_preview_type="NONE"
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/"tools/clay_cast.blend"))
    for cid,parts in groups.items():
        arm=bpy.data.objects[cid]
        bpy.ops.object.select_all(action="DESELECT")
        body=[o for o in parts if o.parent==arm]
        for obj in body:obj.select_set(True)
        bpy.context.view_layer.objects.active=body[0]
        bpy.ops.object.join()
        body[0].name=cid+"_body"
    with tempfile.TemporaryDirectory() as stage:
        asset=Path(stage)/"cast.glb"
        bpy.ops.export_scene.gltf(filepath=str(asset),export_yup=False,export_animation_mode="NLA_TRACKS",
            export_optimize_animation_size=False,export_skins=True,export_cameras=False,export_lights=False)
        data=gzip.compress(asset.read_bytes(),compresslevel=6)
    target=WORLD/"characters.glb.gz"
    pending=target.with_suffix(".tmp")
    pending.write_bytes(data);pending.replace(target)
    (WORLD/"characters.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),"utf-8")
    print("CLAY CAST",[(k,v["triangles"]) for k,v in manifest["cast"].items()],len(data),flush=True)


if __name__=="__main__":
    main()
