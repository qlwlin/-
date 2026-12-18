"""Y-up portrait sculpture. Dimensions and rig landmarks are fractions of stature."""
from collections import defaultdict
from math import sin, cos, pi, tau, sqrt, exp
import bpy
from mathutils import Vector


def fingers(s):
    # The palm faces diagonally inward: neighbouring fingertips differ in depth as well as x.
    for i,name in enumerate(("Index","Middle","Ring","Pinky")):
        u=(i-1.5)*.015
        x=s*(.233+u*.89); z=.026-u*.58
        length=(.042,.047,.043,.033)[i]
        yield name,[(x,.322,z),(x+s*(i-1.5)*.0018,.322-length*.49,z+.002),
                    (x+s*(i-1.5)*.003,.322-length,z+.008)]
    yield "Thumb",[(s*.210,.354,.036),(s*.202,.344,.044),(s*.199,.333,.052),(s*.200,.323,.055)]


def anatomy():
    out={}
    for side,s in (("Left",1),("Right",-1)):
        for joint,a,b in [
            ("UpLeg",(.072,.301,0),(.077,.157,.004)),("Leg",(.077,.157,.004),(.079,.067,0)),
            ("Foot",(.079,.067,0),(.079,.030,.066)),("ToeBase",(.079,.030,.066),(.079,.027,.10)),
            ("Shoulder",(.025,.536,0),(.135,.536,0)),("Arm",(.135,.536,0),(.186,.442,.005)),
            ("ForeArm",(.186,.442,.005),(.221,.362,.016)),("Hand",(.221,.362,.016),(.232,.322,.026))]:
            out[side+joint]=(None,(s*a[0],*a[1:]),(s*b[0],*b[1:]))
        for name,pts in fingers(s):
            parent=side+"Hand"
            for i,(a,b) in enumerate(zip(pts,pts[1:])):
                joint=side+name+str(i+1);out[joint]=(parent,a,b);parent=joint
    out["Hips"]=(None,(0,.301,0),(0,.339,0))
    out["Spine"]=(None,(0,.339,0),(0,.40,0))
    out["Spine1"]=(None,(0,.40,0),(0,.475,0))
    out["Spine2"]=(None,(0,.475,0),(0,.565,0))
    out["Neck"]=(None,(0,.565,0),(0,.624,0))
    return out


