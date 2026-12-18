import * as T from "./vendor/three.module.min.js";

import { WinterSky } from "./sky.js";
const output = "\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n";

export class WinterEnvironment {
  constructor() {
    this.group=new T.Group(); this.group.name="WinterEnvironment";
    this.fill=new T.HemisphereLight(0xffffff,0x877d84,1);
    this.key=new T.DirectionalLight();
    this.fog=new T.Fog(0xffffff,42,185);
    this.time={value:0}; this.wind={value:.65};
    this.pines=new Map();
    this.sky=new WinterSky(this.fog,this.key,this.fill,this.time);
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
    // 原树骨骼直接来自 GLB 里的 PINE_SRC_* 资产：同一种树的节点共用一份几何，
    // 按几何合并成 InstancedMesh，既保住真实枝叶又只花掉几次绘制。
    const batches=new Map();
    for(const tree of model.children.slice()){
      if(!/^Model_(?:FR_|Pine_)/.test(tree.name)) continue;
      tree.updateMatrix();
      const matrix=tree.name==="Model_Pine_Park_tree0"
        ? new T.Matrix4().compose(new T.Vector3(22.15,.26,-32.65),new T.Quaternion(),new T.Vector3(.41,.36,.41))
        : tree.matrix.clone();
      tree.visible=false;
      // GLTFLoader 会把一株树的 5 个 primitive（树干/针叶/叶尖/阴影/积雪）拆成
      // 5 个 Mesh，必须整株收进来，否则只能看到光秃秃的树干。
      tree.traverse(node=>{
        if(!node.isMesh || !node.geometry) return;
        const id=node.geometry.uuid;
        if(!batches.has(id)) batches.set(id,{geometry:node.geometry,material:node.material,matrices:[]});
        batches.get(id).matrices.push(matrix);
      });
    }
    for(const {geometry,material,matrices} of batches.values()){
      this.pineFlex(geometry);
      const batch=new T.InstancedMesh(geometry,this.pineMaterial(material),matrices.length);
      matrices.forEach((m,i)=>batch.setMatrixAt(i,m));
      batch.computeBoundingSphere(); batch.boundingSphere.radius+=.6;
      this.forest.add(batch);
    }
    model.add(this.forest);
  }

  // 越高越软的枝条权重，树根处为 0，风只吹树梢。
  pineFlex(geometry) {
    if(geometry.userData.flex) return;
    geometry.userData.flex=true;
    const position=geometry.getAttribute("position"), flex=new Float32Array(position.count);
    for(let i=0;i<position.count;i++){
      const x=position.getX(i), y=position.getY(i), z=position.getZ(i);
      flex[i]=Math.min(1, Math.max(0,(y - 1) / 9) ** 1.3 + Math.hypot(x,z) * .12);
    }
    geometry.setAttribute("flex",new T.BufferAttribute(flex,1));
  }

  // 同一份原材质只克隆一次，克隆件里注入风动，原材质保持不动。
  pineMaterial(material) {
    const source=Array.isArray(material) ? material : [material];
    const clone=item=>{
      if(this.pines.has(item)) return this.pines.get(item);
      const copy=item.clone();
      copy.side=T.DoubleSide;
      copy.onBeforeCompile=s=>{
        Object.assign(s.uniforms,{windClock:this.time,windForce:this.wind});
        s.vertexShader="attribute float flex; uniform float windClock,windForce;\n"+s.vertexShader.replace(
          "#include <project_vertex>",`#include <project_vertex>
        vec3 wp=(modelMatrix*instanceMatrix*vec4(position,1.)).xyz;
        float gust=sin(windClock*1.25+wp.x*.12+wp.z*.085)+.28*sin(windClock*2.6+wp.y*1.2);
        mvPosition.xyz+=mat3(viewMatrix)*vec3(1.,.05,.31)*gust*windForce*.21*flex;
        gl_Position=projectionMatrix*mvPosition;`);
      };
      this.pines.set(item,copy);
      return copy;
    };
    const copies=source.map(clone);
    return Array.isArray(material) ? copies : copies[0];
  }

  update(dt,camera,hour,scale,height) {
    this.time.value+=dt;
    const exposure=this.sky.update(camera,hour,height);
    this.wind.value=.8+.45*Math.sin(this.time.value*.23)+.2*Math.sin(this.time.value*.57);
    const uniforms=this.snow.material.uniforms;
    uniforms.drift.value+=dt*this.wind.value;
    uniforms.pixels.value=height;
    uniforms.tint.value.copy(this.fill.color).lerp(this.key.color,.3).multiplyScalar(1.25);
    this.snow.geometry.setDrawRange(0,Math.round(1100*scale));
    return exposure;
  }
}
