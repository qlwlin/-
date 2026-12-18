"""Sculpted hair pieces for the nine residents, in head-relative cast units."""
from math import sin, cos, pi, tau
from mathutils import Vector


def dress(cid, hair, trim, egg, rings, put, line):
    # Crown, fringe and nape are cut at different latitudes for each hairstyle.
    front, back, bias, wave, skirt = {
        "nora": (1.08, 2.10, -.12, .06, .025),
        "finn": (.90, 2.01, .18, .12, .005),
        "rose": (1.03, 2.52, -.12, .09, .068),
        "hank": (1.16, 1.97, .12, .04, 0),
        "ada": (.99, 2.29, .09, .025, .012),
        "gwen": (1.08, 2.13, -.16, .04, .010),
        "pip": (1.08, 2.30, .15, .15, .034),
        "archie": (1.14, 2.05, -.18, .13, .013),
        "didi": (1.23, 2.43, 0, .025, .036),
    }[cid]

    def scalp(a, p, lift=0):
        r = sin(p)**.88
        return Vector(((.258+lift)*r*sin(a), .714+(.243+lift)*cos(p),
                       (.214+lift)*r*cos(a)))

    def base(t, a):
        # Reverse the azimuth to match the cast ring builder's winding.
        a = pi/2-a
        f = max(0, cos(a))
        edge = back+(front-back)*f**.65+bias*sin(2*a)+wave*cos(5*a+.5)
        p = .012+(1-t)*edge
        q = scalp(a, p)
        extra = skirt*(1-f)*max(0, -cos(p))
        q.x += extra*sin(a)
        q.z += extra*cos(a)
        q.y -= extra
        return q
    rings("tailored_hairline", base, hair, n=48, m=16)

    # Each panel follows a different arc on the head. Its lenticular section
    # bulges away from the scalp; the tapered tip is rounded, not a paper edge.
    def panel(name, start, end, width, bow=0, tip=.18, lift=.014):
        def section(t, a):
            ease = t*t*(3-2*t)
            az = start[0]*(1-ease)+end[0]*ease+bow*sin(pi*t)
            p = start[1]*(1-t)+end[1]*t
            envelope = (.06*(1-t)+tip*t+.94*sin(pi*t)**.55)
            angle = az + width*envelope*cos(a)/max(.35,sin(p))
            return scalp(angle, p, -.004+lift*envelope*(1-sin(a)))
        rings(name, section, hair, n=12, m=16)

    def curl(name, points, width, depth, col=hair):
        pts=list(map(Vector,points))
        def center(t):
            u=t*(len(pts)-1); i=min(int(u),len(pts)-2); k=u-i
            a,b,c,d=[pts[min(len(pts)-1,max(0,j))] for j in (i-1,i,i+1,i+2)]
            return .5*(2*b+(-a+c)*k+(2*a-5*b+4*c-d)*k*k+(-a+3*b-3*c+d)*k**3)
        def section(t,a):
            v=(center(min(1,t+.001))-center(max(0,t-.001))).normalized()
            side=v.cross(Vector((0,0,1))).normalized()
            normal=v.cross(side)
            r=.025+.975*sin(pi*t)**.56
            return center(t)+r*(width*side*cos(a)-depth*normal*sin(a))
        rings(name,section,col,n=12,m=20)

    def plait(name, sign, x, y, z, length, width):
        for i in range(3):
            pts=[]
            for j in range(25):
                t=j/24; a=t*tau*1.25+i*tau/3
                pts.append((sign*(x+.025*sin(pi*t)+width*cos(a)*(1-.45*t)),
                            y-length*t,z+width*sin(a)*(1-.45*t)))
            curl(name+str(i),pts,width*.91,width*.91)
        egg(name+"_tie",(sign*x,y-length+.012,z),(.024,.015,.023),trim,div=4)
        egg(name+"_tip",(sign*x,y-length-.009,z),(.021,.028,.019),hair,div=4)

    if cid=="nora":  # Tucked fringe and two low woven braids.
        panel("diagonal_bang",(-.56,.38),(.64,1.37),.42,.09)
        panel("short_return",(-.48,.50),(-1.07,1.52),.28)
        for s in (-1,1):
            panel("braid_root",(s*.66,.48),(s*1.83,1.77),.37)
            plait("school_plait",s,.237,.739,-.020,.215,.030)
    elif cid=="finn":  # Wind-lifted forelock above short temples.
        for i in range(3):
            x=i*.048
            curl("windswept_quiff",[(x-.13,.84,.13),(x-.10,.912,.138),
                 (x-.044,.956,.095),(x+.050,.947-i*.010,.064)],.041,.036)
        panel("swept_temple",(-.84,.45),(-1.45,1.60),.25,.15)
        panel("part_line",(.14,.46),(1.25,1.48),.33)
    elif cid=="rose":  # Soft wavy lob with a flower tucked above one ear.
        for s in (-1,1):
            panel("curtain",(s*.10,.36),(s*.89,1.53),.34,-s*.13)
            curl("scalloped_wave",[(s*.147,.879,.106),(s*.22,.817,.096),
                 (s*.238,.747,.086),(s*.213,.682,.099),(s*.237,.613,.061)],.046,.044)
            curl("outer_wave",[(s*.179,.86,-.029),(s*.245,.775,-.059),
                 (s*.229,.697,-.081),(s*.254,.617,-.073),(s*.202,.574,-.07)],.044,.050)
        for j in range(5):
            a=tau*j/5
            egg("blossom",(.209+.021*cos(a),.812+.021*sin(a),.132),
                (.016,.017,.009),trim,div=4)
        egg("pollen",(.209,.812,.141),(.012,.012,.008),"#e0ba75",div=4)
    elif cid=="hank":  # Cropped barber cut, visible below the chef's hat.
        panel("brushed_fringe",(-.95,.76),(.58,1.23),.37,-.03)
        for s in (-1,1):
            panel("trim_sideburn",(s*.87,.89),(s*1.27,1.71),.17)
    elif cid=="ada":  # Centre-parted low chignon clear of spectacle rims.
        for s in (-1,1):
            panel("parted_wing",(s*.045,.32),(s*1.48,1.60),.31,-s*.20)
            panel("combed_return",(s*.62,.32),(s*2.47,1.86),.29)
        egg("low_chignon",(0,.680,-.207),(.113,.071,.072),hair,div=7)
        for j in range(2):
            curl("fold_of_chignon",[(-.087,.672+j*.018,-.216),(-.035,.649+j*.026,-.267),
                 (.034,.657+j*.024,-.268),(.088,.697+j*.014,-.222)],.019,.016)
    elif cid=="gwen":  # High twisted bun with a pair of crossed sewing pins.
        panel("rolled_fringe",(.68,.43),(-.90,1.40),.41,-.18, .26)
        for s in (-1,1):
            panel("updo_sweep",(s*.88,1.48),(s*2.12,.38),.27)
        egg("crown_bun",(.025,.963,-.111),(.099,.092,.083),hair,div=7)
        curl("bun_twist",[(-.064,.958,-.096),(-.031,1.019,-.074),
             (.053,1.030,-.083),(.104,.980,-.113)],.022,.024)
        for s in (-1,1):
            line("hairpin",[(s*.048,.938,-.130),(-s*.108,1.017,-.122)],trim,.005)
            egg("pinhead",(-s*.108,1.017,-.122),(.012,.012,.012),trim,div=4)
    elif cid=="pip":  # Shag: uneven bangs and feathered, kicked-out nape.
        for j,(az,end) in enumerate([(-1.10,1.59),(-.52,1.36),(.02,1.51),(.70,1.27),(1.16,1.69)]):
            panel("choppy_bang",(az-.36,.57+.04*(j%2)),(az,end),.23,.14)
        for s in (-1,1):
            for j in range(2):
                z=.025-.098*j
                curl("flipped_layer",[(s*.190,.837,z),(s*.246,.762,z),
                     (s*.243,.690,z-.009),(s*(.283-.012*j),.666-.028*j,z-.028)],.034,.039)
    elif cid=="archie":  # Little curls spill from the beret, no straight bangs.
        for j in range(9):
            az=-1.62+.40*j
            p=1.17+.22*abs(sin(az))+.07*cos(3*az)
            pts=[scalp(az+da,p+dp,.009+off) for da,dp,off in
                 [(-.19,-.26,0),(-.13,-.08,.009),(.01,.075,.015),(.14,.03,.010),(.15,-.057,.004)]]
            curl("beret_curl",pts,.031,.028)
    elif cid=="didi":  # The reference's blunt panels, long inward tips and clip.
        for j in (-1,0,1):
            panel("blunt_panel",(j*.36-.07,.46),(j*.42,1.33-.025*abs(j)),
                  .263,.035,tip=.70,lift=.017)
        for s in (-1,1):
            curl("face_frame",[(s*.150,.881,.111),(s*.199,.823,.132),
                 (s*.209,.745,.127),(s*.208,.675,.121),(s*.187,.627,.126),
                 (s*.161,.626,.130)],.038,.035)
        line("barrette",[scalp(a,p,.039) for a,p in
                        [(.57,1.09),(.76,1.045),(.74,1.155)]],"#d78088",.007,closed=True)
