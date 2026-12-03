import * as THREE from "./vendor/three.module.min.js";
import { GLTFLoader } from "./vendor/loaders/GLTFLoader.js";
import { Navigation } from "./navigation.js";

const element = id => document.getElementById(id);
const view = element("view");
const controls = new Set(["KeyW", "KeyA", "KeyS", "KeyD", "ArrowUp", "ArrowLeft", "ArrowDown", "ArrowRight"]);
const musicFiles = { town: "白日散步", community: "木偶戏", indoors: "炉边" };
const mapName = { flower: "花店", bakery: "面包房", workshop: "手作坊", library: "图书馆", community: "社区中心" };
const distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const clamp = (x, a, b) => Math.max(a, Math.min(x, b));
const ground = height => new THREE.Plane(new THREE.Vector3(0, 1, 0), -height);

function message(text) {
  element("status").textContent = text;
}

class Expedition {
  constructor() {
    this.data = new Map();
    this.models = new Map();
    this.loader = new GLTFLoader();
    this.scene = new THREE.Scene();
    this.camera = new THREE.OrthographicCamera(-12, 12, 8, -8, .1, 320);
    this.renderer = new THREE.WebGLRenderer({ canvas: view, antialias: true, powerPreference: "high-performance" });
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.22;
    this.keys = new Set();
    this.focus = new THREE.Vector3();
    this.raycaster = new THREE.Raycaster();
    this.route = [];
    this.level = 0;
    this.foot = 0;
    this.walkTime = 0;
    this.last = 0;
    this.area = null;
    this.avatar = new THREE.Group();
    this.scene.add(this.avatar);
    this.lighting = new THREE.Group();
    this.scene.add(this.lighting);
    this.audio = new Audio();
    this.audio.loop = true;
    this.audio.volume = .42;
    this.musicOn = false;
    this.bind();
    this.resize();
    this.renderer.setAnimationLoop(time => this.frame(time));
  }

  async getData(key) {
    if (!this.data.has(key)) {
      const request = fetch("/world/" + key + ".json").then(response => {
        if (!response.ok) throw new Error("找不到场景配置。");
        return response.json();
      }).catch(error => { this.data.delete(key); throw error; });
      this.data.set(key, request);
    }
    return this.data.get(key);
  }

  getModel(asset, showProgress = false) {
    if (this.models.has(asset)) return this.models.get(asset);
    const request = this.loader.loadAsync("/world/" + asset, e => {
      if (showProgress && e.total) element("progress").value = clamp(e.loaded / e.total, 0, 1);
    }).then(gltf => gltf.scene).catch(error => {
      this.models.delete(asset);
      throw error;
    });
    this.models.set(asset, request);
    return request;
  }

  async start() {
    await this.loading("正在载入苹果镇", async () => {
      const [data, look] = await Promise.all([this.getData("town"), this.getData("player")]);
      const [outdoors, santa] = await Promise.all([this.getModel(data.asset, true), this.getModel(look.asset)]);
      santa.scale.setScalar(look.scale);
      this.character = santa;
      this.avatar.add(santa);
      this.outdoors = { data, model: outdoors };
      this.switchArea("town", this.outdoors, data.spawn);
      this.makeDestinations();
    }, () => this.start());
  }

  async loading(title, task, retry) {
    this.busy = true;
    this.keys.clear();
    document.body.dataset.loading = "true";
    element("loading").hidden = false;
    element("loading-title").textContent = title;
    element("progress").removeAttribute("value");
    element("progress").hidden = false;
    element("loading-message").textContent = "";
    element("retry").hidden = true;
    try {
      await task();
      element("loading").hidden = true;
    } catch (error) {
      console.error(error);
      element("loading-title").textContent = "场景加载失败";
      element("loading-message").textContent = "请确认模型文件可访问，再试一次。";
      element("progress").hidden = true;
      element("retry").hidden = false;
      element("retry").onclick = retry;
    } finally {
      this.busy = false;
      document.body.dataset.loading = "false";
    }
  }

  switchArea(id, {data, model}, position) {
    if (this.currentModel) this.scene.remove(this.currentModel);
    this.area = id;
    this.dataForArea = data;
    this.currentModel = model;
    this.scene.add(model);
    this.clearRoute();
    this.level = 0;
    this.position = position.slice();
    this.nav = new Navigation(data.levels[0]);
    this.foot = this.nav.elevation(...position) ?? 0;
    this.setModelLevel();
    this.applyLights();
    this.resetView();
    element("places").hidden = id !== "town";
    element("location").textContent = id === "town" ? "小镇室外" : mapName[id];
    document.body.dataset.space = id;
    document.body.dataset.floor = "0";
    this.updateMusic();
    this.updatePrompt();
  }

