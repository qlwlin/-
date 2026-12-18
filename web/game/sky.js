import * as T from "./vendor/three.module.min.js";

// Story phases remain authoritative for quests. Only the sky and ambient music
// follow the free clock, so a natural midnight never locks a shop or skips a task.
const hours = {morning:8.5, afternoon:14, dusk:17.35, night:21.75, christmas:8};
export class TownClock {
  constructor() {
    this.hour = hours.morning;
    this.phase = null;
  }
  sync(progress, reset=false) {
    const phase = progress.phase;
    if (this.phase === phase && !reset) return;
    const start = hours[phase] ?? hours.morning;
    this.transition = this.phase && !reset ? (start-this.hour+36)%24-12 : 0;
    if (!this.transition) this.hour = start;
    this.phase = phase;
    this.last = performance.now();
  }
  advance(now, duration, ending) {
    const dt = Math.max(0, (now-this.last)/1000);
    this.last = now;
    if (this.transition) {
      const step = this.transition*(1-Math.exp(-dt*3.4));
      this.transition -= step;
      this.hour = (this.hour + step + 24)%24;
      if (Math.abs(this.transition)<.005) {
        this.hour = hours[this.phase];
        this.transition = 0;
      }
    } else if (!this.locked(ending)) {
      this.hour = (this.hour + dt*24/duration)%24;
    }
  }
  locked(ending) {
    return this.phase==="night" || this.phase==="dusk" || (this.phase==="christmas" && !ending);
  }
  period(ending) {
    if (this.locked(ending) || this.transition) return this.phase;
    return this.hour<5.5 || this.hour>=19.5 ? "night" : this.hour<12 ? "morning" :
      this.hour<16.75 ? "afternoon" : "dusk";
  }
}

const output = "\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n";
const smooth = T.MathUtils.smoothstep;
const palette = [
  // hour, zenith, horizon, key, fill, light strength, hemisphere, exposure
  [0,   0x07143c,0x475b88,0xa7caff,0x829edc, .72,.54,.88],
  [4.5, 0x111b4c,0x556592,0xbdcbff,0x91a9e4, .73,.55,.88],
  [5.6, 0x454879,0xf59993,0xffba99,0xa7acda, 1.1,.78,.98],
  [6.6, 0x7794c7,0xffbc86,0xffc18a,0xe6deea, 1.95,1.04,1.02],
  [9,   0x4c93d0,0xffecd1,0xffedc9,0xdceaff, 2.5,1.26,1],
  [12,  0x3982c7,0xd6efff,0xfff4df,0xddefff, 2.7,1.28,.98],
  [15.5,0x5387c4,0xffe3b6,0xffdba3,0xd4e6ff, 2.6,1.2,.98],
  [17.3,0x545489,0xff995f,0xff9d53,0xc6c3e5, 2.1,.98,1.02],
  [18.1,0x323363,0xff7360,0xff8f55,0xb5afdf, 1.5,.81,1],
  [19,  0x191f54,0x9f6892,0xcebded,0x929edc, .89,.61,.92],
  [20,  0x0c1945,0x50618a,0xadcfff,0x889fde, .76,.56,.88],
  [24,  0x07143c,0x475b88,0xa7caff,0x829edc, .72,.54,.88]
].map(([hour,top,haze,key,fill,power,ambient,exposure])=>({
  hour,top:new T.Color(top),haze:new T.Color(haze),key:new T.Color(key),
  fill:new T.Color(fill),power,ambient,exposure
}));

