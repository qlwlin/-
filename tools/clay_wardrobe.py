"""Cut miniature garments on the existing winter-coat surface (Y up)."""
from math import acos, cos, pi, sin


def tailor(cid, width, coat, lower, accent, put, egg, line):
    ivory, ochre, berry, moss = "#f4e7ce", "#d3af72", "#a85e51", "#71856c"
    bone = "Spine1"

    # Angle zero is centre front. The radius must follow the *same* belly
    # profile as the underlying coat, even on Hank's wider torso.
    def point(a, y, ease=0):
        p = acos((.39-y)/.172)
        t = (p-.012)/(pi-.024)
        r = width*sin(p)**.56*(1.13-.26*t)
        return ((r+ease)*sin(a), y, (.85*r+ease)*cos(a))

    def panel(name, shape, color, ease=.004, nx=14, ny=6):
        verts, faces = [], []
        stride = nx+1
        # Rolled edges sink into the layer beneath. No coincident back face.
        for j in range(ny+1):
            v = j/ny
            for i in range(nx+1):
                u = 2*i/nx-1
                a,y = shape(u,v)
                lip = min(1, i, nx-i, j, ny-j)
                verts.append(point(a,y,ease+.0025*lip))
                if i<nx and j<ny:
                    k=j*stride+i
                    faces.append((k,k+1,k+stride+1,k+stride))
        return put(name,verts,faces,color,bone)

    def piece(name, center, half, lo, hi, color, ease=.004, dip=0):
        def cut(u,v):
            # Round off the two bottom corners of a pocket/bib.
            bottom=lo+.012*abs(u)**4+dip*(1-u*u)
            return center+u*half*(.94+.06*sin(pi*v)),bottom*(1-v)+hi*v
        panel(name,cut,color,ease)

    def seam(name, coords, color, r=.003, ease=.010):
        line(name,[point(a,y,ease) for a,y in coords],color,r,bone)

    def trace(name,curve,color,r=.003,ease=.010,n=16):
        seam(name,[curve(i/n) for i in range(n+1)],color,r,ease)

    def button(a,y,col=ochre,ease=.013):
        egg("covered_button",point(a,y,ease),(.009,.009,.006),col,bone,3)

    def strap(name,start,end,col,w=.065,ease=.005):
        a,y=start;b,z=end
        panel(name,lambda u,v:(a+(b-a)*v+w*u, y+(z-y)*v), col,ease,6,12)

    def welt(a,y,half,col,ease=.016):
        trace("pocket_binding",lambda t:(a+half*(2*t-1),y+.004*(2*t-1)**2),col,.003,ease)

    if cid in ("finn","rose","gwen"):
        # A continuous wrapped apron skirt plus a separately cut bib and ties.
        half={"finn":1.13,"rose":1.38,"gwen":1.22}[cid]
        def hem(u):
            return .267+.034*u*u+(.006*cos(3*pi*u) if cid=="rose" else 0)
        panel("apron_skirt",lambda u,v:(u*half,hem(u)*(1-v)+.402*v),accent,nx=28)
        trace("hem_piping",lambda t:((2*t-1)*half,hem(2*t-1)+.007),
              berry if cid=="rose" else lower,.003,.009,30)
        piece("bib",0,.55,.382,.477,accent)
        for s in (-1,1):
            strap("bib_brace",(s*.42,.454),(s*.69,.532),accent,.075)
            strap("back_brace",(pi+s*.76,.390),(pi-s*.73,.533),accent,.075)
            button(s*.39,.460,ochre)
        panel("waist_tape",lambda u,v:(pi*u,.385+.015*v),coat,.009,36,3)
        if cid=="finn":
            piece("seed_pouch",-.22,.48,.309,.366,lower,.012)
            welt(-.22,.363,.44,ivory)
            seam("pouch_divider",[(-.09,.310),(-.09,.366)],coat,.0025,.019)
        elif cid=="rose":
            piece("petal_pocket",.31,.38,.318,.368,berry,.012,-.010)
            welt(.31,.365,.34,ivory)
            for a,roll in [(-.19,-.58),(-.05,.62)]:
                egg("leaf_applique",point(a,.432,.014),(.009,.018,.005),moss,bone,3,roll)
        else:
            piece("notions_pouch",0,.77,.310,.365,coat,.012)
            for a in (-.28,.24):
                seam("tool_channel",[(a,.312),(a,.365)],accent,.003,.022)
            welt(0,.363,.70,ivory,.021)
            strap("tape_measure",(-.44,.365),(-.51,.286),ochre,.072,.020)
            for j in range(4):
                a=-.45-.013*j;y=.35-.014*j
                seam("measure_mark",[(a-.046,y),(a+.019,y)],coat,.0018,.026)
    elif cid=="hank":
        piece("chef_wrap",0,.94,.339,.505,accent)
        trace("wrap_piping",lambda t:(.42+.26*t,.349+.143*t),lower)
        for a in (-.34,.34):
            for y in (.383,.424,.465): button(a,y,coat)
        panel("half_apron",lambda u,v:(1.31*u,(.266+.020*u*u)*(1-v)+.356*v),ivory,nx=24)
        panel("apron_tie",lambda u,v:(pi*u,.347+.019*v),lower,.009,36,3)
        for s in (-1,1):
            strap("tie_end",(pi+s*.04,.355),(pi+s*.42,.291),lower,.093,.012)
    elif cid=="santa":
        piece("redingote_facing",0,.15,.260,.492,"#893833")
        for y in (.321,.369,.417): button(0,y,ivory)
        for s in (-1,1):
            trace("curved_welt",lambda t:(s*(.51+.42*t),.317+.037*t),ivory,.005)
        trace("coat_back_seam",lambda t:(pi,.280+.215*t),"#893833",.0028,.004)
    elif cid=="ada":
        for s in (-1,1):
            panel("shawl_lapel",lambda u,v:(s*(.10+.69*v)+.15*u,.370+.147*v+.010*u*s),accent)
        for y in (.310,.347,.384): button(.01,y,lower)
        for s in (-1,1):
            piece("cardigan_pocket",s*.84,.28,.310,.355,coat,.007)
            welt(s*.84,.353,.26,accent,.014)
    elif cid=="nora":
        panel("sailor_collar",lambda u,v:(1.27*u,(.409+.081*abs(u))*(1-v)+.520*v),accent)
        trace("collar_braid",lambda t:(1.18*(2*t-1),.418+.079*abs(2*t-1)),berry)
        piece("sailor_back_flap",pi,.8,.420,.515,accent)
        welt(pi,.434,.70,berry,.011)
        for s in (-1,1):
            egg("neckerchief",point(s*.074,.391,.012),(.011,.026,.007),berry,bone,4,-s*.30)
        for y in (.305,.349): button(0,y,lower)
    elif cid=="pip":
        for y in (.340,.399,.456):
            trace("duffle_loop",lambda t:((t-.5)*.57,y+.004*sin(pi*t)),lower,.0035)
            egg("wood_toggle",point(.01,y,.016),(.021,.007,.006),ochre,bone,4,.15)
        for s in (-1,1):
            welt(s*.87,.329,.19,accent,.009)
    elif cid=="archie":
        panel("dungaree_front",lambda u,v:(u*(1.18-.57*v),(.246+.027*u*u)*(1-v)+.443*v),lower)
        for s in (-1,1):
            strap("overall_brace",(s*.45,.423),(s*.71,.530),lower,.106)
            strap("overall_back",(pi+s*.36,.367),(pi+s*.78,.53),lower,.106)
            button(s*.45,.432,ochre)
        piece("kangaroo_pocket",0,.39,.337,.390,accent,.012)
        welt(0,.386,.34,coat,.019)
    elif cid=="didi":
        def cape_edge(a):
            return .422+.022*(1-cos(a))+.008*cos(10*a)
        panel("scalloped_capelet",lambda u,v:(pi*u,cape_edge(pi*u)*(1-v)+.518*v),
              accent,nx=64)
        trace("capelet_binding",lambda t:((2*t-1)*pi,cape_edge((2*t-1)*pi)+.006),
              ivory,.0028,.009,80)
        for s in (-1,1):
            egg("ribbon_loop",point(s*.12,.459,.015),(.022,.013,.008),ivory,bone,4,s*.36)
        button(0,.458,ochre,.022)
        for y in (.323,.373): button(0,y,accent)