  setModelLevel() {
    if (this.area !== "flower") return;
    this.currentModel.traverse(node => {
      if (node.name.startsWith("Upper_")) node.visible = this.level === 1;
      if (node.name.startsWith("Lower_")) node.visible = this.level === 0;
    });
  }

  applyLights() {
    this.lighting.clear();
    const town = this.area === "town";
    this.scene.background = new THREE.Color(town ? "#a7b1b4" : "#535c53");
    this.scene.fog = town ? new THREE.Fog("#a7b1b4", 72, 182) : null;
    this.lighting.add(new THREE.HemisphereLight(
      town ? "#daeaff" : "#fff0d7", town ? "#807861" : "#a28b73", town ? 2.15 : 1.75
    ));
    const key = new THREE.DirectionalLight(town ? "#fff1d7" : "#ffe5bd", town ? 2.1 : 1.35);
    key.position.set(-22, 45, 30);
    this.lighting.add(key);
    for (const lamp of this.dataForArea.lamps || []) {
      const light = new THREE.PointLight(new THREE.Color().setRGB(...lamp.color), clamp(lamp.energy * .055, 0, 32), 13);
      light.position.set(lamp.position[0], lamp.position[2], -lamp.position[1]);
      this.lighting.add(light);
    }
  }

  makeDestinations() {
    const nav = element("destinations");
    nav.replaceChildren();
    for (const [key, door] of Object.entries(this.outdoors.data.portals)) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = door.name;
      button.dataset.room = key;
      button.onclick = () => this.guideTo(key);
      nav.append(button);
    }
  }

  resetView() {
    if (!this.area) return;
    const town = this.area === "town";
    const v = this.dataForArea.view;
    this.yaw = town ? .61 : Math.atan2(v[0], v[2]);
    this.span = town ? 28 : Math.max(14, this.dataForArea.span * 1.19);
    if (town && this.outdoorView) [this.yaw, this.span] = this.outdoorView;
    this.updateCamera(1);
  }

  resize() {
    this.renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.55));
    this.renderer.setSize(view.clientWidth, view.clientHeight, false);
    if (this.area) this.updateCamera(1);
  }

  updateCamera(alpha) {
    const town = this.area === "town";
    let x = this.position[0], y = this.position[1], h = this.foot;
    if (!town) {
      const nav = this.nav;
      x = nav.x + (nav.columns - 1) * nav.step * .5;
      y = nav.y + (nav.rows - 1) * nav.step * .5;
    }
    this.focus.lerp(new THREE.Vector3(x, h + (town ? 1.5 : .8), -y), alpha);
    const aspect = Math.max(.25, view.clientWidth / Math.max(1, view.clientHeight));
    const half = this.span * .5 * (town ? 1 : Math.max(1, aspect / 1.48));
    this.camera.left = -half;
    this.camera.right = half;
    this.camera.top = half / aspect;
    this.camera.bottom = -half / aspect;
    this.camera.position.set(this.focus.x + Math.sin(this.yaw) * 28,
                             this.focus.y + 27, this.focus.z + Math.cos(this.yaw) * 28);
    this.camera.lookAt(this.focus);
    this.camera.updateProjectionMatrix();
  }

  move(dx, dy, dt) {
    const [x, y] = this.position;
    let next = this.nav.elevation(x + dx, y + dy);
    if (next === null || Math.abs(next - this.foot) > .68) {
      if (this.route.length) return false;
      next = this.nav.elevation(x + dx, y);
      if (next !== null && Math.abs(next - this.foot) <= .68) dy = 0;
      else {
        next = this.nav.elevation(x, y + dy);
        if (next === null || Math.abs(next - this.foot) > .68) return false;
        dx = 0;
      }
    }
    if (Math.abs(dx) + Math.abs(dy) < .0001) return false;
    const newPosition = [x + dx, y + dy];
    this.position = newPosition;
    this.foot = THREE.MathUtils.lerp(this.foot, next, Math.min(1, dt * 18));
    const heading = Math.atan2(dx, -dy);
    const turn = Math.atan2(Math.sin(heading - this.avatar.rotation.y), Math.cos(heading - this.avatar.rotation.y));
    this.avatar.rotation.y += turn * Math.min(1, dt * 13);
    return true;
  }

  direction() {
    const has = (...keys) => keys.some(code => this.keys.has(code));
    const forward = Number(has("KeyW", "ArrowUp")) - Number(has("KeyS", "ArrowDown"));
    const right = Number(has("KeyD", "ArrowRight")) - Number(has("KeyA", "ArrowLeft"));
    const s = Math.sin(this.yaw), c = Math.cos(this.yaw);
    return [-s * forward + c * right, c * forward + s * right];
  }

  updatePosition(dt) {
    const direction = this.direction();
    const length = Math.hypot(...direction);
    let moving = false;
    if (length) {
      if (this.route.length) this.clearRoute();
      const speed = (this.keys.has("ShiftLeft") || this.keys.has("ShiftRight")) ? 7 : 4.5;
      moving = this.move(direction[0] * speed * dt / length, direction[1] * speed * dt / length, dt);
    } else if (this.route.length) {
      const target = this.route[0];
      const d = distance(target, this.position);
      if (d < .042) {
        this.position = target.slice();
        this.route.shift();
        if (!this.route.length && this.goal) {
          message("已到门口。按 E 或点击进入。");
        }
      } else {
        const speed = this.area === "town" ? 6.5 : 3.5;
        const amount = Math.min(d, speed * dt);
        moving = this.move((target[0] - this.position[0]) * amount / d,
                           (target[1] - this.position[1]) * amount / d, dt);
        if (!moving && amount > .01) this.clearRoute();
      }
    }
    const fixed = this.nav.elevation(...this.position);
    if (fixed !== null) this.foot = THREE.MathUtils.lerp(this.foot, fixed, Math.min(1, dt * 15));
    if (moving) this.walkTime += dt * 13;
    this.avatar.position.set(this.position[0], this.foot, -this.position[1]);
    if(this.character){
      const lift=moving?Math.abs(Math.sin(this.walkTime))*.078:0;
      this.character.position.y=THREE.MathUtils.lerp(this.character.position.y,lift,Math.min(1,dt*16));
      this.character.rotation.z=moving?Math.sin(this.walkTime)*.035:0;
    }
  }

  frame(time) {
    const dt = this.last ? Math.min((time - this.last) / 1000, .042) : 0;
    this.last = time;
    if (!this.area) return;
    if (!this.busy) this.updatePosition(dt);
    this.updateCamera(1 - Math.exp(-7.5 * dt));
    this.updatePrompt();
    this.renderer.render(this.scene, this.camera);
  }

  clearRoute() {
    this.route = [];
    this.goal = null;
    for (const button of element("destinations").children) button.removeAttribute("aria-current");
    message("");
  }

  guideTo(key) {
    if (this.area !== "town" || this.busy) return;
    const door = this.outdoors.data.portals[key];
    const route = this.nav.route(this.position, door.position);
    if (!route) {
      message("这里暂时走不到入口。请先回到石路上。");
      return;
    }
    this.clearRoute();
    this.goal = key;
    this.route = route;
    document.querySelector(`[data-room="${key}"]`).setAttribute("aria-current", "true");
    message("正前往" + door.name);
  }

  mainAction() {
    if (!this.area || this.busy) return null;
    const candidate = [];
    if (this.area === "town") {
      for (const [key, door] of Object.entries(this.dataForArea.portals)) {
        candidate.push({route: key, name: "进入" + door.name, distance: distance(this.position, door.position)});
      }
    } else {
      if (!this.level) candidate.push({route: "outside", name: "回到室外", distance: distance(this.position, this.dataForArea.exit.position)});
      if (this.dataForArea.stairs) candidate.push({
        route: "stairs", name: this.level ? "下楼回花店" : "上楼", distance: distance(this.position, this.dataForArea.stairs[this.level])
      });
    }
    return candidate.filter(item => item.distance <= 1.52).sort((a, b) => a.distance - b.distance)[0] || null;
  }

  updatePrompt() {
    const prompt = element("interact");
    const action = this.mainAction();
    prompt.hidden = !action;
    const label = action ? "E · " + action.name : "";
    if (action && prompt.textContent !== label) {
      prompt.dataset.route = action.route;
      prompt.textContent = label;
    }
  }

  async act() {
    const action = this.mainAction();
    if (!action) return;
    if (action.route === "outside") {
      const enterAt = this.outdoors.data.portals[this.area].position;
      this.switchArea("town", this.outdoors, enterAt);
      return;
    }
    if (action.route === "stairs") {
      this.level = 1 - this.level;
      this.position = this.dataForArea.stairs[this.level].slice();
      this.nav = new Navigation(this.dataForArea.levels[this.level]);
      this.foot = this.nav.elevation(...this.position);
      this.route = [];
      this.setModelLevel();
      document.body.dataset.floor = String(this.level);
      element("location").textContent = this.level ? "花店 · 楼上" : "花店";
      this.updateCamera(1);
      this.updatePrompt();
      return;
    }
    const id = action.route;
    this.outdoorView = [this.yaw, this.span];
    await this.loading("正在进入" + mapName[id], async () => {
      const data = await this.getData(id);
      const model = await this.getModel(data.asset, true);
      this.switchArea(id, {data, model}, data.spawn);
    }, () => this.act());
  }

  pointAndWalk(clientX, clientY) {
    if (this.busy || !this.area) return;
    const bounds = view.getBoundingClientRect();
    const pointer = new THREE.Vector2(
      (clientX - bounds.left) / bounds.width * 2 - 1,
      1 - (clientY - bounds.top) / bounds.height * 2
    );
    this.raycaster.setFromCamera(pointer, this.camera);
    const hit = new THREE.Vector3();
    let height = this.foot;
    for (let i = 0; i < 5; i++) {
      if (!this.raycaster.ray.intersectPlane(ground(height), hit)) return;
      const surface = this.nav.elevation(hit.x, -hit.z);
      if (surface === null || Math.abs(surface - height) < .05) break;
      height = surface;
    }
    const route = this.nav.route(this.position, [hit.x, -hit.z]);
    if (!route) return;
    this.clearRoute();
    this.route = route;
  }

  updateMusic() {
    if (!this.musicOn || !this.area) return;
    const track = musicFiles[this.area] || musicFiles.indoors;
    if (this.track !== track) {
      this.track = track;
      this.audio.src = "/audio/" + encodeURIComponent(track + ".mp3");
    }
    this.audio.play().catch(() => {
      this.musicOn = false;
      this.soundButton();
    });
  }

  soundButton() {
    const button = element("sound");
    button.textContent = this.musicOn ? "音乐开" : "音乐关";
    button.setAttribute("aria-pressed", String(this.musicOn));
  }

  bind() {
    addEventListener("resize", () => this.resize());
    addEventListener("blur", () => this.keys.clear());
    addEventListener("keydown", event => {
      if (controls.has(event.code)) event.preventDefault();
      if (this.busy) return;
      this.keys.add(event.code);
      if (event.code === "KeyE" && !event.repeat) this.act();
      if (event.code === "Escape") this.clearRoute();
    });
    addEventListener("keyup", event => this.keys.delete(event.code));
    view.addEventListener("pointerdown", event => {
      if (this.busy || !this.area || event.button === 1) return;
      this.drag = {x: event.clientX, y: event.clientY, yaw: this.yaw, moved: false};
      view.setPointerCapture(event.pointerId);
    });
    view.addEventListener("pointermove", event => {
      if (!this.drag) return;
      const dx = event.clientX - this.drag.x;
      if (Math.hypot(dx, event.clientY - this.drag.y) < 6 && !this.drag.moved) return;
      this.drag.moved = true;
      this.yaw = this.drag.yaw - dx * .008;
    });
    view.addEventListener("pointerup", event => {
      if (this.drag && !this.drag.moved && event.button === 0) this.pointAndWalk(event.clientX, event.clientY);
      this.drag = null;
    });
    view.addEventListener("pointercancel", () => { this.drag = null; });
    view.addEventListener("contextmenu", event => event.preventDefault());
    view.addEventListener("wheel", event => {
      event.preventDefault();
      if (this.area && !this.busy) this.span = clamp(this.span * Math.exp(event.deltaY * .001), 7, this.area === "town" ? 64 : 30);
    }, { passive: false });
    element("interact").onclick = () => this.act();
    element("reset-view").onclick = () => {
      this.outdoorView = null;
      this.resetView();
    };
    element("sound").onclick = () => {
      this.musicOn = !this.musicOn;
      if (this.musicOn) this.updateMusic();
      else this.audio.pause();
      this.soundButton();
    };
    element("places-title").onclick = event => {
      const nav = element("destinations");
      nav.hidden = !nav.hidden;
      event.currentTarget.setAttribute("aria-expanded", String(!nav.hidden));
    };
  }
}

try {
  const town = new Expedition();
  town.start();
} catch (error) {
  console.error(error);
  element("loading-title").textContent = "当前浏览器无法启动 3D 场景";
  element("loading-message").textContent = "请在支持 WebGL 2 的桌面浏览器中打开。";
  element("progress").hidden = true;
}
