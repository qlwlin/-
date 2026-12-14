import * as T from "./vendor/three.module.min.js";

// 颜色在 Three.js 的线性空间混合，避免黄昏中途出现一层灰。
const looks = [
  [0x789fbd, 0xffe0be, 0xffe8bf, 0xcddff7, 2.45, 1.28, -.8, .61, .99],
  [0x638db5, 0xffdcac, 0xffce94, 0xd4e6ff, 2.65, 1.18, .66, .48, .96],
  [0x595984, 0xf7aa82, 0xffa366, 0xb6bddd, 1.88, .96, .95, .16, 1.05],
  [0x101e40, 0x526281, 0xabc9ff, 0x8cabe2, .74, .58, -.6, .65, .88],
].map(([sky,haze,key,fill,power,ambient,x,y,exposure]) => ({
  sky:new T.Color(sky), haze:new T.Color(haze), key:new T.Color(key), fill:new T.Color(fill),
  power, ambient, direction:new T.Vector3(x,y,.38).normalize(), exposure
}));
const phaseLook = {morning:0, christmas:0, afternoon:1, dusk:2, night:3};
const output = "\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n";

function pineGeometry(width, lean) {
  const positions = [], colors = [], weights = [];
  function face(a,b,c,tint) {
    const color = new T.Color(tint);
    for (const p of [a,b,c]) {
      positions.push(...p); colors.push(color.r,color.g,color.b);
      weights.push(Math.min(1, Math.max(0,(p[1] - 1) / 9) ** 1.3 + Math.hypot(p[0],p[2]) * .12));
    }
  }
  const point = (a,r,y) => [Math.cos(a)*r + lean*y*y*.01,y,Math.sin(a)*r];
  for (let j=0;j<9;j++) {
    const a=j*2*Math.PI/9, b=(j+1)*2*Math.PI/9;
    face(point(a,.18,0),point(a,.045,9.9),point(b,.18,0),0x644936);
    face(point(b,.18,0),point(a,.045,9.9),point(b,.045,9.9),0x715442);
  }
  // 每一枝由上下两组有厚度的三角面闭合，上表面覆雪，树根固定。
  for (let layer=0;layer<8;layer++) {
    const t=layer/8, y=2.05+t*8.6, count=9-Math.floor(t*4);
    for(let j=0;j<count;j++) {
      const a=j*2*Math.PI/count+layer*2.4, r=width*(1-t)*(.92+.12*Math.sin(a*7+layer));
      const base=point(a,.025,y+1.12), tip=point(a,r,y-.2+.13*Math.sin(j*8));
      const l=point(a-.42,r*.67,y+.15), h=point(a+.42,r*.67,y+.15);
      const ridge=point(a,r*.54,y+.65), belly=point(a,r*.5,y-.19);
      face(base,h,ridge,0xdbebed); face(ridge,h,tip,0xb9d5d9);
      face(base,ridge,l,0xf0f3eb); face(l,ridge,tip,(j+layer)%3 ? 0xccdfdc : 0x70988d);
      face(base,belly,h,0x305648); face(h,belly,tip,0x406c59);
      face(base,l,belly,0x284e43); face(l,tip,belly,0x386553);
    }
  }
  const g=new T.BufferGeometry();
  for(const [name,array,size] of [["position",positions,3],["color",colors,3],["flex",weights,1]])
    g.setAttribute(name,new T.Float32BufferAttribute(array,size));
  g.computeVertexNormals();
  return g;
}

