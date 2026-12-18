import * as THREE from "/game/vendor/three.module.min.js";
import { GLTFLoader } from "/game/vendor/loaders/GLTFLoader.js";
import { Navigation } from "/game/navigation.js";
import { WinterEnvironment } from "/game/winter.js";
import { TownClock } from "/game/sky.js";
import { Reindeer, onSlope } from "/game/reindeer.js";
import { makeProp, propKey } from "/game/props.js";

const $ = id => document.getElementById(id);
const clamp = (x, a, b) => Math.max(a, Math.min(x, b));
const REACH = 1.9;
const JUMP_SPEED = 5.1;
const GRAVITY = 15;
// 实体化的门槛：图书馆与面包房之间通往广场的豁口矮栏，走路过不去，跳起来才能越过。
const THRESHOLDS = [{x1: 11.72, y1: -1.15, x2: 12.28, y2: 0.65, h: 0.44}];
const DEFAULT_BINDS = {up:"KeyW",down:"KeyS",left:"KeyA",right:"KeyD",jump:"Space",sprint:"ShiftLeft",pickup:"KeyE",talk:"KeyF",tasks:"KeyV",map:"KeyM",settings:"KeyC",hide:"KeyH",slot1:"F1",slot2:"F2",slot3:"F3",slot4:"F4",slot5:"F5",slot6:"F6"};
DEFAULT_BINDS.view = "KeyB";
const BIND_ORDER = Object.keys(DEFAULT_BINDS);
const BIND_CODE = /^(Key[A-Z]|Digit[0-9]|F([1-9]|1[0-2])|Shift(Left|Right)|Space)$/;
const MUSIC_FILES = {day:"白日散步", hearth:"炉边", night:"雪夜", show:"木偶戏", quiet:"安静"};
const GLYPHS = {glasses:"▰",socks:"♧",thread:"◎",cotton:"☁",buttons:"⠿",paint:"▥",ribbon:"⋈",cookies:"●",card:"✉",coin:"◉",flower:"✿",flags:"⚑"};
const BIG_NAMES = {cardboard:"纸箱", cloth:"布卷", lights:"旧灯串"};
const GUARDS = {
  night_flower: {name:"萝丝", radius:4.2, sweep:[[-4.2,1.6],[4.2,1.6]], period:16, delay:0},
  night_home: {name:"芬恩", radius:3.6, sweep:[[3.0,2.8],[3.0,-2.2]], period:12, delay:2},
};
const CINEMA_LINES = [
  "诺拉推开社区中心的门，看见搭好的舞台，高兴地跳了起来。",
  "圣诞老人听见孩子说想要什么，背着袋子越过山和小屋，把礼物送到每个孩子手里。",
  "观众席上是父母、汉克、艾达、格温和三个孩子。诺拉从幕布后探出头，鞠了一躬。",
];

class Api {
  async request(path, data) {
    let response;
    try {
      response = await fetch("/api/" + path, data === undefined ? {} : {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)});
    } catch { throw new Error("连接本地服务失败，请确认项目正在运行。"); }
    const result = await response.json();
    if (!response.ok) { const error = new Error(result.error || "操作未完成"); error.status = response.status; throw error; }
    return result;
  }
}

function sprite(label, color="#f2e8d4") {
  const canvas = document.createElement("canvas");
  const scale = Math.min(2, Math.ceil(label.length / 8) + 1);
  canvas.width = 256; canvas.height = 72;
  const ctx = canvas.getContext("2d");
  ctx.font = "600 26px 'Microsoft YaHei',sans-serif";
  const width = Math.min(248, ctx.measureText(label).width + 34);
  ctx.fillStyle = "#1c2824d9";
  ctx.fillRect(128 - width / 2, 8, width, 46);
  ctx.strokeStyle = color; ctx.lineWidth = 2;
  ctx.strokeRect(128 - width / 2, 8, width, 46);
  ctx.fillStyle = color; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillText(label, 128, 32, 240);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.SpriteMaterial({map:texture, transparent:true, depthTest:false});
  const sprite = new THREE.Sprite(material);
  sprite.scale.set(1.6 * scale * 0.62, 0.44, 1);
  sprite.renderOrder = 5;
  return sprite;
}

class Marker {
  constructor(obj, groundY) {
    this.obj = obj;
    this.group = new THREE.Group();
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(.34, .42, 24),
      new THREE.MeshBasicMaterial({color:0xd4a16c, transparent:true, opacity:.75, side:THREE.DoubleSide, depthWrite:false}));
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = .045;
    this.ring = ring;
    this.group.add(ring);
    this.person = obj.kind === "npc" || obj.kind === "kids";
    if (!this.person) {
      const bob = new THREE.Mesh(
        new THREE.SphereGeometry(.07, 10, 8),
        new THREE.MeshBasicMaterial({color:0xf2c984}));
      bob.position.y = .62;
      this.bob = bob;
      this.group.add(bob);
    }
    this.label = sprite(obj.label, obj.kind === "door" ? "#bfd8c2" : "#f2e8d4");
    this.label.position.y = this.labelHeight(obj);
    this.group.add(this.label);
    this.group.position.set(obj.x, groundY, -obj.y);
    this.pickup = obj.kind === "pickup" || ["glasses","socks","thread","cotton","buttons","paint","cardboard","lightbox","flowerpots","scraps","well","coin_drawer","coin_counter"].includes(obj.id);
  }
  refresh(obj, groundY) {
    const changed = this.obj.label !== obj.label;
    this.obj = obj;
    this.group.position.set(obj.x, groundY, -obj.y);
    if (!changed) return;
    this.label.material.map.dispose();
    this.label.material.dispose();
    const fresh = sprite(obj.label, obj.kind === "door" ? "#bfd8c2" : "#f2e8d4");
    fresh.position.y = this.labelHeight(obj);
    this.group.remove(this.label);
    this.label = fresh;
    this.group.add(fresh);
  }
  labelHeight(obj) {
    if (obj.kind === "kids") return 1.62;
    if (obj.kind === "npc") return 1.82;
    return 1.35;
  }
  setNear(near, t) {
    this.ring.material.opacity = near ? .95 : .5 + Math.sin(t * 2.2) * .18;
    this.ring.scale.setScalar(near ? 1.12 : 1);
  }
  setProp(key, surface, model) {
    if (this.propId === key && this.supportModel === model && this.propFloor === this.group.position.y) return;
    if (this.prop) this.group.remove(this.prop);
    this.prop = key ? makeProp(key) : null;
    this.propId = key; this.supportModel = model; this.propFloor = this.group.position.y;
    if (this.bob) this.bob.visible = !this.prop;
    if (this.prop) {
      this.prop.position.y = surface() + .008;
      this.group.add(this.prop);
      this.label.position.y = Math.max(this.labelHeight(this.obj),this.prop.position.y+.58);
    } else this.label.position.y = this.labelHeight(this.obj);
  }
  dispose() {
    if(this.prop)this.group.remove(this.prop); // Cached models belong to the prop library.
    this.group.traverse(node => {
      if (!node.material) return;
      node.material.map?.dispose();node.material.dispose();
      if(node.isMesh)node.geometry.dispose();
    });
  }
}

class App {
  constructor() {
    this.api = new Api();
    this.prefs = this.loadPrefs();
    this.state = null;
    this.busy = false;
    this.keys = new Set();
    // 音乐默认开着；浏览器要求先有用户操作，所以真正出声要等第一次点击（登录按钮、开锁画面等）。
    // 关掉过声音的账号按保存的偏好恢复成静音。
    this.musicOn = this.prefs.sound !== false;
    this.track = null;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(58, 1, .08, 400);
    this.renderer = new THREE.WebGLRenderer({canvas:$("scene"), antialias:true, powerPreference:"high-performance"});
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.15;
    this.loader = new GLTFLoader();
    this.models = new Map();
    this.data = new Map();
    this.markers = new Map();
    this.figures = new Map();
    this.lighting = new THREE.Group();
    this.winter = new WinterEnvironment();
    this.dayClock = new TownClock();
    this.scene.add(this.lighting);
    this.worldRoot = new THREE.Group();
    this.scene.add(this.worldRoot);
    this.avatar = new THREE.Group();
    this.scene.add(this.avatar);
    this.guardCone = null;
    this.raycaster = new THREE.Raycaster();
    this.yaw = 2.5; this.pitch = .42; this.dist = 3.6;
    this.eyePitch = 0;
    // 渲染分辨率系数：卡顿时下调、流畅后回升，高分屏核显不必手动降画质。
    this.renderScale = 1; this.frameCost = 0; this.scaleCooldown = 0;
    this.position = [0, 0]; this.foot = 0; this.stepLift = 0;
    this.jumpY = 0; this.jumpVel = 0;
    this.walkTime = 0; this.last = 0; this.moving = false;
    this.lastMoveSent = 0;
    this.holdStart = 0;
    this.route = []; this.goal = null;
    this.currentMap = null; this.currentLevel = 0;
    this.setupGameUI();
    this.applyI18n();
    // 浏览器的自动播放限制：页面要有一次点击或按键才允许出声。这里等第一次操作后补上音乐。
    const unlock = () => {
      if (this.musicOn) this.updateMusic();
      removeEventListener("pointerdown", unlock, true);
      removeEventListener("keydown", unlock, true);
    };
    addEventListener("pointerdown", unlock, true);
    addEventListener("keydown", unlock, true);
    this.boot();
    this.renderer.setAnimationLoop(time => this.frame(time));
  }

  t(key) { return window.townI18n ? window.townI18n.t(this.prefs.lang, key) : key; }
  tr(text) { return window.townI18n ? window.townI18n.phrase(this.prefs.lang, text) : text; }
  loadPrefs() {
    let saved = {};
    try { saved = JSON.parse(localStorage.getItem("apple-town-settings") || "{}") || {}; } catch { saved = {}; }
    const binds = {};
    if (saved.binds && typeof saved.binds === "object") for (const id of BIND_ORDER) if (BIND_CODE.test(saved.binds[id])) binds[id] = saved.binds[id];
    return {lang: saved.lang === "en" ? "en" : "zh", music:["auto","day","hearth","night","show","quiet"].includes(saved.music) ? saved.music : "auto",
            volume: Number.isFinite(saved.volume) ? clamp(saved.volume, 0, 1) : .7, binds,
            cam:["near","mid","far"].includes(saved.cam) ? saved.cam : "mid",
            indoorFirst: saved.indoorFirst === true,
            comfort: saved.comfort !== false, focusDot: saved.focusDot !== false,
            lookX: Number.isFinite(saved.lookX) ? clamp(saved.lookX,25,150) : null,
            lookY: Number.isFinite(saved.lookY) ? clamp(saved.lookY,25,150) : null,
            weather:saved.weather === "slow" ? "slow" : "cycle",
            sound: saved.sound !== false};
  }
  savePrefs() { localStorage.setItem("apple-town-settings", JSON.stringify(this.prefs)); }
  bindings() { return {...DEFAULT_BINDS, ...this.prefs.binds}; }

