"""Portrait profiles and shared rig-space measurements for Apple Town residents."""
from math import sin, cos, pi, tau, exp, sqrt, acos
from mathutils import Vector
from santa_atelier import fingers

# Jaw width, eye spacing, eye aperture, nose projection, smile, hair part and iris.
PROFILES = {
    "nora":  (.97,.078,.021,.029,.005,-.52,"#785741"),
    "finn":  (1.07,.081,.016,.045,.006,.75,"#59624d"),
    "rose":  (.94,.078,.019,.034,.009,-.87,"#785741"),
    "hank":  (1.10,.084,.016,.048,.011,.58,"#6c4833"),
    "ada":   (.98,.080,.016,.037,.007,-.76,"#51483c"),
    "gwen":  (1.02,.076,.020,.032,.010,.35,"#796344"),
    "pip":   (.96,.077,.020,.025,.007,1.05,"#5d695b"),
    "archie":(1.04,.080,.021,.028,.015,-1.02,"#895c39"),
    "didi":  (1.01,.075,.022,.021,.006,.24,"#68503f"),
}


def fit(point):
    x,y,z=point
    # Single monotone map for meshes, accessory sockets and armature pivots alike.
    knots=((0,0),(.10,.13),(.20,.28),(.34,.389),(.52,.559),(.96,.975),(1.2,1.185))
    for (a,b),(c,d) in zip(knots,knots[1:]):
        if y<=c:break
    yy=b+(y-a)*(d-b)/(c-a)
    narrow=1-.16*min(1,max(0,(y-.51)/.12))
    return x*narrow,yy,z*narrow


def digits(s):
    for name,pts in fingers(s):
        yield name,[Vector((x-s*.029,y-.074,z+.008)) for x,y,z in pts]


def portrait(cid,shell,oval,seam,hair,skin):
    jaw,spacing,eye,nose,smile,part,iris=PROFILES[cid]
    cy=.728
    def shape(y):
        p=acos(max(-1,min(1,(cy-y)/.222)))
        w=max(.002,sin(p))**.84*(1.04-.07*p/pi)
        return .252*w*(1+(jaw-1)*exp(-((y-.645)/.067)**2)),.216*w
    def relief(x,y):
        def g(dx,dy,w,h):return exp(-((x-dx)/w)**2-((y-dy)/h)**2)
        return (nose*g(0,.697,.025,.019)+nose*.53*g(0,.716,.017,.046)
                +.012*(g(.024,.695,.011,.011)+g(-.024,.695,.011,.011))
                +.014*(g(.114,.696,.044,.032)+g(-.114,.696,.044,.032))
                -.009*(g(spacing,.743,.038,.026)+g(-spacing,.743,.038,.026)))
    def front(x,y):
        w,d=shape(y);f=sqrt(max(0,1-(x/w)**2))
        return f*d+f**4*relief(x,y)
    def face(t,a):
        y=cy-.222*cos(.004+(pi-.008)*t);w,d=shape(y);x=w*cos(a)
        return x,y,d*sin(a)+max(0,sin(a))**4*relief(x,y)
    shell("porcelain_face",face,skin,"Head",54,104)
    for s in (-1,1):
        x=s*spacing;y=.746;z=front(x,y)
        oval("sclera",(x,y,z),(.031,eye,.012),"#f4e6d3")
        oval("iris",(x,y,z+.011),(.017,eye*.86,.005),iris,rough=.39)
        oval("pupil",(x,y,z+.015),(.010,eye*.57,.003),"#302b27",rough=.34)
        oval("catchlight",(x-.0035,y+.005,z+.018),(.0034,.0034,.0014),"#fff7e6")
        for upper in (True,False):
            pts=[]
            for j in range(7):
                a=j*pi/6;dx=.031*cos(a)
                pts.append((x+dx,y+(eye if upper else -eye*.84)*sin(a),z+.003+.005*sin(a)-s*.20*dx))
            seam("lid",pts,.0029 if upper else .0021,hair if upper else "#dcaf98")
        brow=[(x+s*dx,.780+dy,front(x+s*dx,.780+dy)+.003) for dx,dy in [(-.025,0),(-.004,.008),(.024,.002)]]
        seam("brow",brow,.0042,hair)
        oval("ear",(s*.245,.710,-.002),(.035,.045,.032),skin)
        oval("concha",(s*.258,.709,.023),(.018,.024,.007),"#e2b49e")
        seam("helix",[(s*.252,.693,.028),(s*.266,.71,.031),(s*.254,.729,.027)],.0035,skin)
        oval("nostril",(s*.016,.691,front(s*.016,.691)),(.004,.0023,.002),"#bd8b78")
        if cid in ("nora","archie","gwen","finn"):
            for j in range(3):
                xx=s*(.092+j*.012);yy=.702+.004*sin(j*3+s)
                oval("freckle",(xx,yy,front(xx,yy)),(.0023,.0021,.0019),"#cc9c80")
    for dy,w,col in [(-.004,.0036,"#d69686"),(0,.0019,"#9d6b60")]:
        pts=[]
        for j in range(7):
            t=(j-3)/3;x=.034*t;y=.662+smile*t*t+dy
            pts.append((x,y,front(x,y)+.003))
        seam("smile",pts,w,col)


def groom(cid,shell,hair):
    part=PROFILES[cid][5]
    long=cid in ("nora","rose","ada")
    waves={"hank":11,"gwen":10,"pip":9,"didi":13}.get(cid,15)
    def cap(t,a):
        front=max(0,sin(a))
        edge=2.38+(.19 if long else -.20)-1.39*front**1.5+.15*sin(3*a+part)*front
        p=.012+(1-t)*edge
        flow=a+part*(1-t)*.74+.045*sin(3*p+part)
        body=sin(p)**.84
        relief=sin(p)*(.005*cos(waves*flow)+.0015*cos(3*waves*flow))
        return ((.264+relief)*body*cos(a),.733+(.239+relief)*cos(p),(.229+relief)*body*sin(a)-.004)
    shell("sculpted_hair",cap,hair,"Head",37,132)
    # Tapered overlapping locks with fluting following each bent guide, not world axes.
    def lock(p,q,r,width,depth):
        p,q,r=map(Vector,(p,q,r))
        def sample(t,a):
            mid=(1-t)**2*p+2*(1-t)*t*q+t*t*r
            tangent=((1-t)*(q-p)+t*(r-q)).normalized()
            side=tangent.cross(Vector((0,0,1))).normalized();normal=side.cross(tangent)
            w=(.015+sin(pi*(.023+.975*t))**.68)
            a+=.24*sin(pi*t);ridge=1+.064*cos(10*a+.42*sin(4*t))
            return mid+w*ridge*(width*side*cos(a)+depth*normal*sin(a))
        shell("combed_lock",sample,hair,"Head",16,48)
    for j in range(5):
        t=(j-2)/2;x=.184*t
        lock((x*.52+part*.071,.946-.029*t*t,.073),
             (x+part*.064,.892,.185-.054*t*t),
             (x-part*.019,.810+.028*cos(3*t+part),.202-.072*t*t),
             .043+.012*(1-abs(t)),.024)
    if long or cid=="gwen":
        for s in (-1,1):
            for j in range(3):
                z=.026-.056*j
                lock((s*.198,.858,z),(s*(.276-j*.013),.743,z+.044),
                     (s*(.221-.018*j),(.57 if cid in ("nora","rose") else .686)+j*.016,z+.017),.038,.030)