export class WinterEnvironment {
  constructor() {
    this.group=new T.Group(); this.group.name="WinterEnvironment";
    this.fill=new T.HemisphereLight(0xffffff,0x877d84,1);
    this.key=new T.DirectionalLight();
    this.fog=new T.Fog(0xffffff,42,185);
    this.time={value:0}; this.wind={value:.65};
    this.cycleTime=0; this.mix=null;
    const skyMat=new T.ShaderMaterial({side:T.BackSide,depthWrite:false,
      uniforms:{top:{value:new T.Color()},haze:{value:this.fog.color},sun:{value:this.key.position},tint:{value:this.key.color}},
      vertexShader:`varying vec3 ray;
        void main(){ray=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
      fragmentShader:`varying vec3 ray; uniform vec3 top,haze,sun,tint;
        void main(){vec3 d=normalize(ray);float a=max(dot(d,normalize(sun)),0.);
          vec3 c=mix(haze,top,smoothstep(-.07,.74,d.y));
          c+=tint*(.19*pow(a,16.)+.42*pow(a,190.)+2.*smoothstep(.99945,.9998,a));
          gl_FragColor=vec4(c,1.);${output}}`});
    this.sky=new T.Mesh(new T.SphereGeometry(310,40,20),skyMat);
    this.sky.renderOrder=-100; this.sky.frustumCulled=false;
    const g=new T.BufferGeometry(), seeds=new Float32Array(1100*3);
    let seed=23571;
    for(let i=0;i<seeds.length;i++){seed=(Math.imul(seed,1664525)+1013904223)>>>0;seeds[i]=seed/4294967296;}
    g.setAttribute("position",new T.BufferAttribute(seeds,3));
    this.snow=new T.Points(g,new T.ShaderMaterial({transparent:true,depthWrite:false,
      uniforms:{clock:this.time,drift:{value:0},eye:{value:this.sky.position},pixels:{value:650},tint:{value:new T.Color()}},
      vertexShader:`uniform float clock,drift,pixels; uniform vec3 eye; varying float alpha;
        void main(){vec3 span=vec3(32.,18.,32.);float k=position.z;
          vec3 p=position*span+vec3(drift*(.8+.4*k)+.44*sin(clock*.7+k*99.),-clock*(.8+1.15*k),drift*.31+.45*sin(clock*.8+position.x*70.));
          p=mod(p-eye+span*.5,span)-span*.5;
          alpha=(1.-smoothstep(.35,.5,max(max(abs(p.x)/32.,abs(p.z)/32.),abs(p.y)/18.)))*smoothstep(.45,1.5,length(p));
          vec4 mv=viewMatrix*vec4(p+eye,1.);gl_Position=projectionMatrix*mv;
          gl_PointSize=clamp(pixels*(.016+.031*k)/max(.3,-mv.z),1.,11.);}`,
      fragmentShader:`uniform vec3 tint;varying float alpha;void main(){float r=length(gl_PointCoord-.5);
        gl_FragColor=vec4(tint,alpha*(1.-smoothstep(.15,.5,r))*.83);${output}}`}));
    this.snow.frustumCulled=false;
    this.group.add(this.sky,this.key,this.fill,this.snow);
  }
  buildForest(model) {
    if(this.forest) return;
    this.forest=new T.Group(); this.forest.name="WindPines";
    const mat=new T.MeshStandardMaterial({vertexColors:true,roughness:.94,side:T.DoubleSide});
    mat.onBeforeCompile=s=>{
      Object.assign(s.uniforms,{windClock:this.time,windForce:this.wind});
      s.vertexShader="attribute float flex; uniform float windClock,windForce;\n"+s.vertexShader.replace(
        "#include <project_vertex>",`#include <project_vertex>
        vec3 wp=(modelMatrix*instanceMatrix*vec4(position,1.)).xyz;
        float gust=sin(windClock*1.25+wp.x*.12+wp.z*.085)+.28*sin(windClock*2.6+wp.y*1.2);
        mvPosition.xyz+=mat3(viewMatrix)*vec3(1.,.05,.31)*gust*windForce*.21*flex;
        gl_Position=projectionMatrix*mvPosition;`);
    };
    const buckets=new Map(), geometries=new Map();
    for(const tree of model.children.slice()){
      if(!/^Model_(?:FR_|Pine_)/.test(tree.name)) continue;
      const special=tree.name==="Model_Pine_Park_tree0";
      tree.updateMatrix();
      const matrix=tree.matrix.clone();
      if(special) matrix.compose(new T.Vector3(22.15,.26,-32.65),new T.Quaternion(),new T.Vector3(.41,.36,.41));
      const kind=/Slender|Bare/.test(tree.name)?0:/Ancient|Full|Spreading/.test(tree.name)?2:1;
      const id=`${kind}:${Math.floor(matrix.elements[12]/32)}:${Math.floor(matrix.elements[14]/32)}`;
      if(!buckets.has(id)) buckets.set(id,{kind,matrices:[]});
      buckets.get(id).matrices.push(matrix);
      tree.visible=false;
    }
    for(const {kind,matrices} of buckets.values()){
      if(!geometries.has(kind)) geometries.set(kind,pineGeometry([1.68,2.55,3.2][kind],[.15,.32,-.21][kind]));
      const batch=new T.InstancedMesh(geometries.get(kind),mat,matrices.length);
      matrices.forEach((m,i)=>batch.setMatrixAt(i,m));
      batch.computeBoundingSphere(); batch.boundingSphere.radius+=.6;
      this.forest.add(batch);
    }
    model.add(this.forest);
  }
  update(dt,camera,phase,mode,scale,height) {
    this.time.value+=dt; this.cycleTime+=dt;
    const cycle=(this.cycleTime/20)%4;
    const target=mode==="cycle"?cycle:phaseLook[phase]??0;
    if(this.mix===null) this.mix=target;
    // 夜至清晨经由破晓；其他剧情跳转也不瞬间改变曝光。
    const delta=((target-this.mix+6)%4)-2;
    this.mix=(this.mix+delta*(1-Math.exp(-dt*.68))+4)%4;
    const i=Math.floor(this.mix), a=looks[i], b=looks[(i+1)%4];
    const u=T.MathUtils.smoothstep(this.mix-i,0,1), lerp=(x,y)=>x+(y-x)*u;
    this.key.color.lerpColors(a.key,b.key,u); this.key.intensity=lerp(a.power,b.power);
    this.key.position.lerpVectors(a.direction,b.direction,u).normalize();
    this.fill.color.lerpColors(a.fill,b.fill,u); this.fill.intensity=lerp(a.ambient,b.ambient);
    this.fog.color.lerpColors(a.haze,b.haze,u);
    this.sky.material.uniforms.top.value.lerpColors(a.sky,b.sky,u);
    this.sky.position.copy(camera.position);
    this.wind.value=.8+.45*Math.sin(this.time.value*.23)+.2*Math.sin(this.time.value*.57);
    const uniforms=this.snow.material.uniforms;
    uniforms.drift.value+=dt*this.wind.value;
    uniforms.pixels.value=height;
    uniforms.tint.value.copy(this.fill.color).lerp(this.key.color,.3).multiplyScalar(1.25);
    this.snow.geometry.setDrawRange(0,Math.round(1100*scale));
    return lerp(a.exposure,b.exposure);
  }
}