const skyFragment = `
varying vec3 ray;
uniform vec3 top,haze,sun,moon;
uniform float night,clock;
float band(vec2 p, float h, float t, float shift){
  float s=p.x*3.5+p.y*2.2+shift;
  float bend=.085*sin(s+t)+.05*sin(2.9*s-t*.8)+.022*sin(6.*s+t);
  float y=h-(.29+shift*.028+bend);
  float fringe=s+.09*sin(5.*s+t)+.16*sin(2.*s-t);
  float ripples=.73+.15*sin(fringe*34.+t*3.)+.12*sin(fringe*91.-t*4.);
  float edge=smoothstep(-.025,.012,y)*exp(-max(0.,y)*9.);
  return ripples*edge*(.68+.32*cos(s*1.7+t));
}
void main(){
  vec3 d=normalize(ray);
  float h=d.y;
  vec3 c=mix(haze,top,smoothstep(-.04,.67,h));
  float sunset=1.-smoothstep(.02,.42,abs(sun.y));
  float a=max(dot(d,sun),0.);
  vec3 sunlight=mix(vec3(1.,.92,.65),vec3(1.,.34,.066),sunset);
  float disk=smoothstep(.99838,.99867,a);
  float halo=.17*pow(a,9.)+.5*pow(a,58.)+1.4*pow(a,520.);
  c+=smoothstep(-.17,.025,sun.y)*(sunlight*halo+vec3(6.,4.6,2.5)*disk);
  c+=sunset*vec3(.58,.12,.042)*exp(-abs(h-.09)*7.)*(.24+.76*pow(a,3.));
  if(night>.002 && h>0.){
    float t=clock*.19;
    float f=band(d.xz,h,t,0.);
    float g=band(vec2(d.z,-d.x),h,t*.76,4.7);
    vec3 glow=mix(vec3(.024,.91,.48),vec3(.033,.33,.83),smoothstep(.26,.55,h));
    vec3 curtain=glow*f+vec3(.38,.15,.92)*g*.57;
    float m=max(dot(moon,d),0.);
    c+=night*(curtain*smoothstep(.04,.22,h)+vec3(.55,.72,1.)*(.23*pow(m,28.)+.6*pow(m,330.)));
  }
  gl_FragColor=vec4(c,1.);${output}
}`;

function stars(uniforms) {
  const positions=[];
  const count=1700;
  for(let i=0;i<count;i++){
    const y=(i+.5)/count, r=Math.sqrt(1-y*y);
    const a=i*2.399963+Math.sin(i*65.1)*.17;
    positions.push(Math.cos(a)*r,y,Math.sin(a)*r);
  }
  const geometry=new T.BufferGeometry();
  geometry.setAttribute("position",new T.Float32BufferAttribute(positions,3));
  const points=new T.Points(geometry,new T.ShaderMaterial({
    uniforms, transparent:true,depthWrite:false, blending:T.AdditiveBlending,
    vertexShader:`uniform float night,clock,pixels;varying float strength;
      void main(){
        float seed=fract(sin(dot(position,vec3(33.,7.,46.)))*1345.7);
        strength=night*(.29+.7*seed)*(.72+.28*sin(clock*(1.+seed)+seed*322.))*smoothstep(.03,.23,position.y);
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position*295.,1.);
        gl_PointSize=clamp(pixels/780.,.75,2.)*(2.4+seed*2.+step(.955,seed)*7.);
      }`,
    fragmentShader:`varying float strength;
      void main(){
        vec2 p=abs(gl_PointCoord-.5)*2.;
        float glow=exp(-dot(p,p)*5.)+.53*exp(-min(p.x,p.y)*23.)*(1.-max(p.x,p.y));
        gl_FragColor=vec4(.88,.95,1.,strength*glow);${output}
      }`
  }));
  points.renderOrder=-97;
  points.frustumCulled=false;
  return points;
}

