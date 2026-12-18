import * as THREE from "/game/vendor/three.module.min.js";

const distance = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);

// Sample the same closed path as the server, using its elapsed time rather
// than relying on the two machines' wall clocks being in sync.
function sampleTrail(state, elapsed) {
  const points = state.trail;
  const lengths = points.map((p, i) => distance(p, points[(i+1) % points.length]));
  let left = Math.max(0, elapsed) * state.pace % (lengths.reduce((a,b) => a+b, 0) || 1);
  for (let i = 0; i < lengths.length; i++) {
    if (left < lengths[i]) {
      const a = points[i], b = points[(i+1) % points.length];
      const yaw = Math.atan2(b[0]-a[0], a[1]-b[1]);
      return [a.map((v, j) => v + (b[j]-v)*left/lengths[i]), yaw];
    }
    left -= lengths[i];
  }
  return [points[0], 0];
}

export function onSlope(slope, nav, x, y) {
  if (x > slope.west && x < slope.east && y > slope.south && y < slope.north) return false;
  const height = nav.elevation(x, y);
  return height !== null && height >= slope.minimum;
}

export class Reindeer {
  constructor(model, rider, label) {
    this.model = model;
    model.rotation.order = "YXZ";
    this.mixer = new THREE.AnimationMixer(model);
    this.actions = new Map(model.userData.animations.map(clip => [clip.name, this.mixer.clipAction(clip)]));
    this.body = model.getObjectByName("Withers");
    this.seat = model.getObjectByName("Seat");
    this.label = label;
    label.position.y = 2.62;
    model.add(label);
    this.petTime = 0;
    this.bones = {};
    rider.traverse(node => {
      // GLTFLoader appends a numeric suffix for names shared across the cast.
      if (node.isBone) this.bones[node.name.replace(/^mixamorig:?/, "").replace(/_\d+$/, "")] = node;
    });
    this.rider = rider;
    this.model.visible = false;
  }

  play(name) {
    const next = this.actions.get(name);
    if (next === this.current) return;
    next.reset().play();
    if (this.current) next.crossFadeFrom(this.current, .18, false);
    this.current = next;
  }

  // Sample the snow under both pairs of hooves. Pivot at the chest so the
  // saddle remains centred over the player's collision point on an incline.
  followSnow(nav, dt) {
    const {position, rotation} = this.model;
    const dx = Math.sin(rotation.y), dz = Math.cos(rotation.y);
    const front = nav.elevation(position.x + dx*.42, -position.z - dz*.42);
    const back = nav.elevation(position.x - dx*.42, -position.z + dz*.42);
    const target = front === null || back === null ? 0 :
      THREE.MathUtils.clamp(Math.atan2(back-front, .84), -.4, .4);
    rotation.x += (target - rotation.x) * (1-Math.exp(-dt*12));
    const shift = .82 * Math.sin(rotation.x);
    position.x -= dx*shift;
    position.z -= dz*shift;
  }

  // Point a bone's local Y axis at a direction in the rider's coordinate space.
  aim(name, x, y, z) {
    const bone = this.bones[name];
    if (!bone) return;
    const parent = new THREE.Quaternion();
    for (let p = bone.parent; p && p !== this.rider; p = p.parent) parent.premultiply(p.quaternion);
    const target = new THREE.Vector3(x,y,z).normalize().applyQuaternion(parent.invert());
    const axis = new THREE.Vector3(0,1,0).applyQuaternion(bone.quaternion);
    bone.quaternion.premultiply(new THREE.Quaternion().setFromUnitVectors(axis, target));
  }

  pose(moving) {
    const bounce = this.body.position.y - .82;
    const pitch = this.model.rotation.x;
    const height = this.seat.position.y + this.body.position.y;
    this.rider.position.set(0, height*Math.cos(pitch) - this.seat.position.z*Math.sin(pitch) - .34,
      this.seat.position.z*Math.cos(pitch) + (height-.82)*Math.sin(pitch));
    this.rider.rotation.x = .08 + bounce * .65 + pitch*.35;
    for (const side of ["Left", "Right"]) {
      const sign = side === "Left" ? 1 : -1;
      this.aim(side+"UpLeg", .94*sign, -.32, .37);
      this.aim(side+"Leg", .2*sign, -1, -.12);
      this.aim(side+"Arm", .28*sign, -.64, .8);
      this.aim(side+"ForeArm", -.15*sign, moving ? -.1-bounce : -.28, 1);
    }
  }

  update(app, dt) {
    const state = app.state.world.deer;
    this.model.visible = !!state && app.currentMap === "town";
    if (!this.model.visible) return;
    if (state !== this.state) {
      this.state = state;
      this.syncTime = performance.now();
    }
    if (app.riding) {
      this.label.visible = false;
      this.model.position.copy(app.avatar.position);
      this.model.rotation.y = app.avatar.rotation.y;
      this.followSnow(app.nav, dt);
      this.play(app.moving ? "ride" : "rest");
      this.mixer.update(dt);
      this.pose(app.moving);
      return;
    }
    const elapsed = state.elapsed + (state.stopped ? 0 : (performance.now()-this.syncTime)/1000);
    const [point, heading] = sampleTrail(state, elapsed);
    const [x,y] = this.point = point;
    const gap = distance(point, app.position);
    const waiting = state.stopped || elapsed < 0 || state.trail.length < 2;
    const yaw = waiting ? Math.atan2(app.position[0]-x, y-app.position[1]) : heading;
    const delta = yaw - this.model.rotation.y;
    this.model.rotation.y += Math.atan2(Math.sin(delta), Math.cos(delta)) * Math.min(1, dt*6);
    this.model.position.set(x, app.nav.elevation(x,y), -y);
    this.followSnow(app.nav, dt);
    this.label.visible = gap > 2.3 && gap < 28;
    this.petTime = Math.max(0, this.petTime-dt);
    if (this.petTime && !app.moving && gap <= 2.45) {
      const stroke = Math.sin(this.petTime*Math.PI/1.7);
      this.aim("RightArm", -.4, -1 + 1.65*stroke, stroke);
      this.aim("RightForeArm", .32, -.55 + 1.25*stroke, 1);
    }
    this.play(this.petTime ? "nuzzle" : waiting ? "rest" : "amble");
    this.mixer.update(dt);
  }
}
