"""Y-up sculpt surfaces for the collectible edition, in fractions of actor height."""
import math
import bpy
from mathutils import Vector
from mathutils import noise


PALETTE = {  # hair, jacket, lower garment, accent
    "santa": ("#faf0dc", "#ab352d", "#a2332d", "#fff2df"),
    "nora": ("#ac8a73", "#d7bea3", "#bb9b80", "#eee0c5"),
    "ada": ("#918278", "#8b9c85", "#d7c4a7", "#e9d8be"),
    "rose": ("#ad8068", "#cc9d75", "#e6d7bd", "#f1e4ca"),
    "gwen": ("#ae6548", "#bd7654", "#839064", "#78805b"),
    "hank": ("#916a50", "#ad896b", "#977960", "#e9dbc4"),
    "finn": ("#796252", "#879582", "#a8937e", "#decdb2"),
    "pip": ("#785e51", "#ceaa79", "#8b998b", "#7c9789"),
    "archie": ("#855f4e", "#bd7768", "#9c8674", "#dec799"),
    "didi": ("#c6976e", "#eadbc2", "#caa485", "#b97061"),
}


def brushed_finish(obj, api, color, wool=False):
    """Embed a tangent-space micro-normal atlas, shared by all brushed surfaces."""
    label = "felt" if wool else "clay"
    key = label + color
    mat = bpy.data.materials.get(key)
    if mat is None:
        mat = api.material(color).copy()
        mat.name = key
        image = bpy.data.images.get("Brushed micrograin")
        if image is None:
            n=192
            image=bpy.data.images.new("Brushed micrograin",n,n,alpha=False)
            image.colorspace_settings.name="Non-Color"
            relief=[noise.noise_vector(Vector((math.cos(math.tau*x/n)*10,
                     math.sin(math.tau*x/n)*10,0))+Vector((0,math.cos(math.tau*y/n)*13,
                     math.sin(math.tau*y/n)*13))).x for y in range(n) for x in range(n)]
            pixels=[]
            for y in range(n):
                for x in range(n):
                    dx=relief[y*n+(x+1)%n]-relief[y*n+(x-1)%n]
                    dy=relief[((y+1)%n)*n+x]-relief[((y-1)%n)*n+x]
                    v=Vector((-dx,-dy,1)).normalized()
                    pixels.extend((.5+.5*v.x,.5+.5*v.y,.5+.5*v.z,1))
            image.pixels.foreach_set(pixels)
            image.pack()
        nodes=mat.node_tree.nodes
        tex=nodes.new("ShaderNodeTexImage")
        tex.image=image
        bump=nodes.new("ShaderNodeNormalMap")
        bump.inputs["Strength"].default_value=.46 if wool else .14
        mat.node_tree.links.new(tex.outputs["Color"],bump.inputs["Color"])
        mat.node_tree.links.new(bump.outputs["Normal"],nodes["Principled BSDF"].inputs["Normal"])
    obj.data.materials[0]=mat