  applyI18n() {
    document.documentElement.lang = this.prefs.lang === "en" ? "en" : "zh-CN";
    document.querySelectorAll("[data-i18n-html]").forEach(el => { el.innerHTML = this.t(el.dataset.i18nHtml); });
    document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = this.t(el.dataset.i18n); });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(el => { el.placeholder = this.t(el.dataset.i18nPlaceholder); });
    document.querySelectorAll("[data-i18n-aria]").forEach(el => { el.setAttribute("aria-label", this.t(el.dataset.i18nAria)); });
    document.title = this.t("ui.title");
    this.syncViewButton();
    this.syncSoundLabel();
  }

  // 声音按钮的文字跟着开关状态走；换语言时也要重新刷一次。
  syncSoundLabel() {
    const button = $("game-sound");
    if (!button) return;
    button.textContent = this.musicOn ? this.t("ui.sound-on") : this.t("ui.sound-off");
  }

  // ---------- 登录与模式 ----------
  async boot() {
    try { this.state = await this.api.request("session"); }
    catch (error) { this.fatal(error.message); return; }
    this.setupAuthUI();
    if (!this.state.authenticated) { this.showEntry(); return; }
    // 每次登录后都先问一次：接自己的 API，还是离线进小镇。
    this.showMode();
  }
  fatal(text) { $("loading-title").textContent = "无法启动"; $("loading-message").textContent = text; $("progress").hidden = true; $("retry").hidden = false; }
  showEntry() {
    $("loading").hidden = true;
    for (const id of ["mode-screen", "game-screen"]) $(id).hidden = true;
    $("entry").hidden = false;
  }
  setupAuthUI() {
    const entry = $("entry"), film = $("entry-film");
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const canPlay = () => !entry.hidden && !document.hidden && !motion.matches;
    const syncFilm = () => {
      if (!canPlay()) { film.pause(); film.hidden = true; return; }
      if (!film.hasAttribute("src")) film.src = "/game/login-night.mp4";
      film.play().catch(() => { if (film.paused) film.hidden = true; });
    };
    film.onplaying = () => { film.hidden = !canPlay(); };
    film.onerror = () => { film.hidden = true; };
    new MutationObserver(syncFilm).observe(entry, {attributes:true, attributeFilter:["hidden"]});
    document.addEventListener("visibilitychange", syncFilm);
    motion.addEventListener("change", syncFilm);
    $("login-tab").onclick = () => this.authTab(false);
    $("register-tab").onclick = () => this.authTab(true);
    $("toggle-password").onclick = () => {
      const input = $("password");
      input.type = input.type === "password" ? "text" : "password";
    };
    $("auth-form").onsubmit = async event => {
      event.preventDefault();
      $("auth-error").textContent = "";
      const username = $("username").value.trim();
      const password = $("password").value;
      if (this.registering && password !== $("confirm").value) { $("auth-error").textContent = this.t("auth.mismatch"); return; }
      this.busy = true;
      try {
        this.state = await this.api.request(this.registering ? "register" : "login", {username, password});
        // 登录成功后先问一句：接自己的 API，还是离线进小镇。
        this.showMode();
      } catch (error) { $("auth-error").textContent = this.tr(error.message); }
      this.busy = false;
    };
  }
  authTab(registering, silent) {
    this.registering = registering;
    $("login-tab").classList.toggle("active", !registering);
    $("register-tab").classList.toggle("active", registering);
    $("confirm-wrap").hidden = !registering;
    $("auth-title").textContent = this.t(registering ? "auth.title-reg" : "auth.title");
    $("auth-subtitle").textContent = this.t(registering ? "auth.subtitle-reg" : "auth.subtitle");
    $("auth-submit").textContent = this.t(registering ? "auth.submit-reg" : "auth.submit");
    if (!silent) $("auth-error").textContent = "";
  }
  showMode() {
    $("loading").hidden = true;
    $("entry").hidden = true; $("game-screen").hidden = true; $("mode-screen").hidden = false;
    $("welcome").textContent = this.fill("mode.welcome", {name:this.state.username});
    $("choose-api").onclick = () => {
      this.fillApiFields();
      $("api-dialog").showModal();
    };
    $("close-api").onclick = () => $("api-dialog").close();
    $("api-form").onsubmit = async event => {
      event.preventDefault();
      $("api-error").textContent = "";
      this.busy = true;
      try {
        this.state = await this.api.request("config", {base_url:$("base-url").value.trim(), model:$("model").value.trim(),
          key:$("api-key").value.trim(), provider:$("api-provider").value});
        $("api-dialog").close();
        this.enterGame();
      } catch (error) { $("api-error").textContent = this.tr(error.message); }
      this.busy = false;
    };
    $("choose-offline").onclick = async () => {
      try { this.state = await this.api.request("mode", {mode:"offline"}); this.enterGame(); }
      catch (error) { $("mode-error").textContent = this.tr(error.message); }
    };
    $("resume").onclick = () => this.enterGame();
    $("mode-logout").onclick = async () => { await this.api.request("logout", {}); location.reload(); };
  }
  fill(key, map) { return Object.entries(map).reduce((text, [name, value]) => text.replaceAll("{" + name + "}", value), this.t(key)); }

  // 重新接模型时，把上次验证过的地址和模型名填回去，密钥出于安全不回填。
  fillApiFields() {
    const settings = this.state?.settings || {};
    $("api-provider").value = settings.provider || "auto";
    $("base-url").value = settings.base_url || "";
    $("model").value = settings.model || "";
    $("api-key").value = "";
  }

  // ---------- 3D 启动 ----------
  async enterGame() {
    $("entry").hidden = true; $("mode-screen").hidden = true;
    $("game-screen").hidden = false;
    $("loading").hidden = false;
    $("loading-title").textContent = this.t("ui.loading");
    // setupGameUI 已经在构造函数里绑过一次；这里再绑会让每个按键处理两遍（C 开了又关）。
    // 画布在隐藏状态下量不出宽高，显示后要重新量一次，否则渲染尺寸会一直停 0×0。
    this.resize();
    try {
      await this.loadWorld();
    } catch (error) { this.fatal(error.message + "（请确认 web/world 模型已导出）"); return; }
    $("loading").hidden = true;
    this.resize();
    this.applyState(this.state, true);
    this.applyPrefs();
    this.updateMusic();
    $("scene").focus();
  }

  async getData(key) {
    if (!this.data.has(key)) {
      const promise = fetch("/world/" + key + ".json").then(r => { if (!r.ok) throw new Error("找不到场景配置 " + key); return r.json(); })
        .catch(e => { this.data.delete(key); throw e; });
      this.data.set(key, promise);
    }
    return this.data.get(key);
  }
  async getModel(asset, showProgress) {
    if (this.models.has(asset)) return this.models.get(asset);
    const promise = this.loader.loadAsync("/world/" + asset, e => {
      if (showProgress && e.total) $("progress").value = clamp(e.loaded / e.total, 0, 1);
    }).then(gltf => {
      gltf.scene.userData.animations = gltf.animations || [];
      return gltf.scene;
    }).catch(e => { this.models.delete(asset); throw e; });
    this.models.set(asset, promise);
    return promise;
  }

  async loadWorld() {
    const [townData, castData] = await Promise.all([this.getData("town"), this.getData("characters")]);
    const [town, castScene, deerModel, skyModel] = await Promise.all([
      this.getModel(townData.asset, true), this.getModel(castData.asset), this.getModel("reindeer.glb"),
      this.getModel("winter_sky.glb")
    ]);
    this.winter.sky.load(skyModel);
    this.townModel = town;
    this.castMeta = castData.cast;
    this.castAnimations = {};
    for (const clip of (castScene.userData.animations || [])) this.castAnimations[clip.name] = clip;
    this.cast = new Map();
    for (const id of Object.keys(castData.cast)) {
      const node = castScene.getObjectByName(id);
      if (!node) throw new Error("角色模型缺少 " + id);
      this.cast.set(id, node);
    }
    const santa = this.cloneActor("santa");
    santa.scale.setScalar(1.52 / (castData.cast.santa.height || 1.52));
    this.character = santa;
    this.avatar.add(santa);
    this.deer = new Reindeer(deerModel, santa, sprite("雪坡驯鹿"));
    this.scene.add(deerModel);
    this.town = {data:townData, model:town};
    this.preloadInteriors();
  }
  cloneActor(id) {
    const source = this.cast.get(id);
    const actor = source.clone(true);
    this.rebind(actor, source);
    actor.traverse(node => {
      if (!node.isMesh || !node.material) return;
      const materials = Array.isArray(node.material) ? node.material : [node.material];
      const copies = materials.map(material => {
        const copy = material.clone();
        copy.userData.baseOpacity = copy.opacity ?? 1;
        return copy;
      });
      node.material = Array.isArray(node.material) ? copies : copies[0];
      node.castShadow = false;
    });
    const shades = actor.getObjectByName("sunglasses");
    if (shades) shades.visible = false;
    this.attachRig(actor, id);
    return actor;
  }

  // 蒙皮的骨架不能用普通 clone：这里把克隆体的骨骼重新接回它自己的皮肤。
  rebind(cloned, source) {
    const sourceBones = [];
    source.traverse(node => { if (node.isBone) sourceBones.push(node); });
    const clonedBones = [];
    cloned.traverse(node => { if (node.isBone) clonedBones.push(node); });
    if (!sourceBones.length || sourceBones.length !== clonedBones.length) return;
    const map = new Map(sourceBones.map((bone, index) => [bone, clonedBones[index]]));
    cloned.traverse(node => {
      if (!node.isSkinnedMesh) return;
      const bones = node.skeleton.bones.map(bone => map.get(bone) || bone);
      node.bind(new THREE.Skeleton(bones, node.skeleton.boneInverses), node.bindMatrix.clone());
    });
  }

  attachRig(actor, id) {
    let mesh = null;
    actor.traverse(node => { if (node.isSkinnedMesh && !mesh) mesh = node; });
    if (!mesh) return;
    const clips = {};
    for (const name of ["idle", "walk", "run", "talk", "jump"]) {
      const clip = this.castAnimations?.[id + "_" + name];
      if (clip) clips[name] = clip;
    }
    if (!Object.keys(clips).length) return;
    const rig = { owner: actor, clips, mixer: new THREE.AnimationMixer(actor), actions: {}, current: null };
    for (const [name, clip] of Object.entries(clips)) {
      const action = rig.mixer.clipAction(clip);
      if (name === "jump") {
        action.setLoop(THREE.LoopOnce, 1);
        action.clampWhenFinished = true;
      }
      action.enabled = true;
      action.setEffectiveWeight(1);
      rig.actions[name] = action;
    }
    actor.userData.rig = rig;
    this.playClip(actor, "idle", 0);
  }

  playClip(owner, name, fade = .18) {
    const rig = owner?.userData?.rig;
    if (!rig || !rig.actions[name] || rig.current === name) return;
    const next = rig.actions[name];
    const previous = rig.actions[rig.current];
    next.reset().setEffectiveTimeScale(1).setEffectiveWeight(1).play();
    if (previous && previous !== next) next.crossFadeFrom(previous, fade, false);
    rig.current = name;
  }

  rigsOf(group) {
    const rigs = [];
    group.traverse(node => { if (node.userData?.rig) rigs.push(node.userData.rig); });
    return rigs;
  }
  makeActor(signature, label) {
    const group = new THREE.Group();
    if (signature === "kids") {
      [["pip", -.46, .12, .45], ["archie", .02, -.06, .1], ["didi", .42, .14, -.25]].forEach(([id, x, z, yaw]) => {
        const child = this.cloneActor(id);
        child.position.set(x, 0, z);
        child.rotation.y = yaw;
        group.add(child);
      });
    } else group.add(this.cloneActor(signature));
    if (label) {
      const name = sprite(this.tr(label));
      name.position.y = (this.castMeta[signature]?.height || 1.5) + .2;
      name.scale.multiplyScalar(.8);
      group.add(name);
    }
    return {group, signature, label, phase: Math.random() * Math.PI * 2, ground: 0};
  }
  releaseActor(entry) {
    this.scene.remove(entry.group);
    entry.group.traverse(node => {
      if (node.isMesh && node.material) {
        const materials = Array.isArray(node.material) ? node.material : [node.material];
        materials.forEach(material => material.dispose());
      }
      if (node.isSprite && node.material) { node.material.map?.dispose(); node.material.dispose(); }
    });
  }
  async preloadInteriors() {
    for (const key of ["flower", "bakery", "workshop", "library", "community"]) {
      try {
        const data = await this.getData(key);
        await this.getModel(data.asset, false);
      } catch {}
    }
  }

  async switchScene(sceneId, position) {
    const info = this.state.world.scenes[sceneId];
    if (this.currentMap === info.map) {
      this.currentLevel = info.level;
      this.setNav(info, position);
      return;
    }
    document.body.dataset.loading = "true";
    $("loading").hidden = false;
    $("loading-title").textContent = this.t("ui.loading");
    try {
      const data = await this.getData(info.map);
      const model = await this.getModel(data.asset, true);
      for (const child of [...this.worldRoot.children]) this.worldRoot.remove(child);
      this.worldRoot.add(model);
      this.currentModel = model;
      this.currentMap = info.map;
      this.currentLevel = info.level;
      this.currentData = data;
      this.setNav(info, position);
      this.syncMarkers(this.state.world.objects);
      this.syncFigures(this.state);
      this.resize();
    } catch (error) { this.fatal(error.message); return; }
    $("loading").hidden = true;
    document.body.dataset.loading = "false";
  }
  setNav(info, position) {
    this.resetComfortCamera();
    if (info.map !== "town") this.pitch = Math.max(.04, this.pitch);
    const stairFloor = info.map === "flower" && info.level === 0;
    this.nav = new Navigation(this.currentData.levels[info.level], stairFloor ? .42 : 1.8);
    this.position = position.slice();
    const spot = this.standNear(position);
    if (spot) this.position = spot;
    this.foot = this.nav.elevation(...this.position) ?? 0;
    this.route = []; this.goal = null;
    this.lightScene(info);
  }

  // 存档点若落在实体格里（碰撞网格更新过），就近落到能站的一格，别让人一进来就动不了。
  standNear(position) {
    if (this.nav.elevation(...position) !== null) return position;
    const step = this.nav.step;
    const [col0, row0] = [Math.round((position[0] - this.nav.x) / step), Math.round((position[1] - this.nav.y) / step)];
    const reach = Math.ceil(3.0 / step);
    const open = (col, row) => this.nav.open(this.nav.index(col, row));
    let best = null;
    for (let dr = -reach; dr <= reach; dr++) {
      for (let dc = -reach; dc <= reach; dc++) {
        const col = col0 + dc, row = row0 + dr;
        if (!open(col, row)) continue;
        const point = this.nav.point(this.nav.index(col, row));
        const exits = [[1, 0], [-1, 0], [0, 1], [0, -1]].filter(([a, b]) => open(col + a, row + b)).length;
        // 三面是墙的位置往后退一格的分，尽量挑能走开的地方。
        const score = Math.hypot(point[0] - position[0], point[1] - position[1]) + (exits <= 1 ? 2 : exits === 2 ? .8 : 0);
        if (best === null || score < best[0]) best = [score, point];
      }
    }
    return best ? best[1] : position;
  }

  // 图书馆立面同时被「纯黑」与「藏青线条」两套合批网格画了一遍，两片三角形严丝合缝地
  // 共面，深度值一样，转动镜头时谁前谁后就来回翻，于是半圆窗那块一直闪。
  // 把黑色那层整体往后压一丁点，让藏青线条稳定地盖住它。
  fixFacadeDepth(model) {
    if (!model || model.userData.facadeDepth) return;
    model.userData.facadeDepth = true;
    model.traverse(node => {
      if (!node.isMesh || !node.material) return;
      const materials = Array.isArray(node.material) ? node.material : [node.material];
      for (const material of materials) {
        if (/^TS_(?:black|iron_black)$/i.test(material.name || "")) {
          material.polygonOffset = true;
          material.polygonOffsetFactor = 1;
          material.polygonOffsetUnits = 2;
        }
      }
    });
  }

  lightScene(info) {
    this.lighting.clear();
    const night = !!info.night;
    const town = info.map === "town";
    if (town && this.currentMap === "town") {
      this.winter.buildForest(this.currentModel);
      this.fixFacadeDepth(this.currentModel);
      this.lighting.add(this.winter.group);
      this.scene.background = this.winter.fog.color;
      this.scene.fog = this.winter.fog;
    } else {
      this.renderer.toneMappingExposure = 1.15;
      this.scene.background = new THREE.Color(night ? "#0c141c" : "#3d4a41");
      this.scene.fog = null;
      this.lighting.add(new THREE.HemisphereLight(night ? "#2c3a4a" : "#fff0d7", night ? "#191d18" : "#8a7a63", night ? .5 : 1.5));
      if (!night) {
        const fill = new THREE.DirectionalLight("#ffe5bd", .9);
        fill.position.set(-8, 12, 10);
        this.lighting.add(fill);
      }
    }
    const lamps = this.currentData?.lamps || [];
    this.streetLights = [];
    // 室内保留主灯，再优先覆盖尚未照亮的位置，避免舞台或柜台的邻灯重复占用着色开销。
    const selected = [];
    if (!town) {
      const pool = [...lamps];
      const weight = lamp => lamp.energy * Math.min(1, ...selected.map(other =>
        lamp.position.reduce((d, x, i) => d + (x - other.position[i]) ** 2, 0) / 36));
      while (pool.length && selected.length < 3) {
        pool.sort((a, b) => weight(b) - weight(a));
        selected.push(pool.shift());
      }
    }
    for (const lamp of (town ? lamps : selected)) {
      const energy = night ? lamp.energy * .9 : lamp.energy * (town ? .35 : .6);
      const light = new THREE.PointLight(new THREE.Color().setRGB(...lamp.color), clamp(energy * .055, 0, 30), 13);
      light.position.set(lamp.position[0], lamp.position[2], -lamp.position[1]);
      if (town) this.streetLights.push({light, power:light.intensity});
      this.lighting.add(light);
    }
    $("night-vignette").hidden = !night;
  }

  // ---------- 状态同步 ----------
  applyState(state, initial=false) {
    const previous = this.state;
    this.state = state;
    const p = state.progress;
    if (!!previous?.progress?.riding !== this.riding) {
      this.position = p.position.slice();
      this.foot = this.nav.elevation(...p.position) ?? 0;
      this.route = [];
      this.goal = null;
      this.jumpY = this.jumpVel = this.stepLift = 0;
      this.lastSentPos = null;
      this.character.position.set(0, 0, 0);
      this.character.rotation.x = 0;
      this.resetComfortCamera();
    }
    const info = state.world.scenes[p.scene];
    $("location").textContent = info.name;
    this.dayClock.sync(p);
    this.updateTimeLabel();
    $("game-error").textContent = "";
    if (initial || previous?.progress?.scene !== p.scene) {
      this.switchScene(p.scene, p.position);
      this.markers.forEach(marker => { this.scene.remove(marker.group); marker.dispose(); });
      this.markers.clear();
    }
    if (initial || previous?.progress?.phase !== p.phase) this.lightScene(info);
    this.syncMarkers(state.world.objects);
    if (this.carriedId !== p.carrying) {
      this.carriedProp?.removeFromParent();
      this.carriedId = p.carrying;
      this.carriedProp = p.carrying ? makeProp(p.carrying) : null;
    }
    if (this.carriedProp) {
      const holder = this.riding ? this.deer.body : this.avatar;
      if (this.carriedProp.parent !== holder) {
        if (this.riding) this.carriedProp.position.set(0,.27,-.54);
        else this.carriedProp.position.set(0,.46,.29);
        holder.add(this.carriedProp);
      }
    }
    this.syncFigures(state);
    this.syncHud(p);
    $("interact").style.bottom = this.riding ? "calc(100% - 125px)" : "";
    this.syncDialogue(p, previous);
    this.updateMusic();
    if (previous && p.detected > previous.progress.detected) $("warning-dialog").showModal();
    $("warning-ok").onclick = () => $("warning-dialog").close();
    if (p.cutscene_at && !p.ending) this.cinema = {start:p.cutscene_at};
    else if (p.ending) { this.cinema = null; $("cinema").hidden = true; }
    $("save-status").textContent = this.state.updated_at ? "" : "";
    if (!p.alias && !this.aliasShown) { this.aliasShown = true; $("alias-dialog").showModal(); }
    $("restart").hidden = !p.ending;
  }

  syncMarkers(objects) {
    const seen = new Set();
    const groundAt = (x, y) => this.nav?.elevation(x, y) ?? 0;
    for (const obj of objects) {
      if (this.markers.has(obj.id)) { this.markers.get(obj.id).refresh(obj, groundAt(obj.x, obj.y)); }
      else {
        const marker = new Marker(obj, groundAt(obj.x, obj.y));
        this.markers.set(obj.id, marker);
        this.scene.add(marker.group);
      }
      const marker=this.markers.get(obj.id), p=this.state.progress;
      const model=this.state.world.scenes[p.scene].map===this.currentMap?this.currentModel:null;
      marker.setProp(propKey(obj,p),()=>{
        if(!model || obj.id==="dropped" || this.currentMap==="town")return 0;
        const pos=marker.group.position;
        const floor=this.nav?.elevation(obj.x,obj.y) ?? (this.currentLevel ? this.foot : 0);
        model.updateWorldMatrix(true,true);
        const ray=new THREE.Raycaster(new THREE.Vector3(pos.x,floor+1.40,pos.z),new THREE.Vector3(0,-1,0),0,1.5);
        const hit=ray.intersectObject(model,true).find(h=>{
          for(let n=h.object;n;n=n.parent)if(!n.visible)return false;
          return h.face && h.face.normal.clone().transformDirection(h.object.matrixWorld).y>.62;
        });
        return (hit?.point.y ?? floor)-pos.y;
      },model);
      seen.add(obj.id);
    }
    for (const [id, marker] of this.markers) {
      if (!seen.has(id)) { this.scene.remove(marker.group); marker.dispose(); this.markers.delete(id); }
    }
  }

  syncFigures(state) {
    const want = new Map();
    const p = state.progress;
    const here = (x, y) => [x, this.nav?.elevation(x, y) ?? 0, -y];
    if (p.scene === "flower") {
      if (!p.phase.startsWith("night")) {
        const nora = state.world.objects.find(o => o.id === "nora");
        if (nora) want.set("nora", {color:0xc46a82, name:"诺拉", at:here(nora.x, nora.y)});
        want.set("rose", {color:0x8c5b62, name:"萝丝", at:here(1.8, .6)});
        want.set("finn", {color:0x5a6e5c, name:"芬恩", at:here(3.4, 2.2)});
      }
    } else if (p.scene === "bakery") want.set("hank", {color:0x9c6b4a, name:"汉克", at:here(3.0, -1.6)});
    else if (p.scene === "workshop") want.set("gwen", {color:0x6b5a7c, name:"格温", at:here(.8, 1.8)});
    else if (p.scene === "library") want.set("ada", {color:0x5f7a86, name:"艾达", at:here(4.6, -1.5)});
    else if (p.scene === "town") {
      // 诺拉的坐标以服务端下发的对象为准，不在客户端写死，
      // 否则服务端调整站位（比如她曾经站进喷泉里）时前端不会跟着变。
      const nora = state.world.objects.find(o => o.id === "nora");
      if (nora) want.set("nora", {color:0xc46a82, name:"诺拉", at:here(nora.x, nora.y)});
      if (p.phase !== "night") want.set("kids", {color:0x7d8a5c, name:"三个孩子", at:here(7, -5)});
    }
    const guard = state.world.guard;
    if (guard) want.set("guard", {color:0x8c4c42, name:guard.name, at:[guard.x, this.nav?.elevation(guard.x, guard.y) ?? 0, -guard.y], guard});
    for (const [id, figure] of this.figures) {
      if (!want.has(id)) { this.releaseActor(figure); this.figures.delete(id); }
    }
    for (const [id, spec] of want) {
      const signature = id === "kids" ? "kids" : id === "guard" ? (spec.name === "萝丝" ? "rose" : "finn") : id;
      let figure = this.figures.get(id);
      if (!figure || figure.signature !== signature) {
        if (figure) this.releaseActor(figure);
        figure = this.makeActor(signature, id === "guard" ? spec.name : spec.name);
        this.figures.set(id, figure);
        this.scene.add(figure.group);
      }
      figure.ground = spec.at[1];
      figure.group.position.set(spec.at[0], spec.at[1], spec.at[2]);
      if (spec.guard) {
        const angle = spec.guard.angle;
        figure.group.rotation.y = Math.atan2(Math.cos(angle), -Math.sin(angle));
        this.updateGuardCone(spec.guard, spec.at);
      }
    }
    if (!guard && this.guardCone) { this.scene.remove(this.guardCone); this.guardCone = null; }
  }
  updateCast(dt) {
    for (const figure of this.figures.values()) {
      figure.group.position.y = figure.ground + Math.sin(this.walkTime * 1.5 + figure.phase) * .012;
      const talking = this.state?.progress?.speaker === figure.label;
      for (const rig of this.rigsOf(figure.group)) {
        this.playClip(rig.owner, talking ? "talk" : "idle", .3);
        rig.mixer.update(dt);
      }
    }
  }
  updateGuardCone(guard, at) {
    if (!this.guardCone) {
      const geometry = new THREE.CircleGeometry(1, 18, -.62, 1.24);
      geometry.rotateX(-Math.PI / 2);
      this.guardCone = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({color:0xf0c276, transparent:true, opacity:.16, side:THREE.DoubleSide, depthWrite:false}));
      this.guardCone.renderOrder = 3;
      this.scene.add(this.guardCone);
    }
    this.guardCone.position.set(at[0], at[1] + .08, at[2]);
    this.guardCone.rotation.y = guard.angle;
    this.guardCone.scale.setScalar(guard.radius);
  }

  syncHud(p) {
    const hotbar = $("hotbar");
    hotbar.replaceChildren();
    const entries = Object.entries(p.inventory || {});
    for (let i = 0; i < 6; i++) {
      const button = document.createElement("button");
      button.type = "button";
      const entry = entries[i];
      if (entry) {
        const [item, count] = entry;
        const zhName = ({glasses:"旧墨镜",socks:"袜子",thread:"线团",cotton:"棉花",buttons:"纽扣",paint:"颜料",ribbon:"缎带",cookies:"圣诞饼干",card:"邀请卡",coin:"硬币",flower:"花盆",flags:"彩旗"})[item] || item;
        button.innerHTML = `<span class="num">F${i + 1}</span><i>${GLYPHS[item] || "•"}</i><em>${this.tr(zhName)}${count > 1 ? "×" + count : ""}</em>`;
        button.dataset.item = item;
        button.onclick = () => this.useSlot(item);
      } else {
        button.innerHTML = `<span class="num">F${i + 1}</span><i style="opacity:.25">·</i>`;
        button.disabled = true;
      }
      hotbar.append(button);
    }
    $("carry-status").hidden = !p.carrying;
    $("drop-item").hidden = this.riding;
    if (p.carrying) {
      const name = BIG_NAMES[p.carrying] || p.carrying;
      $("carry-label").textContent = this.riding ? name + " · 已放在鹿鞍后" : "抱着：" + name + " · 走得慢";
    }
    $("current-goal").textContent = this.tr(this.state.world.goal) || this.state.world.goal;
    const list = $("task-list");
    list.replaceChildren();
    const modules = [["puppets","三只木偶"],["backdrop","舞台背景"],["curtain","布帘"],["lights","灯串"],["cookies","圣诞点心"]];
    for (const [key, label] of modules) {
      const row = document.createElement("div");
      row.textContent = this.tr("task." + key) || label;
      row.className = p.prepared[key] ? "done" : "";
      list.append(row);
    }
    const clues = $("clue-list");
    clues.replaceChildren();
    for (const clue of p.clues || []) { const row = document.createElement("div"); row.textContent = this.tr(clue) || clue; clues.append(row); }
    $("nora-location").textContent = this.state.world.nora_scene ? this.fill("ui.nora-at", {place:this.t("place." + this.state.world.nora_scene) || this.state.world.nora_scene}) : "";
    const chatLog = $("chat-log");
    chatLog.replaceChildren();
    for (const item of (p.chat || []).slice(-12)) {
      const row = document.createElement("p");
      const who = item.role === "user" ? (p.alias || "你") : "诺拉";
      row.innerHTML = `<b>${who}</b>：${item.content}`;
      chatLog.append(row);
    }
    chatLog.scrollTop = chatLog.scrollHeight;
    if (this.journalDirty) return;
    if ($("journal").value !== (p.journal || "")) $("journal").value = p.journal || "";
  }

  syncDialogue(p, previous) {
    if (p.message && p.message !== previous?.progress?.message) {
      $("dialogue").hidden = false;
      $("speaker").textContent = this.tr(p.speaker) || p.speaker;
      $("dialogue-text").textContent = this.tr(p.message) || p.message;
      if (p.speaker === "诺拉" && p.phase !== "night") this.speakBlip(470);
      else if (p.speaker !== "旁白") this.speakBlip(250);
    }
  }
  speakBlip(base) {
    try {
      this.audioCtx ??= new (window.AudioContext || window.webkitAudioContext)();
      const now = this.audioCtx.currentTime;
      for (let i = 0; i < Math.min(10, 4 + i); i++) {}
      for (let i = 0; i < 8; i++) {
        const osc = this.audioCtx.createOscillator(), gain = this.audioCtx.createGain();
        osc.type = i % 3 ? "triangle" : "sawtooth";
        osc.frequency.value = base * (1 + (i % 5) * .07);
        gain.gain.setValueAtTime(.0001, now + i * .09);
        gain.gain.linearRampToValueAtTime(.015 * this.prefs.volume, now + i * .09 + .01);
        gain.gain.exponentialRampToValueAtTime(.0001, now + i * .09 + .06);
        osc.connect(gain); gain.connect(this.audioCtx.destination);
        osc.start(now + i * .09); osc.stop(now + i * .09 + .07);
      }
    } catch {}
  }

  // ---------- 音乐 ----------
  updateTimeLabel() {
    const clock = this.dayClock;
    const phase = clock.period(this.state.progress.ending);
    const minute = Math.floor(clock.hour*60);
    const pad = n => String(n).padStart(2,"0");
    const label = this.t("phase." + phase);
    $("phase-name").textContent = clock.transition ? label :
      label + " · " + pad(Math.floor(minute/60)) + ":" + pad(minute%60);
    this.lastMinute = minute;
    this.skyPhase = phase;
  }
  updateMusic() {
    if (!this.musicOn || !this.state?.progress) return;
    const p = this.state.progress;
    let id = this.prefs.music;
    const phase = this.skyPhase || p.phase;
    if (id === "auto") id = phase === "night" ? "night" : phase === "christmas" ? "show" : phase === "dusk" ? "hearth" : (p.scene === "town" ? "day" : "hearth");
    if (this.track !== id) {
      this.track = id;
      this.musicAudio ??= new Audio();
      this.musicAudio.loop = true;
      this.musicAudio.preload = "auto";
      this.musicAudio.src = "/audio/" + encodeURIComponent(MUSIC_FILES[id] + ".mp3");
      this.musicAudio.volume = this.prefs.volume * .8;
      this.musicAudio.addEventListener("error", () => this.flash("这段音乐没能载入：" + MUSIC_FILES[id]));
    }
    this.musicAudio?.play().catch(() => {});
  }
  setSound(on) {
    this.musicOn = on;
    this.prefs.sound = on;
    this.savePrefs();
    if (on) this.updateMusic();
    else this.musicAudio?.pause();
    this.syncSoundLabel();
  }

  // ---------- 交互 ----------
  candidates() {
    if (!this.state || !this.nav) return [];
    const p = this.state.progress;
    const objects = this.state.world.objects;
    const rows = [];
    if (this.riding) return [{obj:{id:"dismount"}, d:0}];
    if (p.scene === "town" && this.deer?.point) {
      const [x,y] = this.deer.point;
      const d = Math.hypot(x-this.position[0], y-this.position[1]);
      if (d <= 2.2) rows.push({obj:{id:"reindeer", label:"雪坡驯鹿"}, d});
    }
    for (const obj of objects) {
      const d = Math.hypot(obj.x - this.position[0], obj.y - this.position[1]);
      if (obj.id === "stairs" && this.currentMap === "flower" && (d > .85 || this.foot < 2.8)) continue;
      if (d <= REACH) rows.push({obj, d});
    }
    rows.sort((a, b) => a.d - b.d);
    return rows;
  }
  prompt() {
    const rows = this.candidates();
    const best = rows[0];
    const button = $("interact");
    if (!best) { button.hidden = true; this.holdCandidate = null; $("hold-progress").hidden = true; return; }
    const obj = best.obj;
    if (obj.id === "dismount" || obj.id === "reindeer") {
      const keys = this.bindings();
      button.textContent = this.keyLabel(keys.pickup) + (this.riding
        ? " · 下鹿   " + this.keyLabel(keys.view) + " · 切换视角" : " · 雪坡驯鹿");
      button.hidden = false;
      this.holdCandidate = null;
      return;
    }
    let verb = "互动";
    if (obj.kind === "door") verb = obj.dest === "town" ? "离开" : "进入";
    else if (["glasses","socks","thread","cotton","buttons","paint"].includes(obj.id)) verb = "拿起";
    else if (obj.id === "cardboard" || obj.id === "lightbox") verb = "抱起";
    else if (obj.id.startsWith("hide")) verb = "躲进";
    else if (obj.id === "carousel") verb = "投币乘坐";
    else if (obj.id === "bedside") verb = "放邀请卡（按住）";
    else if (obj.kind === "npc") verb = "交谈";
    else if (obj.id.startsWith("save")) verb = "挂画";
    button.textContent = "E · " + verb + " · " + (this.tr(obj.label) || obj.label);
    button.hidden = false;
    this.holdCandidate = obj.id === "bedside" ? obj : null;
    for (const [id, marker] of this.markers) marker.setNear(id === obj.id, this.last / 1000);
  }
  async interact() {
    const best = this.candidates()[0];
    if (!best || this.busy || this.stairPending) return;
    const obj = best.obj;
    if (obj.id === "dismount") return this.deerAction("dismount");
    if (obj.id === "reindeer") {
      if (this.jumpY || this.jumpVel) return;
      this.route = [];
      this.goal = null;
      this.keys.clear();
      document.exitPointerLock?.();
      this.choose("雪坡驯鹿", [
        {label:"骑上驯鹿", value:"mount"}, {label:"摸摸鹿角", value:"pet_deer"}
      ], action => this.deerAction(action));
      return;
    }
    if (obj.id === "stairs") {
      this.stairPending = true;
      const scene = this.state.progress.scene;
      const pos = this.position.map(v => +v.toFixed(2));
      try {
        await this.moveTask;
        if (this.state.progress.scene !== scene) return;
        if (this.state.progress.position.some((v, i) => v !== pos[i]))
          await this.postMove(pos, !!this.sprinting);
        if (this.state.progress.scene === scene)
          await this.action("interact", {target:obj.id});
      } finally { this.stairPending = false; }
      return;
    }
    if (obj.kind === "door") { await this.action("interact", {target:obj.id}); return; }
    if (obj.id === "carousel") {
      this.choose(this.t("choice.horse"), ["栗色小马","白色小马","灰色小马"].map(l => ({label:this.tr(l) || l, value:l})),
        value => this.action("interact", {target:"carousel", choice:value}));
      return;
    }
    if (obj.id === "wrapping" && this.state.progress.card_step === 0) {
      this.choose(this.t("choice.cover"), ["木偶","圣诞树","星星"].map(l => ({label:this.tr(l) || l, value:l})),
        value => this.action("interact", {target:"wrapping", choice:value}));
      return;
    }
    if (obj.id.startsWith("save")) { this.openSave(obj); return; }
    if (obj.kind === "hide") { await this.action("interact", {target:obj.id}); return; }
    if (obj.kind === "npc") {
      if (obj.id === "nora") { await this.action("interact", {target:"nora"}); $("chat-box").hidden = false; $("chat-input").focus(); return; }
      if (this.state.progress.scene === "town" && obj.id === "kids") { await this.action("interact", {target:"kids"}); return; }
      await this.action("interact", {target:obj.id});
      return;
    }
    if (obj.id === "bedside") { this.beginHold(); return; }
    await this.action("interact", {target:obj.id});
  }
  get riding() {
    return this.state?.progress?.scene === "town" && !!this.state.progress.riding;
  }
  async deerAction(kind) {
    if (this.deerPending) return;
    this.deerPending = true;
    this.keys.clear();
    try {
      await this.moveTask;
      const pos = this.position.slice();
      if (pos.some((v,i) => v !== this.state.progress.position[i]))
        await this.postMove(pos, !!this.sprinting);
      const state = await this.api.request("action", {action:kind, revision:this.state.revision});
      this.applyState(state);
      if (kind === "pet_deer") {
        this.deer.petTime = 1.7;
        const [x, y] = state.world.deer.position;
        this.avatar.rotation.y = Math.atan2(x-this.position[0], this.position[1]-y);
        this.speakBlip(880);
      }
      if (kind === "mount") {
        this.deer.petTime = 0;
        $("dialogue").hidden = true;
        this.avatar.rotation.y = this.yaw + Math.PI;
      }
    } catch (error) {
      if (error.status === 409) this.applyState(await this.api.request("session"), true);
      this.flash(error.message);
    } finally {
      this.deerPending = false;
    }
  }
  beginHold() {
    if (this.holding) return;
    this.holding = true;
    this.holdStart = performance.now();
    $("hold-progress").hidden = false;
    this.action("hold_card", {start:true}).catch(() => {});
  }
  endHold() {
    if (!this.holding) return;
    const held = (performance.now() - this.holdStart) / 1000;
    this.holding = false;
    $("hold-progress").hidden = true;
    $("hold-progress").firstElementChild.style.width = "0";
    if (held >= 2.05) this.action("hold_card", {}).catch(() => {});
  }
  choose(title, options, onPick) {
    $("choice-title").textContent = title;
    const board = $("choice-options");
    board.replaceChildren();
    $("choice-error").textContent = "";
    for (const option of options) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = option.label;
      button.onclick = () => { $("choice-dialog").close(); onPick(option.value); };
      board.append(button);
    }
    $("close-choice").onclick = () => $("choice-dialog").close();
    $("choice-dialog").showModal();
  }
  openSave(obj) {
    $("save-title").textContent = obj.label;
    const board = $("save-options");
    board.replaceChildren();
    $("save-error").textContent = "";
    const slots = this.state.slots || [];
    for (let slot = 1; slot <= 3; slot++) {
      const info = slots.find(item => item.slot === slot);
      const row = document.createElement("div");
      row.style.display = "flex"; row.style.gap = "8px"; row.style.alignItems = "center";
      const label = document.createElement("span");
      label.style.flex = "1";
      label.textContent = info ? `${info.alias} · ${this.tr("phase." + info.phase) || info.phase}` : this.t("save.empty");
      row.append(label);
      const save = document.createElement("button");
      save.type = "button"; save.textContent = this.t("save.store");
      save.onclick = () => this.action("save_slot", {slot}).then(() => $("save-dialog").close()).catch(e => $("save-error").textContent = this.tr(e.message));
      row.append(save);
      if (info) {
        const load = document.createElement("button");
        load.type = "button"; load.textContent = this.t("save.load");
        load.onclick = () => this.action("load_slot", {slot}).then(() => $("save-dialog").close()).catch(e => $("save-error").textContent = this.tr(e.message));
        row.append(load);
      }
      board.append(row);
    }
    $("save-dialog").showModal();
  }
  async useSlot(item) {
    if (item === "glasses") { await this.action("glasses", {}); return; }
    if (["socks","thread","cotton","buttons","paint"].includes(item)) { this.action("drop_item", {item}).catch(e => this.flash(e.message)); return; }
    if (item === "cookies") { this.action("drop_item", {item}).catch(e => this.flash(e.message)); return; }
    this.flash(this.t("ui.no-use"));
  }
  flash(text) { $("game-error").textContent = this.tr(text) || text; setTimeout(() => { if ($("game-error").textContent === (this.tr(text) || text)) $("game-error").textContent = ""; }, 2600); }

  async action(kind, data = {}) {
    if (!this.state) return;
    this.busy = true;
    try {
      const state = await this.api.request("action", {action:kind, revision:this.state.revision, ...data});
      if (kind === "load_slot" || kind === "restart") this.dayClock.sync(state.progress, true);
      this.applyState(state);
    } catch (error) {
      if (error.status === 409) { try { this.state = await this.api.request("session"); this.applyState(this.state, true); } catch {} }
      else if (kind !== "move") this.flash(error.message);
      else { try { this.state = await this.api.request("session"); this.applyState(this.state, true); } catch {} }
    }
    this.busy = false;
  }

  // ---------- 移动与相机 ----------
  walkable(x, y, foot) {
    const height = this.nav.elevation(x, y);
    if (height === null) return null;
    if (foot !== undefined && Math.abs(height - foot) > this.nav.maxStep) return null;
    return height;
  }
  thresholdAt(x, y) {
    if (this.state?.progress?.scene !== "town") return null;
    for (const t of THRESHOLDS) {
      if (x >= t.x1 && x <= t.x2 && y >= t.y1 && y <= t.y2) return t;
    }
    return null;
  }
  entryBlocked(px, py) {
    if (this.riding) {
      const p = this.state.progress;
      const needsShades = !p.glasses && !p.ending && p.phase !== "night" && py < 24;
      if (needsShades || !onSlope(this.state.world.deer.slope, this.nav, px, py)) {
        if (performance.now() > (this.boundaryHint || 0)) {
          this.flash(needsShades ? "进入小镇前请先戴上旧墨镜。" : "已到雪坡边缘，下鹿后可步行进镇。");
          this.boundaryHint = performance.now()+2600;
        }
        return true;
      }
    }
    const t = this.thresholdAt(px, py);
    // 只有跳得比门槛高才能越过；在地面时它和墙一样过不去。
    if (t && this.jumpY < t.h - 0.06) return true;
    return this.walkable(px, py, this.foot) === null;
  }
  tryStep(dx, dy) {
    const steps = Math.max(1, Math.ceil(Math.hypot(dx, dy) / (this.nav.step * .45)));
    let moved = false;
    for (let i = 0; i < steps; i++) {
      if (!this.stepPart(dx / steps, dy / steps)) break;
      moved = true;
    }
    return moved;
  }
  stepPart(dx, dy) {
    const [x, y] = this.position;
    const blockX = dx !== 0 && this.entryBlocked(x + dx, y);
    const blockY = dy !== 0 && this.entryBlocked(x, y + dy);
    if (blockX || blockY || this.entryBlocked(x + dx, y + dy)) {
      if (dx && !blockX) { dy = 0; }
      else if (dy && !blockY) { dx = 0; }
      else return false;
    }
    if (Math.abs(dx) + Math.abs(dy) < 1e-4) return false;
    const height = this.walkable(x + dx, y + dy, this.foot);
    this.position = [x + dx, y + dy];
    // 往上迈台阶要立刻抬脚到位。之前统一用慢速插值，人已经走进台阶里，
    // 脚还在下面，看起来就是穿模；向下的落差反而可以慢慢落。
    const rise = height - this.foot;
    if (rise > 0.012) {
      this.foot = height;
      // 迈台阶时把身体再抬高一点，像真的跨上去，收尾再落回。
      this.stepLift = Math.min(0.30, rise + 0.16);
    } else {
      this.foot = THREE.MathUtils.lerp(this.foot, height, .5);
    }
    const heading = Math.atan2(dx, -dy);
    const turn = Math.atan2(Math.sin(heading - this.avatar.rotation.y), Math.cos(heading - this.avatar.rotation.y));
    this.avatar.rotation.y += turn * .35;
    return true;
  }
  inputDirection() {
    const b = this.bindings();
    const has = (...codes) => codes.some(code => this.keys.has(code));
    const forward = Number(has(b.up, "ArrowUp")) - Number(has(b.down, "ArrowDown"));
    const right = Number(has(b.right, "ArrowRight")) - Number(has(b.left, "ArrowLeft"));
    if (!forward && !right) return null;
    const s = Math.sin(this.yaw), c = Math.cos(this.yaw);
    const length = Math.hypot(forward, right);
    return [(-s * forward + c * right) / length, (c * forward + s * right) / length];
  }
  startJump() {
    if (this.riding || this.deerPending) return;
    // 只有踩在地面上才能起跳，空中不能二段跳；过场、旋转木马和场景未加载时也不响应。
    if (!this.nav || this.jumpY > 0 || this.jumpVel) return;
    if (this.state?.progress?.cutscene_at && !this.state?.progress?.ending) return;
    const ride = this.state?.progress?.carousel_at;
    if (ride && (Date.now() / 1000 - ride) < 7 && this.state.progress.scene === "town") return;
    this.jumpVel = JUMP_SPEED;
  }
  updateMovement(dt) {
    if (this.stairPending || this.deerPending) return;
    // 走路不跟网络请求绑在一起。公网往返要几百毫秒，若用 busy 卡住，人就会一顿一顿，甚至完全迈不开步。
    if (!this.nav || (this.state?.progress?.cutscene_at && !this.state?.progress?.ending)) return;
    const locked = !!this.state?.world?.blocked;
    let moved = false;
    const direction = this.inputDirection();
    if (direction) {
      this.route = []; this.goal = null;
      const sprint = this.keys.has("ShiftLeft") || this.keys.has("ShiftRight");
      const speed = this.riding ? this.state.world.deer.slope.speed
        : (sprint ? 5.4 : 3.2) * (this.state.progress.carrying ? .72 : 1);
      let dx = direction[0] * speed * dt, dy = direction[1] * speed * dt;
      // 没戴墨镜时不能再往镇里走，但可以沿围栏走回公园。
      if (locked && dy < 0) {
        dy = 0;
        if (performance.now() - (this.lockTold || 0) > 2800) {
          this.lockTold = performance.now();
          this.flash("先回公园捡起旧墨镜，再进城。");
        }
      }
      moved = Math.abs(dx) + Math.abs(dy) > 1e-4 && this.tryStep(dx, dy);
      this.sprinting = sprint;
    } else if (this.goal === "reindeer" && this.deer?.point &&
               Math.hypot(this.deer.point[0]-this.position[0], this.deer.point[1]-this.position[1]) <= 1.7 &&
               onSlope(this.state.world.deer.slope, this.nav, ...this.position)) {
      this.route = [];
      this.goal = null;
      this.yaw = Math.atan2(this.position[0]-this.deer.point[0], this.deer.point[1]-this.position[1]);
      this.avatar.rotation.y = this.yaw + Math.PI;
    } else if (this.route.length && !locked && !this.riding) {
      const target = this.route[0];
      const d = Math.hypot(target[0] - this.position[0], target[1] - this.position[1]);
      if (d < .1) {
        this.route.shift();
        if (!this.route.length) {
          if (this.goal === "reindeer" && !this.candidates().some(row => row.obj.id === "reindeer")) {
            this.guide("reindeer");
            return;
          }
          if (this.goal && this.goal !== "reindeer") this.interact();
          this.goal = null;
        }
      } else {
        const speed = this.state.progress.scene === "town" ? 5.0 : 2.8;
        const amount = Math.min(d, speed * dt);
        moved = this.tryStep((target[0] - this.position[0]) * amount / d, (target[1] - this.position[1]) * amount / d);
        if (!moved && amount > .005) { this.route = []; this.goal = null; }
      }
    }
    const fixed = this.nav.elevation(...this.position);
    if (fixed !== null) {
      // 上台阶瞬间到位、下台阶缓缓落下，避免脚陷进石阶里。
      const gap = fixed - this.foot;
      this.foot = gap > 0.012 ? fixed : THREE.MathUtils.lerp(this.foot, fixed, Math.min(1, dt * 14));
    }
    this.moving = moved;
    if (moved) this.walkTime += dt * (this.sprinting ? 15 : 11);
    // 空格起跳后沿抛物线上升再落下；高度叠加在地面高度之上，上台阶、下坡都不受影响。
    if (this.jumpY > 0 || this.jumpVel) {
      this.jumpVel -= GRAVITY * dt;
      this.jumpY = Math.max(0, this.jumpY + this.jumpVel * dt);
      if (this.jumpY === 0) { this.jumpVel = 0; this.landingTime = .16; }
    }
    // 落地时正好落在门槛里：推到最近的边外，避免站在门槛模型中间。
    if (!this.jumpY && !this.jumpVel) {
      const t = this.thresholdAt(...this.position);
      if (t) {
        const [px, py] = this.position;
        const gaps = [[px - t.x1, t.x1 - 0.03, py], [t.x2 - px, t.x2 + 0.03, py], [py - t.y1, px, t.y1 - 0.03], [t.y2 - py, px, t.y2 + 0.03]];
        gaps.sort((a, b) => a[0] - b[0]);
        this.position = [gaps[0][1], gaps[0][2]];
      }
    }
    this.stepLift = Math.max(0, (this.stepLift || 0) - dt * 3.2);
    this.avatar.position.set(this.position[0], this.foot + this.jumpY, -this.position[1]);
    if (this.character) {
      // The captured stride already includes the pelvis lift; do not lift the planted shoe twice.
      const lift = this.stepLift;
      this.character.position.y = THREE.MathUtils.lerp(this.character.position.y, lift, Math.min(1, dt * 22));
      const rig = this.character.userData.rig;
      const moving = moved || this.route.length > 0;
      const airborne = this.jumpY > 0 || this.jumpVel !== 0;
      const jumping = rig?.actions.jump && (airborne || this.landingTime > 0);
      this.playClip(this.character, this.riding ? "idle" : jumping ? "jump" : moving ? (this.sprinting ? "run" : "walk") : "idle", jumping ? .065 : .16);
      if (rig) {
        if (jumping) {
          const jump = rig.actions.jump;
          const phase = airborne ? .30+.32*clamp((1-this.jumpVel/JUMP_SPEED)/2,0,1)
            : .62+.38*(1-this.landingTime/.16);
          jump.time = phase*jump.getClip().duration;
          jump.setEffectiveTimeScale(0);
        }
        rig.mixer.update(dt);
        const speed = this.sprinting ? 1.35 : 1.0;
        for (const name of ["walk", "run"]) {
          const action = rig.actions[name];
          if (action) action.setEffectiveTimeScale(moving ? speed : 1);
        }
      }
      const worn = !!this.state?.progress?.glasses;
      const hidden = !!this.state?.progress?.hiding;
      this.character.traverse(node => {
        if (node.name === "sunglasses") node.visible = worn;
        if (node.name === "hat_shades") node.visible = !worn;
        if (!node.isMesh || !node.material) return;
        const materials = Array.isArray(node.material) ? node.material : [node.material];
        for (const material of materials) {
          const base = material.userData.baseOpacity ?? 1;
          material.opacity = hidden ? base * .35 : base;
          material.transparent = hidden || base < .999;
        }
      });
    }
    if (moved) this.sendMove();
    else if (this.wasMoving) this.sendMove(true);
    this.wasMoving = moved;
  }
  sendMove(force=false) {
    const now = performance.now();
    if (!force && now - (this.lastMoveSent || 0) < 160) return;
    const pos = this.riding ? this.position.slice() : [+this.position[0].toFixed(2), +this.position[1].toFixed(2)];
    const sprint = !!this.sprinting;
    if (!force && this.lastSentPos && Math.hypot(pos[0] - this.lastSentPos[0], pos[1] - this.lastSentPos[1]) < 0.05 && this.lastSentSprint === sprint) return;
    this.lastMoveSent = now;
    this.lastSentPos = pos;
    this.lastSentSprint = sprint;
    if (this.moveFlight) this.moveQueued = {pos, sprint};
    else this.moveTask = this.postMove(pos, sprint);
  }
  async postMove(pos, sprint) {
    if (!this.state) return;
    if (this.moveFlight) { this.moveQueued = {pos, sprint}; return; }
    this.moveFlight = true;
    try {
      const state = await this.api.request("action", {action:"move", revision:this.state.revision, position:pos, sprint});
      this.acceptMove(state);
    } catch (error) {
      if (error.status === 409 || error.status === 400) {
        try { await this.recoverMove(error.status === 400); } catch {}
      }
    } finally {
      this.moveFlight = false;
    }
    if (this.moveQueued) {
      const next = this.moveQueued;
      this.moveQueued = null;
      return this.postMove(next.pos, next.sprint);
    }
  }
  acceptMove(state) {
    const previous = this.state?.progress;
    this.state = state;
    const next = state.progress;
    if (previous && previous.scene !== next.scene) { this.applyState(state, true); return; }
    if (previous && previous.phase !== next.phase && this.currentData) this.lightScene(state.world.scenes[next.scene]);
    if (previous && previous.message !== next.message) this.syncDialogue(next, {progress:previous});
  }
  async recoverMove(rejected) {
    const state = await this.api.request("session");
    const serverPos = state.progress.position;
    const dist = Math.hypot(serverPos[0] - this.position[0], serverPos[1] - this.position[1]);
    if (rejected && dist > 0.35 && this.nav) {
      this.position = serverPos.slice();
      const height = this.nav.elevation(...this.position);
      if (height !== null) this.foot = height;
      this.route = [];
      this.goal = null;
      this.lastSentPos = null;
    }
    this.state = state;
  }
  canSwitchView() {
    return !!this.nav && (this.currentMap !== "town" || this.riding) && !this.cinema;
  }
  firstPerson() { return this.canSwitchView() && (this.riding ? !!this.rideFirst : this.prefs.indoorFirst); }
  syncViewButton() {
    const button = $("switch-view");
    button.hidden = !this.canSwitchView();
    button.textContent = `${this.t(this.firstPerson() ? "view.to-third" : "view.to-first")} ${this.keyLabel(this.bindings().view)}`;
  }
  toggleView() {
    if (!this.canSwitchView() || !$("loading").hidden) return;
    if (this.riding) this.rideFirst = !this.rideFirst;
    else this.prefs.indoorFirst = !this.prefs.indoorFirst;
    this.savePrefs();
    this.syncViewButton();
  }
  resetComfortCamera() {
    this.boomDistance = null;
    this.clearanceTime = 0;
    this.eyeFloor = null;
  }
  updateCamera(dt) {
    if (!this.nav) return;
    const first = this.firstPerson();
    const switched = this.wasFirst !== first;
    if (switched) this.resetComfortCamera();
    if (switched || this.viewAvailable !== this.canSwitchView()) {
      this.wasFirst = first;
      this.viewAvailable = this.canSwitchView();
      this.avatar.visible = !first;
      this.syncViewButton();
    }
    this.landingTime = Math.max(0, (this.landingTime || 0) - dt);
    const cinema = this.cinema;
    $("focus-dot").hidden = !(first && this.prefs.focusDot);
    $("shot-fade").hidden = !(cinema && this.prefs.comfort);
    if (cinema) { this.boomDistance = null; this.cineCamera(); return; }
    const ride = this.state?.progress?.carousel_at;
    const riding = ride && (Date.now() / 1000 - ride) < 7 && this.state.progress.scene === "town";
    if (riding) {
      this.boomDistance = null;
      // 坐木马：镜头固定在木马外侧的观众位，看着木马转。
      // 玩家自己的位置和朝向完全不参与，所以不会出现「人物自己转起来」。
      this.rideCamera(dt, Date.now() / 1000 - ride);
      return;
    }
    if (!this.prefs.comfort || this.eyeFloor == null)
      this.eyeFloor = this.foot;
    else this.eyeFloor += (this.foot - this.eyeFloor) * -Math.expm1(-dt * 11);
    const pivotY = this.eyeFloor + (this.riding ? 1.68 : 1.55);
    if (first) {
      const [x,y] = this.position;
      let eyeY = this.eyeFloor + this.jumpY + (this.riding ? 2.48 + Math.max(0, -this.deer.model.rotation.x)*.65 : 1.38);
      if (this.currentMap === "flower" && this.currentLevel === 0) {
        // 板底已经低到跟前（人正爬楼梯口）时不再下压视线，否则等于把眼睛按回一楼。
        for (const [x0,y0,x1,y1,bottom] of this.currentData.loftSlabs || []) {
          const limit = bottom - .16;
          if (limit <= this.foot + 1.2) continue;
          if (x0 <= x && x <= x1 && y0 <= y && y <= y1) eyeY = Math.min(eyeY, limit);
        }
      }
      this.camera.position.set(x, eyeY, -y);
      this.camera.rotation.set(-this.eyePitch, this.yaw, 0, "YXZ");
      return;
    }
    const pivot = new THREE.Vector3(this.position[0], pivotY, -this.position[1]);
    // Keep the camera boom above the snow, then tilt the view up independently.
    const boomPitch = Math.max(.04, this.pitch);
    const cp = Math.cos(boomPitch), sp = Math.sin(boomPitch);
    const dir = new THREE.Vector3(Math.sin(this.yaw) * cp, sp, Math.cos(this.yaw) * cp);
    const shoulder = new THREE.Vector3(Math.cos(this.yaw), 0, -Math.sin(this.yaw)).multiplyScalar(.45);
    const target = pivot.clone().addScaledVector(dir, this.dist + (this.riding ? 1.2 : 0)).add(shoulder);
    const next = switched || this.prefs.comfort ? target : this.camera.position.clone().lerp(target, Math.min(1, dt * 18));
    // Validate the smoothed position, including shoulder offset, against this frame's walls.
    const boom = next.sub(pivot);
    const length = boom.length();
    const steps = Math.max(1, Math.ceil(length / Math.min(.18, this.nav.step * .45)));
    const slabs = this.currentMap === "flower" && this.currentLevel === 0 ? this.currentData.loftSlabs : null;
    let fraction = 1;
    for (let i = 1; i <= steps; i++) {
      const t = i / steps;
      const x = pivot.x + boom.x*t, y = -pivot.z - boom.z*t, h = pivot.y + boom.y*t;
      const floor = this.nav.elevation(x, y);
      const hitsSlab = slabs?.some(([x0,y0,x1,y1,bottom]) =>
        h >= bottom - .12 && h <= bottom + .35 && x >= x0 && x <= x1 && y >= y0 && y <= y1);
      if (floor === null || floor + .32 > h || hitsSlab) {
        fraction = Math.max(0, (i - 1) / steps - .09 / (length || 1));
        break;
      }
    }
    if (this.prefs.comfort) {
      const safe = length * fraction;
      // 遇墙立即收近；墙角连续让出空间后才限速回伸。
      if (this.boomDistance == null || safe <= this.boomDistance) {
        this.boomDistance = safe;
        this.clearanceTime = 0;
      } else if (safe - this.boomDistance > .04) {
        this.clearanceTime += dt;
        if (this.clearanceTime >= .22) this.boomDistance = Math.min(safe, this.boomDistance + dt * 2);
      } else {
        this.clearanceTime = 0;
      }
      fraction = this.boomDistance / (length || 1);
    }
    this.camera.position.copy(pivot).addScaledVector(boom, fraction);
    // At a tight wall, hide the avatar instead of forcing the camera through geometry.
    const clearance = length * fraction;
    this.avatar.visible = clearance > (this.avatar.visible ? .34 : .52);
    const look = pivot.clone().addScaledVector(dir, -4).add(shoulder);
    this.camera.lookAt(look);
    if (this.pitch < boomPitch) this.camera.rotateX(boomPitch-this.pitch);
  }
  rideCamera(dt, elapsed) {
    if (this.prefs.comfort) {
      this.camera.position.set(0, 3.6, 10.2);
      this.camera.lookAt(0, 1.9, -1.2);
      return;
    }
    // 木马中心在 (0, 1.2)，半径约 3.7 米。镜头站到南侧 9 米外略高，
    // 缓慢横移一点表现“转起来”，但绝不围着玩家打转。
    const t = Math.min(1, Math.max(0, elapsed / 7));
    const drift = Math.sin(t * Math.PI) * 1.2;
    const target = new THREE.Vector3(0 - drift, 3.6, -1.2 + 9.0);
    this.camera.position.lerp(target, Math.min(1, dt * 3));
    this.camera.lookAt(0, 1.9, -1.2);
  }
  cineCamera() {
    const t = Date.now() / 1000 - this.cinema.start;
    const shot = t < 12 ? 0 : t < 29 ? 1 : 2;
    $("cinema").hidden = false;
    $("cinema-text").textContent = this.tr(CINEMA_LINES[shot]) || CINEMA_LINES[shot];
    $("cinema-progress").style.setProperty("--shot", (shot + 1) * 33 + "%");
    if (shot !== this.cineShot) { this.cineShot = shot; this.speakBlip(shot === 0 ? 470 : 260); }
    const positions = [
      [0, 4.2, -8.5, 0, 1.4, 2.6],
      [0, 2.6, 1.5, 0, 1.6, 3.6],
      [0, 3.4, 5.2, 0, 1.3, -2.0],
    ];
    const [px, py, pz, lx, ly, lz] = positions[shot];
    if (this.prefs.comfort) {
      const fromCut = Math.min(Math.abs(t), Math.abs(t - 12), Math.abs(t - 29));
      $("shot-fade").style.opacity = String(clamp(1 - fromCut / .25, 0, 1));
      this.camera.position.set(px, py, pz);
    } else this.camera.position.lerp(new THREE.Vector3(px, py, pz), .06);
    this.camera.lookAt(lx, ly, lz);
  }

  guide(key) {
    if (this.riding) return this.flash("请先下鹿再使用步行导航。");
    const obj = key === "reindeer" && this.deer?.point
      ? {id:key, x:this.deer.point[0], y:this.deer.point[1]}
      : this.state.world.objects.find(o => o.id === key || (o.dest === key && o.kind === "door"));
    if (!obj || !this.nav) return;
    const route = this.nav.route(this.position, [obj.x, obj.y]);
    if (!route) { this.flash("这里暂时走不到，先回到开阔处。"); return; }
    this.route = route; this.goal = obj.id;
  }

  frame(time) {
    const dt = this.last ? Math.min((time - this.last) / 1000, .05) : 0;
    this.last = time;
    if (!this.state || $("game-screen").hidden) return;
    this.govern(dt);
    if (this.holding) {
      const held = (performance.now() - this.holdStart) / 1000;
      $("hold-progress").firstElementChild.style.width = Math.min(100, held / 2 * 100) + "%";
    }
    this.updateMovement(dt);
    this.deer?.update(this, dt);
    this.updateCamera(dt);
    this.updateCast(dt);
    this.prompt();
    const clock = this.dayClock;
    if (clock.phase) {
      const ending = this.state.progress.ending;
      const transitioning = !!clock.transition;
      clock.advance(time, this.prefs.weather === "slow" ? 240 : 80, ending);
      if (this.lastMinute !== Math.floor(clock.hour*60) || transitioning !== !!clock.transition ||
          this.skyPhase !== clock.period(ending)) {
        const previous = this.skyPhase;
        this.updateTimeLabel();
        if (previous !== this.skyPhase) this.updateMusic();
      }
      if (this.winter.group.parent) {
        this.renderer.toneMappingExposure = this.winter.update(
          dt,this.camera,clock.hour,this.renderScale,this.renderer.domElement.height);
        const night = this.winter.sky.u.night.value;
        for (const {light, power} of this.streetLights) light.intensity = power*(1+night*1.6);
      }
    }
    this.renderer.render(this.scene, this.camera);
    if (!this.stairPending && !this.busy && this.state?.progress?.phase === "night" && (this.tickAt === undefined || time - this.tickAt > 1200)) {
      this.tickAt = time;
      this.action("tick", {});
    }
  }
  // 帧时间超标就降一档渲染分辨率，连续富余再慢慢升回来；升降都留冷却，避免来回抖。
  govern(dt) {
    this.frameCost = this.frameCost ? this.frameCost * .92 + dt * .08 : dt;
    this.scaleCooldown -= dt;
    if (this.scaleCooldown > 0) return;
    if (this.frameCost > .026 && this.renderScale > .6) {
      this.renderScale = Math.max(.6, this.renderScale - .15);
      this.scaleCooldown = 1.2;
      this.resize();
    } else if (this.frameCost < .013 && this.renderScale < 1) {
      this.renderScale = Math.min(1, this.renderScale + .05);
      this.scaleCooldown = 2.5;
      this.resize();
    }
  }
  resize() {
    const canvas = $("scene");
    this.renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5) * this.renderScale);
    this.renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
    this.camera.aspect = Math.max(.3, canvas.clientWidth / Math.max(1, canvas.clientHeight));
    this.camera.updateProjectionMatrix();
  }

  // ---------- UI 绑定 ----------
  setupGameUI() {
    const canvas = $("scene");
    addEventListener("resize", () => this.resize());
    this.resize();
    addEventListener("blur", () => this.keys.clear());
    addEventListener("keydown", event => {
      if (event.defaultPrevented) return;
      const typing = event.target.tagName === "INPUT" || event.target.tagName === "TEXTAREA" || event.target.tagName === "SELECT";
      // 按 Esc 先关掉打开的面板与对话框（含诺拉的聊天框），输入框里也生效。
      if (event.code === "Escape" && this.closeOverlays()) {
        event.preventDefault();
        return;
      }
      if (typing) return;
      const b = this.bindings();
      if (["KeyW","KeyA","KeyS","KeyD","ArrowUp","ArrowDown","ArrowLeft","ArrowRight","Space"].includes(event.code)) event.preventDefault();
      if ($("game-screen").hidden) return;
      if ($("choice-dialog").open || this.deerPending) return;
      if (BIND_ORDER.some(id => id.startsWith("slot") && b[id] === event.code)) event.preventDefault();
      this.keys.add(event.code);
      if (event.repeat) return;
      if (event.code === b.view) this.toggleView();
      if (event.code === b.jump) this.startJump();
      if (event.code === b.pickup) this.interact();
      if (event.code === b.talk) {
        const chat = $("chat-box");
        if (!chat.hidden) { chat.hidden = true; $("chat-input").blur(); }
        else { const best = this.candidates()[0]; if (best?.obj.id === "nora") { chat.hidden = false; $("chat-input").focus(); } }
      }
      if (event.code === b.tasks) this.togglePanel("task-panel");
      if (event.code === b.map) this.togglePanel("map-panel");
      if (event.code === b.settings) this.togglePanel("settings-panel");
      if (event.code === b.hide) { const spot = this.state.world.objects.find(o => o.id.startsWith("hide")); if (spot && Math.hypot(spot.x - this.position[0], spot.y - this.position[1]) < REACH) this.action("interact", {target:spot.id}); else if (this.state.progress.hiding) this.action("unhide", {}); }
      if (event.code === "Escape") { this.route = []; this.goal = null; document.exitPointerLock?.(); }
      const slot = BIND_ORDER.find(id => b[id] === event.code);
      if (slot?.startsWith("slot")) { const item = Object.keys(this.state.progress.inventory || {})[Number(slot.slice(4)) - 1]; if (item) this.useSlot(item); }
    });
    addEventListener("keyup", event => {
      this.keys.delete(event.code);
      if (event.code === this.bindings().pickup) this.endHold();
    });
    canvas.addEventListener("click", async () => {
      if (document.pointerLockElement === canvas || this.busy || $("choice-dialog").open) return;
      try { await canvas.requestPointerLock?.(); }
      catch { this.flash("鼠标未锁定，可按住画面拖动视角。"); }
    });
    addEventListener("mousemove", event => {
      if (document.pointerLockElement === canvas) this.look(event.movementX, event.movementY);
    });
    let drag = null;
    canvas.addEventListener("pointerdown", event => {
      if (document.pointerLockElement === canvas) return;
      drag = {x:event.clientX, y:event.clientY, yaw:this.yaw, pitch:this.firstPerson() ? this.eyePitch : this.pitch, moved:false};
    });
    canvas.addEventListener("pointermove", event => {
      if (!drag) return;
      const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
      this.yaw = drag.yaw - dx * .006 * this.lookScale("lookX");
      this.setLookPitch(drag.pitch + dy * .004 * this.lookScale("lookY"));
    });
    canvas.addEventListener("pointerup", event => {
      if (drag && !drag.moved && !this.riding) {
        const rect = canvas.getBoundingClientRect();
        const pointer = new THREE.Vector2((event.clientX - rect.left) / rect.width * 2 - 1, 1 - (event.clientY - rect.top) / rect.height * 2);
        this.raycaster.setFromCamera(pointer, this.camera);
        for (const [id, marker] of this.markers) {
          const hits = this.raycaster.intersectObject(marker.group, true);
          if (hits.length) {
            const route = this.nav.route(this.position, [marker.obj.x, marker.obj.y]);
            if (route) { this.route = route; this.goal = id; }
            return;
          }
        }
      }
      drag = null;
    });
    canvas.addEventListener("wheel", event => {
      event.preventDefault();
      if (this.firstPerson()) return;
      this.dist = clamp(this.dist * Math.exp(event.deltaY * .001), 1.6, 9);
    }, {passive:false});
    $("interact").onclick = () => this.interact();
    $("drop-item").onclick = () => this.action("drop", {});
    $("close-dialogue").onclick = () => { $("dialogue").hidden = true; };
    $("task-toggle").onclick = () => { $("task-details").hidden = !$("task-details").hidden; };
    $("close-map").onclick = () => { $("map-panel").hidden = true; };
    $("close-settings").onclick = () => { $("settings-panel").hidden = true; };
    $("close-chat").onclick = () => { $("chat-box").hidden = true; $("chat-input").blur(); };
    $("weather-mode").onchange = e => { this.prefs.weather = e.target.value; this.savePrefs(); };
    $("save-journal").onclick = () => this.action("journal", {text:$("journal").value});
    $("journal").addEventListener("input", () => {
      this.journalDirty = true;
      clearTimeout(this.journalTimer);
      this.journalTimer = setTimeout(() => { this.journalDirty = false; this.action("journal", {text:$("journal").value}); }, 1200);
    });
    $("chat-form").onsubmit = async event => {
      event.preventDefault();
      const text = $("chat-input").value.trim();
      if (!text) return;
      $("chat-input").value = "";
      await this.action("chat", {text});
    };
    document.querySelectorAll(".topics button").forEach(button => {
      button.onclick = () => this.action("chat", {text:button.dataset.topic});
    });
    $("game-sound").onclick = () => this.setSound(!this.musicOn);
    // 右上角的地图、任务、设置三个按钮要能点开面板（键盘 M / V / C 也走同一套开关）。
    $("open-map").onclick = () => this.togglePanel("map-panel");
    $("switch-view").onclick = () => this.toggleView();
    $("open-tasks").onclick = () => this.togglePanel("task-panel");
    $("open-settings").onclick = () => this.togglePanel("settings-panel");
    $("restart").onclick = () => this.action("restart", {});
    $("logout").onclick = async () => { await this.api.request("logout", {}); location.reload(); };
    $("change-mode").onclick = () => this.showMode();
    this.setupSettings();
    this.renderMap();
  }
  lookScale(axis) {
    return (this.prefs[axis] ?? (this.prefs.comfort ? (axis === "lookX" ? 65 : 55) : 100)) / 100;
  }
  look(dx, dy) {
    this.yaw -= dx * .0026 * this.lookScale("lookX");
    this.setLookPitch((this.firstPerson() ? this.eyePitch : this.pitch) + dy * .0022 * this.lookScale("lookY"));
  }
  setLookPitch(value) {
    if (this.firstPerson()) this.eyePitch = clamp(value, -1.4, 1.4);
    else this.pitch = clamp(value, this.currentMap === "town" ? -1.36 : .04, 1.25);
  }
  togglePanel(id) {
    const panel = $(id);
    panel.hidden = !panel.hidden;
    if (id === "settings-panel" && !panel.hidden) this.renderSettings();
    if (id === "map-panel" && !panel.hidden) this.renderMap();
    if (!panel.hidden) document.exitPointerLock?.();
  }

  // Esc 逐层关界面：先关弹出的对话框，再关面板，最后关诺拉的聊天框。
  // 返回 true 表示这次按键已经被界面消化掉，不该再传给移动逻辑。
  closeOverlays() {
    for (const id of ["api-dialog", "alias-dialog", "choice-dialog", "save-dialog", "warning-dialog"]) {
      const dialog = $(id);
      if (!dialog || !dialog.open) continue;
      if (id === "choice-dialog" || id === "alias-dialog") return true;
      dialog.close();
      return true;
    }
    for (const id of ["settings-panel", "map-panel", "task-panel"]) {
      const panel = $(id);
      if (panel && !panel.hidden) { panel.hidden = true; return true; }
    }
    const chat = $("chat-box");
    if (chat && !chat.hidden) {
      chat.hidden = true;
      $("chat-input").blur();
      return true;
    }
    return false;
  }
  renderMap() {
    const board = $("map-board");
    board.replaceChildren();
    const here = document.createElement("button");
    here.type = "button";
    here.className = "here";
    here.textContent = "◈ " + (this.state?.world?.scenes?.[this.state.progress.scene]?.name || "");
    board.append(here);
    if (this.state?.progress?.scene === "town") {
      const deer = document.createElement("button");
      deer.type = "button";
      deer.textContent = this.riding ? "下鹿 · 恢复步行" : "→ 雪坡驯鹿";
      deer.onclick = () => {
        $("map-panel").hidden = true;
        if (this.riding) this.deerAction("dismount");
        else this.guide("reindeer");
      };
      board.append(deer);
    }
    for (const obj of this.state?.world?.objects || []) {
      if (obj.kind !== "door") continue;
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = "→ " + (this.tr(obj.label) || obj.label);
      button.onclick = () => { this.guide(obj.id); $("map-panel").hidden = true; };
      board.append(button);
    }
    if (this.state?.world?.nora_scene && this.state.progress.scene === "town") {
      const info = document.createElement("p");
      info.className = "muted";
      info.textContent = this.fill("ui.nora-at", {place:this.t("place." + this.state.world.nora_scene) || this.state.world.nora_scene});
      board.append(info);
    }
  }
  setupSettings() {
    document.querySelectorAll("#setting-tabs button").forEach(button => {
      button.onclick = () => {
        document.querySelectorAll("#setting-tabs button").forEach(b => b.classList.toggle("active", b === button));
        for (const pane of ["pane-sound", "pane-picture", "pane-controls"]) $(pane).hidden = pane !== "pane-" + button.dataset.tab;
      };
    });
    $("music-options").onclick = event => {
      const button = event.target.closest("[data-music]");
      if (!button) return;
      this.prefs.music = button.dataset.music;
      this.savePrefs(); this.updateMusic(); this.renderSettings();
    };
    $("lang-options").onclick = event => {
      const button = event.target.closest("[data-lang]");
      if (!button) return;
      this.prefs.lang = button.dataset.lang;
      this.savePrefs(); this.applyI18n(); this.applyState(this.state, true); this.renderSettings(); this.renderMap();
    };
    for (const id of ["comfort", "focusDot"]) $(id).onchange = () => {
      this.prefs[id] = $(id).checked;
      if (id === "comfort") this.resetComfortCamera();
      this.savePrefs(); this.renderSettings();
    };
    for (const axis of ["lookX","lookY"]) $(axis).oninput = () => {
      this.prefs[axis] = Number($(axis).value);
      $(axis + "-value").value = $(axis).value + "%";
      this.savePrefs();
    };
    $("cam-options").onclick = event => {
      const button = event.target.closest("[data-cam]");
      if (!button) return;
      this.prefs.cam = button.dataset.cam;
      this.dist = {near:2.4, mid:3.6, far:5.2}[this.prefs.cam];
      this.savePrefs(); this.renderSettings();
    };
    const setVolume = value => {
      this.prefs.volume = clamp(Math.round(value * 100) / 100, 0, 1);
      this.savePrefs();
      if (this.musicAudio) this.musicAudio.volume = this.prefs.volume * .8;
      $("volume").value = Math.round(this.prefs.volume * 100);
      $("volume-label").textContent = Math.round(this.prefs.volume * 100) + "%";
    };
    $("volume").oninput = event => setVolume(event.target.value / 100);
    $("vol-down").onclick = () => setVolume(this.prefs.volume - .1);
    $("vol-up").onclick = () => setVolume(this.prefs.volume + .1);
    $("bind-reset").onclick = () => { this.prefs.binds = {}; this.savePrefs(); this.renderSettings(); };
    $("alias-form").onsubmit = async event => {
      event.preventDefault();
      $("alias-error").textContent = "";
      try { const state = await this.api.request("action", {action:"alias", text:$("alias-input").value, revision:this.state.revision});
        $("alias-dialog").close(); this.applyState(state);
      } catch (error) { $("alias-error").textContent = this.tr(error.message); }
    };
    document.addEventListener("keydown", event => {
      if (!this.bindingFor) return;
      event.preventDefault();
      if (BIND_CODE.test(event.code)) {
        this.prefs.binds[this.bindingFor] = event.code;
        this.savePrefs();
      }
      this.bindingFor = null;
      this.renderSettings();
    }, true);
  }
  renderSettings() {
    $("weather-mode").value = this.prefs.weather;
    for (const id of ["comfort", "focusDot"]) $(id).checked = this.prefs[id];
    for (const axis of ["lookX","lookY"]) {
      $(axis).value = Math.round(this.lookScale(axis) * 100);
      $(axis + "-value").value = $(axis).value + "%";
    }
    document.querySelectorAll("#music-options button").forEach(b => b.classList.toggle("active", b.dataset.music === this.prefs.music));
    document.querySelectorAll("#lang-options button").forEach(b => b.classList.toggle("active", b.dataset.lang === this.prefs.lang));
    document.querySelectorAll("#cam-options button").forEach(b => b.classList.toggle("active", b.dataset.cam === this.prefs.cam));
    $("volume").value = Math.round(this.prefs.volume * 100);
    $("volume-label").textContent = Math.round(this.prefs.volume * 100) + "%";
    const board = $("bind-list");
    this.syncViewButton();
    board.replaceChildren();
    const labels = {up:"前进",down:"后退",left:"左移",right:"右移",jump:"跳跃",sprint:"加速",pickup:"互动",talk:"对话",tasks:"任务",map:"地图",settings:"设置",hide:"躲藏",slot1:"物品1",slot2:"物品2",slot3:"物品3",slot4:"物品4",slot5:"物品5",slot6:"物品6"};
    labels.view = this.t("view.bind");
    for (const id of BIND_ORDER) {
      const row = document.createElement("button");
      row.type = "button";
      row.innerHTML = `${labels[id]} <b>${this.keyLabel(this.bindings()[id])}</b>`;
      row.onclick = () => { this.bindingFor = id; row.innerHTML = labels[id] + " <b>按新键…</b>"; };
      board.append(row);
    }
  }
  keyLabel(code) {
    if (!code) return "";
    if (code.startsWith("Key")) return code.slice(3);
    if (code.startsWith("Digit")) return code.slice(5);
    if (code.startsWith("Shift")) return "Shift";
    if (code === "Space") return "Space";
    return code;
  }
  applyPrefs() {
    this.dist = {near:2.4, mid:3.6, far:5.2}[this.prefs.cam] || 3.6;
    $("volume").value = Math.round(this.prefs.volume * 100);
    $("volume-label").textContent = Math.round(this.prefs.volume * 100) + "%";
    this.musicOn = this.prefs.sound !== false;
    this.syncSoundLabel();
    this.track = null;
  }
}

try {
  const app = new App();
  window.__town = app;
} catch (error) {
  console.error(error);
  window.__bootError = error && error.stack ? error.stack : String(error);
  $("loading-title").textContent = "当前浏览器无法启动 3D 场景";
  $("loading-message").textContent = "请在支持 WebGL 2 的桌面浏览器中打开。";
  $("progress").hidden = true;
}