def sculpt(api,H):
    cast=api.Cast("santa",H)
    bins=defaultdict(lambda:[[],[],[],[]])
    red="#b03f38"; seam="#883630"; fur="#f3ede1"; hair="#e8dfd1"; skin="#efc7ab"
    blush="#e7b49e"; lip="#c48175"; brass="#c7a25b"; boot="#803a36"; leather="#583e35"
    def sweep(bone,col,rings):
        verts,faces,uv,colors=bins[bone];off=len(verts);n=len(rings[0]);m=len(rings)
        verts.extend(tuple(H*v for v in p) for ring in rings for p in ring)
        for i in range(m-1):
            for j in range(n):
                k=(j+1)%n;a=off+i*n;b=a+n
                faces.append((a+j,b+j,b+k,a+k))
                uv.extend([(j/n,i/(m-1)),(j/n,(i+1)/(m-1)),((j+1)/n,(i+1)/(m-1)),((j+1)/n,i/(m-1))])
                colors.append(col)
        for end in (0,1):
            seq=list(range(n)) if not end else list(reversed(range(n)))
            faces.append(tuple(off+end*(m-1)*n+j for j in seq))
            uv.extend((.5+.48*cos(tau*j/n),.5+.48*sin(tau*j/n)) for j in seq);colors.append(col)
    def loft(b,col,rows,n=32):
        sweep(b,col,[[(x+rx*cos(tau*j/n),y,z+rz*sin(tau*j/n)) for j in range(n)]
                     for y,rx,rz,x,z in rows])
    def egg(b,col,x,y,z,rx,ry,rz,n=12,m=7,roll=0):
        rings=[]
        for i in range(m+1):
            t=.007+(pi-.014)*i/m;dy=-ry*cos(t);r=sin(t)
            rings.append([(x+rx*r*cos(tau*j/n)*cos(roll)-dy*sin(roll),
                           y+rx*r*cos(tau*j/n)*sin(roll)+dy*cos(roll),z+rz*r*sin(tau*j/n)) for j in range(n)])
        sweep(b,col,rings)
    def tube(b,col,pts,radii,n=7):
        ps=list(map(Vector,pts)); rings=[]
        for i,p in enumerate(ps):
            tangent=(ps[min(i+1,len(ps)-1)]-ps[max(i-1,0)]).normalized()
            ref=Vector((0,0,1)) if abs(tangent.z)<.93 else Vector((0,1,0))
            a=tangent.cross(ref).normalized();d=a.cross(tangent)
            radius=radii if isinstance(radii,float) else radii[i]
            rings.append([p+radius*(a*cos(tau*j/n)+d*sin(tau*j/n)) for j in range(n)])
        sweep(b,col,rings)
    def stroke(b,col,points,r,n=7,steps=8):
        p,q,v=map(Vector,points)
        ts=[i/steps for i in range(steps+1)]
        tube(b,col,[(1-t)**2*p+2*(1-t)*t*q+t*t*v for t in ts],
             [r*(.18+.82*sin(pi*t)**.45) for t in ts],n)
    head="Head";body="Spine1"
    egg("Neck",skin,0,.588,0,.056,.065,.054,22,10)
    loft(body,red,[(y,rx,rz,0,z) for y,rx,rz,z in [
        (.247,.121,.107,.004),(.250,.146,.12,.005),(.269,.157,.129,.008),
        (.33,.172,.141,.012),(.395,.175,.144,.013),(.456,.159,.128,.006),
        (.511,.143,.109,0),(.550,.112,.092,0),(.559,.054,.059,0)]])
    for col,rows in [(fur,[(.247,.14,.117),(.252,.155,.130),(.264,.160,.133),(.278,.156,.13)]),
                     (leather,[(.357,.176,.145),(.361,.178,.147),(.394,.178,.148),(.398,.175,.145)])]:
        loft(body,col,[(y,rx,rz,0,.012) for y,rx,rz in rows])
    for s in (-1,1):
        egg("Spine2",fur,s*.051,.552,.062,.058,.023,.037,16,8,s*.35)
    buckle=[(-.030,.360,.158),(-.030,.394,.158),(-.026,.398,.161),(.026,.398,.161),
            (.030,.394,.158),(.030,.36,.158),(.026,.356,.161),(-.026,.356,.161),(-.030,.360,.158)]
    tube(body,brass,buckle,.0042)
    tube(body,brass,[(0,.375,.164),(.026,.375,.164)],.0024)
    for y,z in [(.439,.146),(.492,.119)]:
        egg(body,brass,0,y,z,.009,.009,.005)
    for side,s in (("Left",1),("Right",-1)):
        def limb(part,col,rows,n=16):
            loft(side+part,col,[(y,rx,rz,s*x,z) for y,rx,rz,x,z in rows],n)
        limb("UpLeg",red,[(.144,.039,.044,.077,.004),(.163,.047,.048,.077,.006),
             (.218,.057,.059,.073,0),(.30,.061,.059,.070,0),(.316,.044,.041,.07,0)])
        limb("Leg",red,[(.063,.032,.033,.079,0),(.115,.043,.046,.080,-.003),(.159,.045,.044,.077,.003),(.17,.037,.038,.077,.005)])
        limb("Foot",boot,[(.015,.051,.079,.079,.023),(.032,.054,.082,.079,.026),
             (.049,.054,.076,.079,.026),(.065,.044,.055,.079,.011),(.097,.042,.043,.079,0)])
        limb("Foot",leather,[(.002,.050,.078,.079,.025),(.006,.056,.085,.079,.024),(.017,.055,.084,.079,.024)])
        limb("Foot","#984942",[(.083,.044,.047,.079,0),(.086,.049,.052,.079,0),(.104,.049,.051,.079,0),(.107,.044,.045,.079,0)])
        stroke(side+"UpLeg",seam,[(s*.049,.178,.043),(s*.071,.164,.054),(s*.105,.165,.039)],.002)
        limb("Arm",red,[(.426,.033,.038,.186,.005),(.447,.043,.047,.182,.005),
             (.504,.053,.054,.155,.002),(.532,.056,.054,.14,0),(.55,.043,.04,.134,0)])
        limb("ForeArm",red,[(.354,.030,.035,.218,.018),(.404,.042,.045,.205,.012),
             (.441,.044,.046,.185,.005),(.457,.036,.039,.183,.004)])
        limb("ForeArm",fur,[(.355,.032,.038,.223,.017),(.358,.038,.042,.221,.017),
             (.379,.041,.043,.214,.015),(.384,.034,.038,.212,.014)])
        egg(side+"Hand",red,s*.231,.341,.024,.030,.035,.020,16,9,s*.24)
        for name,pts in fingers(s):
            for i,(p,q) in enumerate(zip(pts,pts[1:])):
                b=side+name+str(i+1); rad=.0071 if name!="Thumb" else .008
                v=Vector(q)-Vector(p)
                tube(b,red,[Vector(p)-v*.05,Vector(p)+v*.20,Vector(p)+v*.82,Vector(q)+v*.06],
                     [rad*.88,rad,rad*.97,rad*.83],10)
                if i==len(pts)-2:
                    egg(b,red,*q,rad*.86,rad*.86,rad*.86,10,6)
                    egg(b,"#b95046",q[0],q[1]+.003,q[2]+.005,rad*.58,rad*.81,.002,8,5)
    # Jaw, temples and crown are continuous cross-sections, with the widest cheek below the eye.
    profile=[
        (.602,.036,.044,.020),(.611,.077,.083,.016),(.63,.114,.108,.012),
        (.653,.144,.128,.008),(.688,.168,.144,.004),(.729,.179,.152,.001),
        (.774,.178,.151,0),(.813,.172,.146,0),(.848,.15,.127,0),(.878,.108,.097,0),
        (.90,.04,.045,0)]
    def relief(x,y):
        def g(cx,cy,w,h):
            return exp(-((x-cx)/w)**2-((y-cy)/h)**2)
        return (.026*g(0,.751,.018,.039)+.054*g(0,.730,.024,.017)
                +.022*(g(.024,.724,.011,.009)+g(-.024,.724,.011,.009))
                +.013*(g(.105,.717,.037,.024)+g(-.105,.717,.037,.024))
                -.011*(g(.064,.767,.031,.019)+g(-.064,.767,.031,.019))
                +.004*(g(.006,.706,.003,.010)+g(-.006,.706,.003,.010)))
    # A single continuous facial surface: fair the profile between its measured sections.
    rings=[]
    for i in range(65):
        t=i/64*(len(profile)-1);j=min(int(t),len(profile)-2);u=t-j
        controls=[profile[max(0,min(len(profile)-1,j+k))] for k in (-1,0,1,2)]
        y,rx,rz,z=[.5*(2*b+(-a+c)*u+(2*a-5*b+4*c-d)*u*u+(-a+3*b-3*c+d)*u**3)
                   for a,b,c,d in zip(*controls)]
        rings.append([(rx*cos(a),y,z+rz*sin(a)+max(0,sin(a))**4*relief(rx*cos(a),y))
                      for a in [tau*k/120 for k in range(120)]])
    sweep(head,"Face porcelain",rings)
    for s in (-1,1):
        egg(head,skin,s*.173,.725,.001,.033,.045,.028,18,10,s*-.16)
        egg(head,blush,s*.185,.725,.020,.018,.030,.008,14,8)
        stroke(head,skin,[(s*.18,.705,.027),(s*.197,.733,.034),(s*.182,.743,.027)],.004)
        x=s*.064
        egg(head,"#efe1ce",x,.762,.141,.030,.021,.013,22,10)
        egg(head,"#704b36",x,.762,.152,.0185,.0185,.0058,20,10)
        egg(head,"#322923",x,.762,.157,.0115,.0125,.0035,16,8)
        egg(head,"#fff4df",x-.004,.769,.160,.0036,.0036,.0016,10,6)
        for top in (True,False):
            pts=[(x+.030*cos(pi*j/10),.762+(.021 if top else -.017)*sin(pi*j/10),
                  .145+.008*sin(pi*j/10)-s*.005*cos(pi*j/10)) for j in range(11)]
            tube(head,skin if not top else "#d8a58d",pts,[.0015+.0024*sin(pi*j/10) for j in range(11)])
    for s in (-1,1):
        egg(head,"#ae7968",s*.014,.721,.152+relief(s*.014,.721),.004,.0026,.0018)
    stroke(head,lip,[(-.032,.693,.143),(0,.672,.157),(.032,.693,.143)],.005,9,14)
    stroke(head,"#935e51",[(-.033,.694,.145),(0,.680,.160),(.033,.694,.145)],.0021,8,14)
    stroke(head,"#d49584",[(-.027,.693,.146),(0,.685,.160),(.027,.693,.146)],.0034)

    # Sweep a solid lock along a curved guide. Fine tapered ridges follow the *same*
    # varying cross-section so they remain on the lock when it bends or twists.
    def lock(p,q,r,width,depth,channels=7):
        p,q,r=map(Vector,(p,q,r))
        def point(t,a):
            mid=(1-t)**2*p+2*(1-t)*t*q+t*t*r
            tang=(2*(1-t)*(q-p)+2*t*(r-q)).normalized()
            axis=tang.cross(Vector((0,0,1))).normalized();front=axis.cross(tang)
            w=(.025+sin(pi*(.07+.925*t))**.72)
            angle=a+.25*sin(pi*t)
            return mid+w*(width*axis*cos(angle)+depth*front*sin(angle))
        sweep(head,hair,[[point(i/12,tau*j/14) for j in range(14)] for i in range(13)])
        for j in range(channels):
            a=.22+2.63*(j+.5)/channels
            ts=[.025+.94*i/10 for i in range(11)]
            tube(head,fur if j%3 else "#ded3c3",[point(t,a+.06*sin(t*8+j)) for t in ts],
                 [min(.0014,width*.055)*(.1+.9*sin(pi*t)**.68) for t in ts],5)
    for s in (-1,1):
        lock((s*.028,.792,.149),(s*.060,.819,.148),(s*.097,.790,.128),.013,.009,6)
        lock((s*.007,.714,.168),(s*.041,.691,.175),(s*.076,.708,.141),.012,.012,7)
        lock((s*.151,.746,.058),(s*.187,.692,.100),(s*.141,.642,.112),.027,.023)
        lock((s*.128,.707,.099),(s*.161,.660,.135),(s*.104,.619,.126),.033,.026)
        lock((s*.095,.683,.122),(s*.112,.643,.150),(s*.063,.602,.125),.035,.024)
        lock((s*.054,.666,.129),(s*.071,.632,.150),(s*.025,.594,.119),.034,.022)
    lock((0,.659,.134),(.017,.635,.149),(-.002,.589,.118),.037,.022,9)
    # Under-cap hair follows the occiput, including the normally visible player-back view.
    for i in range(13):
        a=pi+i*pi/12
        lock((.167*cos(a),.824,.137*sin(a)),(.196*cos(a),.758,.165*sin(a)),
             (.155*cos(a+.05),.682+.012*cos(3*a),.140*sin(a+.05)),.027,.021,3)
    rows=[(.830,.171,.148,0,0),(.850,.181,.153,0,0),(.903,.157,.139,.012,-.002),
          (.946,.124,.113,.028,-.008),(.980,.085,.080,.062,-.017),(.990,.058,.059,.094,-.021),
          (.979,.037,.042,.125,-.027),(.95,.014,.015,.152,-.030)]
    sweep(head,red,[[(x+rx*(1+.028*sin(6*a+y*16))*cos(a),y+.003*sin(3*a),
                       z+rz*(1+.028*sin(6*a+y*16))*sin(a)) for a in [tau*j/36 for j in range(36)]]
                     for y,rx,rz,x,z in rows])
    loft(head,fur,[(y,rx,rz,0,0) for y,rx,rz in [(.821,.171,.144),(.825,.182,.155),
         (.837,.188,.160),(.857,.188,.16),(.873,.182,.155),(.878,.17,.148)]],40)
    egg(head,fur,.154,.940,-.029,.033,.036,.033,20,12)
    for s in (-1,1):
        egg(head,"#342e2a",s*.050,.891,.136,.049,.032,.013,24,10,s*.10)
        egg(head,"#292726",s*.050,.891,.146,.043,.026,.007,20,10,s*.10)
        egg(head,brass,s*.09,.897,.145,.003,.003,.002,10,6)
        stroke(head,"#342e2a",[(s*.093,.893,.139),(s*.129,.89,.100),(s*.151,.852,.063)],.005)
    stroke(head,"#342e2a",[(-.018,.897,.144),(0,.908,.154),(.018,.897,.144)],.005)
    # Normal map: longitudinal, smoothly meandering parallel filaments, not isotropic grain.
    mat=api.material(hair,.87); n=256
    img=bpy.data.images.new("Combed ivory - directional normal",n,n,alpha=False)
    img.colorspace_settings.name="Non-Color";pix=[]
    for y in range(n):
        v=tau*y/n
        for x in range(n):
            u=tau*x/n
            slope=.33*cos(36*u+1.2*sin(v)+.4*sin(3*v+2*u))+.16*cos(61*u+.8*sin(2*v+u))
            normal=Vector((-slope,.025*sin(v+u),1)).normalized()
            pix.extend([*(.5+.5*f for f in normal),1])
    img.pixels.foreach_set(pix);img.pack()
    tex=mat.node_tree.nodes.new("ShaderNodeTexImage");tex.image=img
    node=mat.node_tree.nodes.new("ShaderNodeNormalMap");node.inputs["Strength"].default_value=.50
    mat.node_tree.links.new(tex.outputs["Color"],node.inputs["Color"])
    mat.node_tree.links.new(node.outputs["Normal"],mat.node_tree.nodes["Principled BSDF"].inputs["Normal"])
    face=api.material(skin,.87).copy()
    face.name="Porcelain - painted cheeks"
    attr=face.node_tree.nodes.new("ShaderNodeVertexColor");attr.layer_name="Tint"
    face.node_tree.links.new(attr.outputs["Color"],face.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    for b,(v,f,uv,cols) in bins.items():
        mesh=bpy.data.meshes.new("Atelier "+b);mesh.from_pydata(v,[],f);mesh.update()
        obj=bpy.data.objects.new("Atelier "+b,mesh);bpy.context.collection.objects.link(obj)
        mats=list(dict.fromkeys(cols))
        for col in mats:
            rough=.32 if col in ("#704b36","#322923","#292726") else .87
            mesh.materials.append(face if col=="Face porcelain" else api.material(col,rough))
        if b=="Head":
            tint=mesh.color_attributes.new(name="Tint",type="FLOAT_COLOR",domain="POINT")
            colors=[(1,1,1,1)]*len(v)
            ivory,pink=api.srgb(skin),api.srgb("#e4a08c")
            for indices,col in zip(f,cols):
                if col!="Face porcelain":continue
                for idx in indices:
                    x,y,z=(a/H for a in v[idx])
                    blend=.62*exp(-((abs(x)-.109)/.031)**2-((y-.718)/.020)**2) if z>0 else 0
                    colors[idx]=(*[k+(l-k)*blend for k,l in zip(ivory,pink)],1)
            tint.data.foreach_set("color",[k for rgba in colors for k in rgba])
        mesh.uv_layers.new().data.foreach_set("uv",[k for pair in uv for k in pair])
        for poly,col in zip(mesh.polygons,cols):
            poly.material_index=mats.index(col);poly.use_smooth=True
        obj["bind"]=b;cast.add(obj)
    api.sunglasses(cast,.18*H,.750*H)
    return cast