def model(api, cid, H):
    from resident_atelier import digits, fit, groom, portrait
    c = api.Cast(cid, H)
    hair, coat, lower, accent = PALETTE[cid]
    skin, ink, ivory = "#f0cdb1", "#302924", "#fff2df"
    hero = cid == "santa"

    def oval(name, pos, size, col, bone="Head", tilt=0, rough=.91):
        obj=c.add(api.sphere(name, tuple(H*v for v in pos), tuple(H*v for v in size),
                             col, bone, 32, 18, rot=(0,0,tilt), rough=rough))
        if name in ("pom","cuff","fur_hem","sleeve","mitten"):
            brushed_finish(obj,api,col,name in ("pom","cuff","fur_hem") and hero)
        return obj

    def shell(name, sample, col, bone, rows=24, cols=52):
        verts = [tuple(H*v for v in sample(i/rows, math.tau*j/cols))
                 for i in range(rows+1) for j in range(cols)]
        faces = [(i*cols+j,(i+1)*cols+j,(i+1)*cols+(j+1)%cols,i*cols+(j+1)%cols)
                 for i in range(rows) for j in range(cols)]
        faces += [tuple(range(cols)), tuple(rows*cols+j for j in reversed(range(cols)))]
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(verts, [], faces)
        mesh.update()
        uv=mesh.uv_layers.new()
        for i in range(rows):
            for j in range(cols):
                poly=mesh.polygons[i*cols+j]
                for loop,u,v in zip(poly.loop_indices,(j,j,j+1,j+1),(i,i+1,i+1,i)):
                    uv.data[loop].uv=(u/cols*4,v/rows*2)
        obj = bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(api.material(col))
        if name in ("rolled_fleece","folded_cap","soft_onesie","smock","sculpted_hair","combed_lock"):
            brushed_finish(obj,api,col,name=="rolled_fleece")
            if name in ("sculpted_hair","combed_lock"):
                img=bpy.data.images.get("Combed ivory - directional normal")
                if img:
                    tex=next(n for n in obj.data.materials[0].node_tree.nodes if n.type=="TEX_IMAGE")
                    tex.image=img
        api.smooth(obj)
        obj["bind"] = bone
        c.add(obj)

    def seam(name, pts, radius, col, bone="Head"):
        curve=bpy.data.curves.new(name,"CURVE")
        curve.dimensions="3D"
        curve.resolution_u=8
        curve.bevel_depth=radius*H
        curve.bevel_resolution=2
        curve.use_fill_caps=True
        path=curve.splines.new("BEZIER")
        path.bezier_points.add(len(pts)-1)
        for b,p in zip(path.bezier_points,pts):
            b.co=tuple(v*H for v in p)
            b.handle_left_type=b.handle_right_type="AUTO"
        obj=bpy.data.objects.new(name,curve)
        bpy.context.collection.objects.link(obj)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active=obj
        bpy.ops.object.convert(target="MESH")
        obj.data.materials.append(api.material(col))
        obj["bind"]=bone
        c.add(obj)

    def book(x,y,z,w,col,bone):
        for dy,height,color in [(-.009,.005,col),(0,.015,"#f1dfbb"),(.009,.005,col)]:
            c.add(api.rbox("bound_book",tuple(H*v for v in (x,y+dy,z)),
                           tuple(H*v for v in (w,height,.083)),color,bone,bevel=.003*H,seg=3))

    # Each joint overlaps the neighbouring soft form; pivots stay on the legacy skeleton.
    for side,s in (("Left",1),("Right",-1)):
        oval("leg", (s*.078,.137,0),(.052,.088,.056),lower,side+"UpLeg")
        oval("ankle",(s*.080,.083,.004),(.052,.065,.057),lower,side+"Leg")
        oval("boot",(s*.080,.048,.020),(.055,.049,.071),
             "#a63833" if hero else lower,side+"Foot")
        oval("sleeve",(s*.158,.425,.005),(.064,.113,.068),coat,side+"Arm",s*.28)
        oval("sleeve_turn",(s*.188,.340,.014),(.057,.074,.059),coat,side+"ForeArm",s*.25)
        oval("cuff",(s*.198,.294,.019),(.054,.026,.057),ivory if hero else coat,side+"ForeArm",s*.22)
        if hero:
            oval("mitten",(s*.204,.258,.025),(.046,.056,.051),coat,side+"Hand",s*.18)
        else:
            oval("palm",(s*.201,.266,.033),(.032,.033,.023),skin,side+"Hand",s*.18)
            for name,points in digits(s):
                for i,(a,b) in enumerate(zip(points,points[1:])):
                    radius=.0084 if name=="Thumb" else .0073
                    bone=side+name+str(i+1)
                    c.add(api.capsule("finger",a*H,b*H,radius*H,radius*H,skin,bone,10,caps=True))
                    if i==len(points)-2:
                        oval("nail",(b.x,b.y+.003,b.z+.0055),(.0044,.006,.0025),"#e6bba7",bone)
            oval("welt",(s*.080,.015,.022),(.054,.013,.069),"#725c4e",side+"Foot")
            seam("boot_vamp",[(s*.047,.054,.070),(s*.081,.059,.083),(s*.115,.053,.070)],
                 .0027,accent,side+"Foot")

    def pear(t,a):
        p=math.pi*t
        radius=math.sin(p)**.70*(1.12-.26*t)
        return ((.208 if hero else .161)*radius*math.cos(a),.095+.488*t,
                (.169 if hero else .131)*radius*math.sin(a))
    shell("soft_onesie",pear,coat,"Spine1")
    if hero:
        oval("fur_hem",(0,.157,0),(.163,.036,.135),ivory,"Spine1")
    else:
        dress = cid in ("rose","gwen","ada","nora","hank","finn")
        if dress:
            def skirt(t,a):
                rad=(.156-.052*t+.008*math.sin(t*math.pi))* (1-.036*math.exp(-t*40))
                return (rad*math.cos(a),.152+.272*t,rad*.87*math.sin(a))
            shell("smock",skirt,lower,"Spine1")
        if cid in ("rose","gwen","hank","finn","ada"):
            oval("bib",(0,.347,.116),(.115,.147,.023),accent,"Spine1")
            for s in (-1,1):
                seam("apron_tape",[(s*.061,.412,.122),(s*.070,.465,.106),(s*.080,.51,.073)],
                     .009,accent,"Spine1")
            seam("pocket_seam",[(-.057,.323,.137),(-.047,.282,.136),(0,.273,.139),
                                (.047,.282,.136),(.057,.323,.137)],.0028,lower,"Spine1")
        if cid=="pip":
            oval("knit_cowl",(0,.523,0),(.136,.039,.116),accent,"Spine2")
            oval("scarf_end",(.080,.432,.108),(.030,.083,.013),accent,"Spine1",-.22)

    # A slightly fuller lower cheek gives a soft moulded jaw instead of a sphere.
    cy=.728
    def cranium(t,a):
        p=math.pi*t
        width=math.sin(p)**.84*(1.04-.07*t)
        return (.252*width*math.cos(a),cy-.222*math.cos(p),.216*width*math.sin(a))
    if hero:
        shell("porcelain_face",cranium,skin,"Head",32,64)
        for s in (-1,1):
            oval("ear",(s*.246,cy-.018,-.002),(.040,.048,.035),skin)
            oval("bean_eye",(s*.079,cy,.206),(.013,.017,.009),ink,rough=.78)
        # A continuous beard bowl: tall sideburns, dipped centre and softly scalloped chin.
        def chin(t,a):
            front=max(0,math.sin(a))
            edge=1.59+.34*front**3
            p=3.12+(edge-3.12)*t
            w=math.sin(p)**.81
            return (.263*w*math.cos(a),cy+.237*math.cos(p)-.010*(1-t),
                    .238*w*math.sin(a)+.012*front)
        shell("cloud_beard",chin,ivory,"Head",22,64)
        for s in (-1,1):
            oval("whisker",(s*.053,cy-.057,.216),(.065,.029,.032),"#fff6e8",tilt=-s*.27)
        def hat(t,a):
            w=(1-t)**.66
            return (.120*t*t+.226*w*math.cos(a),.850+.172*t-.052*t**5,
                    -.031*t+.202*w*math.sin(a))
        shell("folded_cap",hat,coat,"Head")
        def brim(t,a):
            p=math.pi*t
            w=.927+.133*math.sin(p)**.70
            return (.234*w*math.cos(a),.822+.071*t-.010*math.cos(a),.205*w*math.sin(a))
        shell("rolled_fleece",brim,ivory,"Head",16)
        oval("pom",(.139,.960,-.032),(.043,.046,.042),ivory)
        for s in (-1,1):
            oval("hat_lens",(s*.062,.914,.172),(.062,.034,.018),"#272725",tilt=s*.085,rough=.73)
            seam("folded_arm",[(s*.111,.914,.149),(s*.145,.895,.120),(s*.177,.877,.080)],.006,"#322e29")
        seam("hat_bridge",[(-.018,.922,.174),(0,.928,.176),(.018,.922,.174)],.006,"#292823")
        # The removable quest glasses still use their original face socket.
        api.sunglasses(c,.222*H,cy*H)
    else:
        portrait(cid,shell,oval,seam,hair,skin)
        groom(cid,shell,hair)
        if cid in ("nora","rose"):
            for s in (-1,1):
                oval("long_lock",(s*.169,.675,-.102),(.071,.142,.082),hair,tilt=s*.14)
            if cid=="nora":
                oval("tied_ponytail",(.226,.824,-.132),(.077,.124,.073),hair,tilt=.40)
            else:
                seam("hair_pencil",[(.143,.878,-.076),(.205,.963,-.068),(.226,.991,-.064)],.008,"#c69563")
        if cid in ("ada","gwen"):
            oval("chignon",(.057,.721 if cid=="ada" else .939,-.187),(.112,.092,.090),hair)
        if cid=="ada":
            for s in (-1,1):
                c.add(api.torus("spectacle",(s*.080*H,cy*H,.222*H),.058*H,.0045*H,
                                "#746354","Head",rot=(0,0,0),major_seg=40))
            seam("bridge",[(-.022,cy+.009,.222),(0,cy+.016,.225),(.022,cy+.009,.222)],.0042,"#746354")
            for i in range(3):
                book(.166,.263+.022*i,.085,.124,("#af8d65","#b79976","#a58460")[i],"LeftHand")
        elif cid in ("nora","pip"):
            book(-.191,.264,.080,.133,"#b49a79","RightHand")
        elif cid in ("rose","finn"):
            for i in range(5):
                a=i*2.4
                x=-.195+.028*math.cos(a); y=.320+.019*math.sin(a); z=.083+.012*math.cos(a)
                seam("stem",[(-.202,.232,.062),(-.199,.271,.069),(x,y,z)],.0035,"#82916e","RightHand")
                for j in range(5):
                    k=math.tau*j/5
                    oval("petal",(x+.009*math.cos(k),y+.009*math.sin(k),z),(.009,.010,.008),
                         ("#e7b5a7","#f2ddbb","#e6c59c")[i%3],"RightHand")
                oval("pollen",(x,y,z+.006),(.006,.006,.005),"#d6ac66","RightHand")
        elif cid=="gwen":
            for y,r,col in ((.251,.035,"#b18a63"),(.274,.028,"#dfa781"),(.298,.035,"#b18a63")):
                oval("spool",(-.203,y,.074),(r,.021 if y==.274 else .008,r),col,"RightHand")
        elif cid=="hank":
            api.toque(c,ivory,.23*H,cy*H)
            oval("rolling_pin",(-.202,.265,.080),(.078,.020,.021),"#c9a17b","RightHand",.20)
        elif cid in ("archie","didi"):
            oval("beret",(-.018,.907,-.015),(.231,.085,.209),accent,tilt=.09)
            oval("beret_stem",(-.037,.988,-.017),(.014,.017,.014),accent)
        # Little details that belong to each resident's work or play.
        if cid in ("nora","pip","ada"):
            x=.167 if cid=="ada" else -.19
            b="LeftHand" if cid=="ada" else "RightHand"
            y=.318 if cid=="ada" else .275
            seam("bookmark",[(x+.030,y,.072),(x+.031,y,.125),(x+.034,y-.023,.135)],.0038,"#a85d53",b)
        if cid in ("rose","finn"):
            for s in (-1,1):
                oval("ribbon_loop",(-.20+s*.014,.274,.072),(.016,.008,.006),coat,"RightHand",s*.45)
        if cid=="gwen":
            pts=[(-.203+.026*math.cos(i*.4),.261+i*.00043,.074+.026*math.sin(i*.4)) for i in range(65)]
            seam("wound_thread",pts,.0024,"#ba7f62","RightHand")
        if cid=="hank":
            for s in (-1,1):
                oval("wood_handle",(-.202+s*.081,.265+s*.016,.080),(.024,.009,.010),"#a87853","RightHand",.2)
        for s in (-1,1):
            if cid in ("archie","didi","nora"):
                oval("rounded_collar",(s*.045,.501,.086),(.047,.020,.014),accent,"Spine2",s*.36)
            else:
                oval("fastener",(s*.068,.442,.119),(.006,.006,.004),"#b69665","Spine1")
        for j in range(7):
            x=(j-3)*.015
            seam("pocket_stitch",[(x,.310-.008*math.cos(x*24),.140),
                                  (x+.006,.311-.008*math.cos(x*24),.140)],.0013,lower,"Spine1")
        for obj in c.parts:
            for v in obj.data.vertices:
                v.co=Vector(fit(v.co/H))*H
            obj.data.update()
    return c
