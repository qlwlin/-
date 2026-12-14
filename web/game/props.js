import * as T from "./vendor/three.module.min.js";
import {mergeGeometries} from "./vendor/utils/BufferGeometryUtils.js";

// Construction happens once per design. Clones share baked geometry and materials.
const library = new Map(), materials = new Map(), grains = new Map();
const tau = Math.PI * 2;
const surfaces = {
  oak:[0xac7952,.73,0,"grain"], edge:[0x754c36,.79,0,"grain"], paper:[0xceab78,.95,0,"pulp"],
  cream:[0xf0dfbd,.93,0,"pulp"], wool:[0xa8494d,.96,0,"knit"], sage:[0x779183,.95,0,"knit"],
  linen:[0xd7c4ab,.96,0,"knit"], brass:[0xc79a52,.40,.65], iron:[0x49464a,.43,.56],
  lens:[0x30393a,.19,.13], clay:[0xb77958,.88,0,"pulp"], soil:[0x544336,.99,0,"pulp"],
  leaf:[0x627e59,.73,0], berry:[0xb95050,.56,0], jade:[0x6c948d,.39,0],
  ochre:[0xd3a059,.43,0], chalk:[0xffedd8,.85,0], glass:[0xb9d8d6,.15,.08],
  bulb:[0xffcd82,.32,.06], cord:[0x4d6155,.87,0], biscuit:[0xb68456,.91,0,"pulp"]
};
function grain(kind) {
  if(grains.has(kind)) return grains.get(kind);
  const n=64, data=new Uint8Array(n*n*4);
  for(let y=0;y<n;y++) for(let x=0;x<n;x++){
    const u=x/n*tau,v=y/n*tau;
    const a=kind==="grain"?Math.sin(9*v+1.4*Math.sin(u)+.5*Math.cos(2*u)):
      kind==="knit"?Math.cos(12*u)*Math.cos(8*v)+.45*Math.sin(16*v+Math.sin(12*u)):
      Math.sin(15*u+3*Math.cos(7*v))*Math.sin(19*v+Math.sin(5*u));
    const i=(y*n+x)*4; data.fill(128+Math.round(62*a),i,i+3); data[i+3]=255;
  }
  const tex=new T.DataTexture(data,n,n);tex.wrapS=tex.wrapT=T.RepeatWrapping;
  tex.minFilter=T.LinearMipmapLinearFilter;tex.magFilter=T.LinearFilter;tex.generateMipmaps=true;
  tex.needsUpdate=true;grains.set(kind,tex);return tex;
}
function surface(key) {
  if(!materials.has(key)){
    const [color,roughness,metalness,texture]=surfaces[key];
    const m=new T.MeshStandardMaterial({color,roughness,metalness});m.name=key;
    if(texture){m.bumpMap=grain(texture);m.bumpScale=texture==="knit"?.0018:.0009;}
    if(key==="bulb"){m.emissive.setHex(0xe49446);m.emissiveIntensity=.45;}
    if(key==="glass"){m.transparent=true;m.opacity=.43;m.depthWrite=false;m.side=T.DoubleSide;}
    materials.set(key,m);
  }
  return materials.get(key);
}
function build(id) {
  const bins=new Map(),root=new T.Group();root.name="crafted_"+id;
  function add(g,key,x,y,z,s=[1,1,1],r=[0,0,0]){
    g.scale(...s);g.applyMatrix4(new T.Matrix4().makeRotationFromEuler(new T.Euler(...r)));g.translate(x,y,z);
    const geom=g.index?g.toNonIndexed():g;
    if(!bins.has(key))bins.set(key,[]);bins.get(key).push(geom);
    if(geom!==g)g.dispose();
  }
  const oval=(k,x,y,z,a,b,c,r=0)=>add(new T.SphereGeometry(1,20,12),k,x,y,z,[a,b,c],[0,0,r]);
  const box=(k,x,y,z,a,b,c,r=0)=>add(new T.BoxGeometry(a,b,c),k,x,y,z,[1,1,1],[0,0,r]);
  const cyl=(k,x,y,z,top,base,h)=>add(new T.CylinderGeometry(top,base,h,32),k,x,y,z);
  const rim=(k,x,y,z,rad,w)=>add(new T.TorusGeometry(rad,w,8,32),k,x,y,z,[1,1,1],[Math.PI/2,0,0]);
  const line=(k,points,w)=>add(new T.TubeGeometry(new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p))),Math.max(12,points.length*3),w,7,false),k,0,0,0);
  function parcel(){
    box("paper",0,.13,0,.43,.26,.32);box("oak",0,.26,0,.432,.012,.018);
    for(const x of [-.14,.14]){box("linen",x,.266,0,.014,.009,.324);box("linen",x,.134,.162,.014,.26,.006);}
    box("cream",-.05,.17,.165,.135,.073,.006,-.12);
    for(let i=0;i<3;i++)box("edge",-.06,.18-i*.012,.169,.064-i*.009,.003,.002,-.12);
  }
  function button(x,y,z,k){
    const shape=new T.Shape();shape.absarc(0,0,.062,0,tau,false);
    for(const a of [-.013,.013])for(const b of [-.013,.013]){
      const p=new T.Path();p.absarc(a,b,.0065,0,tau,true);shape.holes.push(p);
    }
    add(new T.ExtrudeGeometry(shape,{depth:.009,bevelThickness:.002,bevelSize:.002,bevelSegments:2,curveSegments:12}),k,x,y,z,[1,1,1],[-Math.PI/2,0,0]);
    rim(k,x,y+.011,z,.052,.0025);
  }
  function strand(k,x,y,z,rad,turns,axis){
    const pts=Array.from({length:turns*14+1},(_,i)=>{
      const t=i/(turns*14),a=t*tau*turns;
      return axis?[x+(t-.5)*.32,y+rad*Math.cos(a),z+rad*Math.sin(a)]:
        [x+rad*Math.cos(a),y+t*.12,z+rad*Math.sin(a)];
    });line(k,pts,.004);
  }
  function flower(x,y,z,k){
    line("leaf",[[0,.18,0],[x*.65,y-.06,z*.55],[x,y,z]],.005);
    for(let i=0;i<6;i++){const a=tau*i/6;oval(k,x+.024*Math.cos(a),y+.018*Math.sin(a),z,.020,.017,.012,a);}
    oval("ochre",x,y,z+.012,.014,.013,.009);
  }
  function star(k,x,y,z,rad,depth){
    const sh=new T.Shape();
    for(let i=0;i<10;i++){const a=Math.PI/2+i*Math.PI/5,r=i%2?rad*.50:rad;
      sh[i?"lineTo":"moveTo"](Math.cos(a)*r,Math.sin(a)*r);}
    sh.closePath();add(new T.ExtrudeGeometry(sh,{depth,bevelSize:.003,bevelThickness:.002,bevelSegments:2}),k,x,y,z,[1,1,1],[-Math.PI/2,0,0]);
  }
  switch(id){
    case "glasses":
      for(const s of [-1,1]){
        oval("iron",s*.089,.061,0,.090,.060,.016,s*.09);
        oval("lens",s*.089,.062,.011,.080,.050,.012,s*.09);
        line("iron",[[s*.167,.076,0],[s*.173,.075,-.058],[s*.152,.020,-.137]],.007);
        oval("brass",s*.161,.078,.013,.005,.005,.004);
      }
      line("iron",[[-.022,.078,0],[0,.091,0],[.022,.078,0]],.008);break;
    case "thread":
      for(const [x,z,k] of [[-.07,.01,"wool"],[.076,-.032,"sage"]]){
        cyl("oak",x,.092,z,.050,.05,.174);
        for(const y of [.013,.171])cyl("oak",x,y,z,.067,.067,.022);
        cyl(k,x,.092,z,.056,.056,.133);strand(k,x,.033,z,.056,12,false);
      }line("wool",[[-.12,.04,.02],[-.15,.009,.092],[-.066,.009,.117],[-.02,.009,.088]],.004);break;
    case "buttons":
      box("cream",0,.009,0,.29,.017,.19);
      button(-.071,.021,.015,"jade");button(.064,.022,-.024,"ochre");button(.075,.037,.052,"berry");break;
    case "socks":
      for(let i=0;i<3;i++){
        const x=(i-1)*.075,k=["sage","wool","linen"][i];
        oval(k,x,.071,-.015,.050,.074,.043,-.18);
        oval(k,x+.021,.038,.033,.059,.035,.061);
        cyl("linen",x-.009,.133,-.015,.052,.050,.032);
        rim(k,x-.009,.146,-.015,.050,.004);
      }break;
    case "cotton":
      cyl("linen",0,.058,0,.116,.094,.114);rim("edge",0,.111,0,.113,.006);
      for(let i=0;i<8;i++){const a=i*2.4,r=i<6?.07:.025;
        oval("chalk",r*Math.cos(a),.122+.024*(i%3),r*Math.sin(a),.054,.053,.050);}
      break;
    case "paint":
      for(let i=0;i<3;i++){const x=(i-1)*.094,k=["jade","ochre","berry"][i];
        cyl(k,x,.052,0,.042,.044,.096);cyl("cream",x,.052,0,.0445,.0445,.040);
        cyl("iron",x,.109,0,.046,.046,.018);rim(k,x,.118,0,.034,.003);
        oval(k,x,.054,.045,.012,.012,.002);}
      break;
    case "coin":
      for(let i=0;i<4;i++){const x=i===3?.068:0,z=i===3?.033:0,y=i===3?.007:.007+i*.009;
        cyl("brass",x,y,z,.050,.050,.010);rim("ochre",x,y+.006,z,.044,.002);
        star("ochre",x,y+.007,z,.021,.001);}
      break;
    case "flowerpots":
      cyl("clay",0,.085,0,.108,.079,.157);cyl("clay",0,.163,0,.118,.118,.031);
      cyl("soil",0,.181,0,.104,.104,.010);
      for(let i=0;i<6;i++){const a=i*2.4,x=.073*Math.cos(a),z=.053*Math.sin(a);
        oval("leaf",x*.65,.234,z*.6,.024,.053,.015,-x*8);
        flower(x,.299+.042*Math.sin(i*1.8),z,["chalk","berry","linen"][i%3]);}break;
    case "cardboard":parcel();break;
    case "scraps":{
      const pts=[[-.18,.090,-.03],[-.10,.071,.015],[0,.065,0],[.095,.064,-.045],[.175,.082,-.065]];
      line("cream",pts,.005);
      for(let i=0;i<4;i++){
        const [x,y,z]=pts[i], [u,v,w]=pts[i+1],g=new T.BufferGeometry();
        const verts=[x,y,z,u,v,w,(x+u)/2,.005,(z+w)/2+.063];
        g.setAttribute("position",new T.Float32BufferAttribute([...verts,...verts.slice(6),...verts.slice(3,6),...verts.slice(0,3)],3));
        g.setAttribute("uv",new T.Float32BufferAttribute([0,1,1,1,.5,0,.5,0,1,1,0,1],2));g.computeVertexNormals();
        add(g,["wool","sage","ochre","linen"][i],0,0,0);
      }break;}
    case "cloth":
      for(let i=0;i<2;i++){
        const z=(i-.5)*.095,y=.056,k=["wool","sage","linen"][i];
        add(new T.CylinderGeometry(.052,.052,.32,28),k,0,y,z,[1,1,1],[0,0,Math.PI/2]);
        for(const x of [-.163,.163])add(new T.TorusGeometry(.033,.004,6,26),"linen",x,y,z,[1,1,1],[0,Math.PI/2,0]);
        strand("cream",0,y,z,.052,2,true);
      }break;
    case "lights":{
      const pts=Array.from({length:50},(_,i)=>{const a=i*.32;return [.134*Math.cos(a),.031+i*.0014,.097*Math.sin(a)];});
      line("cord",pts,.007);
      for(let i=2;i<49;i+=4){const [x,y,z]=pts[i];
        cyl("brass",x,y+.012,z,.013,.013,.025);
        oval(i%3?"bulb":"berry",x,y+.044,z,.018,.028,.018);}
      break;}
    case "card":
      box("cream",0,.010,0,.259,.016,.155);
      line("paper",[[-.126,.021,-.069],[-.063,.022,-.006],[0,.022,.045],[.063,.022,-.006],[.126,.021,-.069]],.0026);
      oval("berry",0,.026,.034,.027,.007,.024);star("ochre",0,.032,.034,.013,.002);
      box("sage",.091,.020,-.045,.036,.003,.038);
      break;
    case "book":
      box("wool",0,.011,0,.246,.016,.175);box("cream",0,.027,0,.236,.020,.168);
      box("sage",0,.043,0,.246,.009,.175);
      box("brass",-.077,.050,0,.009,.004,.175);star("brass",.028,.051,0,.042,.002);break;
    case "puppets":
      for(let i=0;i<3;i++){
        const x=(i-1)*.112,k=["wool","sage","linen"][i];
        oval(k,x,.085,0,.051,.081,.046,i===0?.12:0);
        oval(k,x,.162,.014,.055,.050,.054);
        for(const s of [-1,1])oval("iron",x+s*.020,.173,.063,.006,.007,.003);
        oval("ochre",x,.151,.065,.010,.008,.007);
        for(let j=0;j<3;j++)line("linen",[[x-.018+j*.014,.195,-.010],[x-.022+j*.015,.222,.003],[x-.031+j*.015,.227,.008]],.0035);
      }break;
    case "raw_tray":
      box("iron",0,.010,0,.34,.020,.24);
      for(const x of [-.168,.168])box("iron",x,.022,0,.009,.021,.24);
      for(const z of [-.118,.118])box("iron",0,.022,z,.34,.021,.009);
      for(const x of [-.095,0,.095])star("biscuit",x,.023,.004,.041,.008);
      break;
    case "cookies":
      cyl("jade",0,.013,0,.154,.134,.023);rim("cream",0,.026,0,.144,.004);
      for(let i=0;i<3;i++){const a=tau*i/3,x=.076*Math.cos(a),z=.066*Math.sin(a);
        star("biscuit",x,.028,z,.062,.014);star("chalk",x,.045,z,.040,.003);}break;
    case "glass":
      add(new T.LatheGeometry([[.001,.008],[.053,.008],[.064,.154],[.059,.154],[.048,.019],[.001,.019]].map(([x,y])=>new T.Vector2(x,y)),32),"glass",0,0,0);
      rim("glass",0,.155,0,.062,.003);break;
    case "pliers":
      for(const s of [-1,1]){
        line("iron",[[s*.017,.015,-.111],[s*.031,.015,-.076],[0,.016,0],[s*.051,.017,.080]],.009);
        line("wool",[[s*.029,.017,.050],[s*.054,.017,.087],[s*.062,.017,.136]],.014);
      }cyl("brass",0,.025,0,.016,.016,.011);break;
    default:throw Error("Unknown prop: "+id);
  }
  for(const [k,list] of bins){
    const geo=mergeGeometries(list);for(const g of list)g.dispose();
    const part=new T.Mesh(geo,surface(k));part.name=id+"_"+k;root.add(part);
  }
  root.scale.setScalar(1.5);
  return root;
}
const designs={glasses:"glasses",thread:"thread",socks:"socks",cotton:"cotton",paint:"paint",
  buttons:"buttons",coin_counter:"coin",coin_drawer:"coin",well:"coin",flowerpots:"flowerpots",
  cardboard:"cardboard",scraps:"scraps",lightbox:"lights",diary:"book",book:"book",pliers:"pliers",
  glass:"glass",bed_glass:"glass",wrapping:"card",tray:"cookies"};
export function propKey(obj,p) {
  if(obj.id==="dropped")return p.dropped?.item;
  if(obj.id==="tray")return p.bake_step===3?"raw_tray":null;
  if(obj.id==="cookie_table")return p.prepared?.cookies?"cookies":null;
  if(obj.id==="puppet_stage")return p.prepared?.puppets?"puppets":null;
  if(obj.id==="bedside")return p.card_placed?"card":null;
  if((obj.id==="cardboard"||obj.id==="lightbox") &&
    [p.carrying,p.dropped?.item].includes(designs[obj.id]))return null;
  return designs[obj.id];
}
export function makeProp(id){
  if(!library.has(id))library.set(id,build(id));
  return library.get(id).clone();
}