export class WinterSky extends T.Group {
  constructor(fog,key,fill,clock) {
    super();
    this.key=key; this.fill=fill;
    this.u={top:{value:new T.Color()},haze:{value:fog.color},sun:{value:new T.Vector3()},
      moon:{value:new T.Vector3()},clock,night:{value:0},pixels:{value:720}};
    const dome=new T.Mesh(new T.SphereGeometry(310,48,24),new T.ShaderMaterial({
      side:T.BackSide,depthWrite:false,uniforms:this.u,
      vertexShader:`varying vec3 ray;
        void main(){ray=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
      fragmentShader:skyFragment
    }));
    dome.renderOrder=-100;
    this.stars=stars(this.u);
    this.add(dome,this.stars);
  }
  load(model) {
    if(this.moon) return;
    this.moon=model.getObjectByName("WinterMoon");
    this.moon.scale.setScalar(14);
    this.moon.traverse(obj=>{
      if(!obj.isMesh) return;
      obj.material=new T.MeshBasicMaterial({color:obj.material.color.clone().multiplyScalar(1.55),
        transparent:true, fog:false});
      obj.renderOrder=-96;
    });
    this.clouds=new T.Group();
    this.add(this.moon,this.clouds);
    const mat=new T.ShaderMaterial({
      uniforms:this.u, transparent:true,depthWrite:false,
      vertexShader:`varying vec3 n; varying vec3 ray;
        void main(){
          n=normalize(mat3(modelMatrix)*mat3(instanceMatrix)*normal);
          vec4 local=instanceMatrix*vec4(position,1.);
          ray=mat3(modelMatrix)*local.xyz;
          gl_Position=projectionMatrix*modelViewMatrix*local;
        }`,
      fragmentShader:`varying vec3 n; varying vec3 ray; uniform vec3 sun,haze; uniform float night;
        void main(){
          vec3 normal=normalize(n);
          float shine=.48+.35*normal.y+.17*dot(normal,sun);
          float warm=1.-smoothstep(.05,.5,abs(sun.y));
          vec3 base=mix(vec3(.55,.69,.91),vec3(.64,.28,.3),warm);
          vec3 light=mix(vec3(1.7,1.7,1.65),vec3(2.,1.1,.56),warm);
          vec3 color=mix(mix(base,light,shine),haze,.18);
          float alpha=(1.-smoothstep(.968,.999,dot(normalize(ray),sun))*.76)*(1.-night);
          gl_FragColor=vec4(color,alpha);${output}
        }`
    });
    const dummy=new T.Object3D();
    for(let i=0;i<3;i++){
      const layer=new T.InstancedMesh(model.getObjectByName("Cloud"+i).geometry,mat,7);
      for(let j=0;j<7;j++){
        const k=j*3+i, a=2*Math.PI*(k+.19*Math.sin(k*6.6))/21;
        const elevation=.16+.64*((k*7.31)%4)/4;
        const radius=182*Math.cos(elevation);
        dummy.position.set(radius*Math.sin(a),182*Math.sin(elevation),radius*Math.cos(a));
        dummy.rotation.y=a;
        dummy.scale.setScalar(12+6*Math.sin(k*1.9));
        dummy.updateMatrix();
        layer.setMatrixAt(j,dummy.matrix);
      }
      layer.renderOrder=-90;
      this.clouds.add(layer);
    }
  }
  update(camera,hour,height) {
    const {u,key,fill}=this;
    this.position.copy(camera.position);
    const i=palette.findIndex(stop=>stop.hour>hour);
    const a=palette[i-1], b=palette[i];
    const v=smooth(hour,a.hour,b.hour), lerp=(x,y)=>x+(y-x)*v;
    u.top.value.lerpColors(a.top,b.top,v);
    u.haze.value.lerpColors(a.haze,b.haze,v);
    key.color.lerpColors(a.key,b.key,v); key.intensity=lerp(a.power,b.power);
    fill.color.lerpColors(a.fill,b.fill,v); fill.intensity=lerp(a.ambient,b.ambient);
    const arc=(hour-6)*Math.PI/12;
    const rise=Math.sin(arc);
    // Tilt the daily arc toward the town, keeping the winter sun low.
    u.sun.value.set(-Math.cos(arc),.8*rise,.6*rise).applyAxisAngle(T.Object3D.DEFAULT_UP,-.64);
    u.moon.value.copy(u.sun.value).negate();
    const night=u.night.value=1-smooth(u.sun.value.y,-.34,.015);
    u.pixels.value=height;
    key.position.copy(u.sun.value).applyAxisAngle(T.Object3D.DEFAULT_UP,Math.PI*night);
    key.position.y=Math.max(.14,Math.abs(key.position.y));
    key.position.normalize();
    key.intensity*=1-.55*Math.sin(Math.PI*night);
    this.stars.visible=night>.01;
    this.moon.visible=night>.01;
    this.moon.position.copy(u.moon.value).multiplyScalar(242);
    this.moon.quaternion.setFromUnitVectors(new T.Vector3(0,0,1),u.sun.value);
    this.moon.traverse(obj=>{if(obj.isMesh) obj.material.opacity=night;});
    this.clouds.visible=night<.99;
    this.clouds.rotation.y=u.clock.value*.019;
    return lerp(a.exposure,b.exposure);
  }
}
