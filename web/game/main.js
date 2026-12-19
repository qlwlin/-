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
// 衔接动画用的门扇网格名：镇上各建筑的外门 + 各室内场景的回门。
const DOOR_MESHES = {
  town: {flower:["FS_door_mul"], bakery:["Bakery_doorx_leaf"], workshop:["RowS_01_door_leaf"], library:["Library_doorleafx"], community:["Hall_Door"]},
  flower: {out:["Shop_Door_Glass"]},
  bakery: {out:["Shop_Door_Glass.001"]},
  workshop: {out:["Front_Door_Leaf.001"]},
  library: {out:["Front_Door_Leaf"]},
  community: {out:["Hall_Door_Leaf"]},
};
// 衔接动画的音效与字幕：按到达场景 / 新时段取文案。
const ARRIVE_SUBTITLES = {town:"subtitle.back-town", flower:"subtitle.arrive-flower", bakery:"subtitle.arrive-bakery", workshop:"subtitle.arrive-workshop", library:"subtitle.arrive-library", community:"subtitle.arrive-community"};
const PHASE_SUBTITLES = {afternoon:"subtitle.phase-afternoon", dusk:"subtitle.phase-dusk", night:"subtitle.phase-night", christmas:"subtitle.phase-christmas"};
// 放卡之夜的两镜机位在 nightShots() 里按二楼地板高度动态生成（见 playStory 附近）。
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
  "第二天早上，诺拉在门口捡到一张贺卡。",
  "她跑进社区中心，看见搭好的舞台，高兴地跳了起来。",
  "观众席上是父母、汉克、艾达、格温和三个孩子。诺拉从幕布后探出头，鞠了一躬。",
];

const assetMap = JSON.parse(document.documentElement.dataset.assets || "{}");
function assetUrl(path) {
  const version = assetMap[decodeURIComponent(path)];
  return version ? path + "?v=" + version : path;
}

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
    // 任务面板的新任务提示只弹一次：打开过面板就记住（本地记录，换设备重弹一次无妨）。
    this.taskPanelSeen = false;
    try { this.taskPanelSeen = localStorage.getItem("apple-town-task-seen") === "1"; } catch (e) {}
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
    // 衔接小动画：transition 为真时移动与常规运镜都暂停，交给动画器。
    this.transition = false; this.descended = false; this.curtains = null;
    this.stageCast = null; this.stageLights = null; this.stageNora = null; this.lastLook = null;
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
      if (!film.hasAttribute("src")) film.src = assetUrl("/game/login-night.mp4");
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
      const promise = fetch(assetUrl("/world/" + key + ".json")).then(r => { if (!r.ok) throw new Error("找不到场景配置 " + key); return r.json(); })
        .catch(e => { this.data.delete(key); throw e; });
      this.data.set(key, promise);
    }
    return this.data.get(key);
  }
  async getModel(asset, showProgress) {
    if (this.models.has(asset)) return this.models.get(asset);
    const promise = this.loader.loadAsync(assetUrl("/world/" + asset), e => {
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
  async switchScene(sceneId, position) {
    const info = this.state.world.scenes[sceneId];
    this.releaseStageCast();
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
    // 环路路缘石：从导航数据里带上，用来挡住直接横跨路缘的移动。
    this.curbs = this.currentData.levels[info.level].curbs || [];
    this.moveDirty = false;
    this.lastSentPos = this.moveQueued = this.visualCorrection = null;
    this.wasMoving = false;
    this.position = position.slice();
    const spot = this.standNear(position);
    if (spot) this.position = spot;
    this.foot = this.nav.elevation(...this.position) ?? 0;
    this.route = []; this.goal = null;
    this.lightScene(info);
    // 开场降落：第一次站在小镇上（且已取化名）时，镜头从上空缓缓落下来。
    this.curtains = null;
    if (info.map === "town" && !this.descended && this.state?.progress?.alias) {
      this.descended = true;
      this.descend();
    }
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
    if (initial || previous?.progress?.phase !== p.phase) {
      this.lightScene(info);
      // 同一场景里时段变了（上午→黄昏等）：来一次"时间流过"的暗场呼吸。
      if (!initial && previous && previous.progress.scene === p.scene) this.phaseShift(p.phase);
    }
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
    if (p.cutscene_at && !p.ending) { this.cinema = {start:p.cutscene_at}; this.spawnAudience(); }
    else if (p.ending) { this.cinema = null; $("cinema").hidden = true; this.releaseStageCast(); }
    $("save-status").textContent = this.state.updated_at ? "" : "";
    // 新故事收完信、取完化名后，从上空降落进小镇。
    if (previous && !previous.progress.alias && p.alias && !this.descended && p.scene === "town" && this.currentMap === "town") {
      this.descended = true;
      this.descend();
    }
    // 放卡之夜：贺卡放上床头柜后，来一段两镜剧情过场。
    if (previous && !previous.progress.card_placed && p.card_placed && p.scene === "night_home") this.playStory(this.nightShots(), {night:true});
    if (!p.alias && !this.aliasShown) {
      this.aliasShown = true;
      // 新故事先进一段开场空镜（小镇 → 花店窗 → 社区中心），再读萝丝代写的那封信。
      if (!this.letterShown) {
        this.letterShown = true;
        // 空镜播完先压黑，再让信浮出来，避免黑边一收信纸就“跳”到眼前。
        this.playStory(this.introShots()).then(async () => {
          await this.fadeTo(1, 900);
          $("letter").hidden = false;
          await this.sleep(260);
          await this.fadeTo(0, 1100);
        });
      }
      else $("alias-dialog").showModal();
    }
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
    // 大任务常驻置顶：整场故事就是给诺拉送一份礼物。
    const big = document.createElement("div");
    big.className = "task-big" + (p.card_placed || p.ending ? " done" : "");
    const bigText = this.t("task.big");
    big.textContent = bigText === "task.big" ? "给小女孩送礼物" : bigText;
    list.append(big);
    const modules = [["puppets","缝三只木偶，一只给圣诞老人，两只给孩子"],["backdrop","挂上舞台的背景，让雪夜有地方落"],["curtain","缝一条布帘，等它拉开"],["lights","把旧灯串点亮"],["cookies","烤一点圣诞点心，放在台口"]];
    // 新手引导还没走到社区中心：清单先不展开，只留一行提示。
    // 翻过诺拉的练习本也算解锁——她把要做的事都写进去了。
    // 老存档没有 stage_seen 字段，只要已经动过手或过了上午，就当作已解锁。
    const unlocked = !!p.diary_read || !!p.stage_seen || Object.values(p.prepared || {}).some(Boolean) || p.phase !== "morning";
    if (!unlocked) {
      const row = document.createElement("div");
      row.className = "muted";
      const locked = this.t("task.locked");
      row.textContent = locked === "task.locked" ? "先跟着指引走 · 到社区中心再说布置的事" : locked;
      list.append(row);
    } else {
      // 所有任务的前置：诺拉还没聊过时，清单顶上先强调这一点。
      if (!p.met_nora) {
        const row = document.createElement("div");
        row.className = "task-pre";
        const pre = this.t("task.pre-nora");
        row.textContent = pre === "task.pre-nora" ? "先找到诺拉聊一聊（右上角有她的位置）——还没聊过的话，每件事都做不了。" : pre;
        list.append(row);
      }
      const inv = p.inventory || {};
      const marks = ["socks","thread","buttons","cotton"].map(k => (inv[k] ? "✓" : "○") + this.t("item." + k));
      for (const [key, label] of modules) {
        const row = document.createElement("div");
        const text = this.t("task." + key);
        row.textContent = text === "task." + key ? label : text;
        row.className = p.prepared[key] ? "done" : "";
        list.append(row);
        // 每项下面给出动态步骤：材料、接线与烤炉进度都读真实进度。
        const hint = document.createElement("div");
        hint.className = "task-hint";
        let h = "";
        if (key === "puppets") {
          h = this.fill(this.t("task.hint.puppets"), {marks: marks.join(" "), n: p.puppet_count || 0});
        } else if (key === "backdrop") {
          h = this.fill(this.t("task.hint.backdrop"), {sketch: p.clues.includes("舞台草图 · 诺拉的练习本") ? "✓" : "○", box: p.carrying === "cardboard" ? "抱着纸箱" : (p.prepared.backdrop ? "" : "纸箱在面包房")});
        } else if (key === "curtain") {
          h = this.fill(this.t("task.hint.curtain"), {cloth: p.carrying === "cloth" ? "已抱着布卷" : "布卷要找花店的萝丝借"});
        } else if (key === "lights") {
          h = this.fill(this.t("task.hint.lights"), {r: p.light_repairs || 0, holding: p.carrying === "lights" ? "已抱着灯串" : "灯串在社区中心后台"});
        } else if (key === "cookies") {
          h = this.fill(this.t("task.hint.cookies"), {s: Math.min(p.bake_step || 0, 4)});
        } else if (key === "card") {
          h = this.t("task.hint.card");
        }
        if (h && !p.prepared[key]) hint.textContent = h;
        if (hint.textContent) list.append(hint);
      }
      // 五件都做好之后，清单最后才出现「送贺卡」这一条。
      if (modules.every(([key]) => p.prepared[key]) || ["dusk","night"].includes(p.phase) || p.ending) {
        const row = document.createElement("div");
        const card = this.t("task.card");
        row.textContent = card === "task.card" ? "把贺卡送到诺拉手里" : card;
        row.className = (p.card_placed || p.ending) ? "done" : "";
        list.append(row);
      }
    }
    const objective = $("objective");
    // 目标 tip 三阶段：读过练习本指向社区中心；到了社区中心引导打开任务面板；之后恢复服务端引导。
    let goal;
    if (!p.diary_read) goal = this.state.world.goal || "";
    else if (!p.stage_seen) goal = this.t("task.go-hall");
    else if (!this.taskPanelSeen && !p.ending) goal = this.t("task.open-panel");
    else goal = this.state.world.goal || "";
    objective.textContent = goal ? "目标 · " + (this.tr(goal) || goal) : "";
    objective.hidden = !goal;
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
      this.musicAudio.src = assetUrl("/audio/" + encodeURIComponent(MUSIC_FILES[id] + ".mp3"));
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
    const button = $("interact");
    // 过场里不弹互动提示，免得压在黑边上。
    if (this.transition || this.cinema) { button.hidden = true; this.holdCandidate = null; $("hold-progress").hidden = true; return; }
    const rows = this.candidates();
    const best = rows[0];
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
    if (!best || this.busy || this.transition || this.stairPending) return;
    const obj = best.obj;
    // 诺拉的练习本：纯客户端立体书，不走服务端动作。
    if (obj.id === "diary") { this.openNotebook(); return; }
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
    if (obj.kind === "door") { await this.enterDoor(obj); return; }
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
      if (obj.id === "nora") { await this.action("interact", {target:"nora"}); this.openChat(); return; }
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
    if (this.deerPending || this.busy) return;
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
    if (this.deerPending) return;
    if (this.actionPending) {
      const scene = this.state.progress.scene;
      await this.actionPending;
      if (this.state.progress.scene === scene) return this.action(kind, data);
      return;
    }
    this.busy = true;
    let finish;
    this.actionPending = new Promise(resolve => { finish = resolve; });
    try {
      const scene = this.state.progress.scene;
      await this.moveTask;
      if (scene !== this.state.progress.scene) return;
      if (this.nav && ["interact","hold_card","save_slot","load_slot","drop","drop_item"].includes(kind)) {
        const pos = this.position.map(v => +v.toFixed(2));
        if (pos.some((v,i) => v !== this.state.progress.position[i])) await this.postMove(pos, !!this.sprinting);
        if (scene !== this.state.progress.scene) return;
      }
      const state = await this.api.request("action", {action:kind, revision:this.state.revision, ...data});
      if (kind === "load_slot" || kind === "restart") this.dayClock.sync(state.progress, true);
      this.applyState(state, kind === "load_slot" || kind === "restart");
    } catch (error) {
      if (error.status === 409) { try { this.state = await this.api.request("session"); this.applyState(this.state, true); } catch {} }
      else if (kind !== "move") this.flash(error.message);
      else { try { this.state = await this.api.request("session"); this.applyState(this.state, true); } catch {} }
    } finally {
      this.busy = false;
      this.actionPending = null;
      finish();
      if (this.moveDirty && !this.transition && this.currentMap === this.state.world.scenes[this.state.progress.scene].map) this.sendMove(true);
      this.moveDirty = false;
    }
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
  curbAt(x, y) {
    if (this.state?.progress?.scene !== "town") return null;
    for (const c of this.curbs || []) {
      if (x >= c[0] && x <= c[2] && y >= c[1] && y <= c[3]) return c;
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
    // 路缘石同理：直接走过不去；只要跳离地面就能迈过去（高过 0.9 米的算墙，跳也过不去）。
    const c = this.curbAt(px, py);
    if (c && (c[5] === 1 || this.jumpY < Math.min(c[4] - 0.06, 0.15))) return true;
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
    if (!this.nav || this.transition || this.jumpY > 0 || this.jumpVel) return;
    if (this.state?.progress?.cutscene_at && !this.state?.progress?.ending) return;
    const ride = this.state?.progress?.carousel_at;
    if (ride && (Date.now() / 1000 - ride) < 7 && this.state.progress.scene === "town") return;
    this.jumpVel = JUMP_SPEED;
  }
  updateMovement(dt) {
    if (this.stairPending || this.deerPending) return;
    // 走路不跟网络请求绑在一起。公网往返要几百毫秒，若用 busy 卡住，人就会一顿一顿，甚至完全迈不开步。
    if (!this.nav || this.transition || (this.state?.progress?.cutscene_at && !this.state?.progress?.ending)) return;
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
    // 落地时正好落在门槛或高路缘石里：推到最近的边外，避免站在模型中间。
    // 矮路缘石是可以踩着过的踏步，落地后不必把玩家弹回去，否则跳过去又被推回原处。
    if (!this.jumpY && !this.jumpVel) {
      const t = this.thresholdAt(...this.position);
      const c = this.curbAt(...this.position);
      const box = t ? [t.x1, t.y1, t.x2, t.y2] : (c && c[5] === 1 ? c : null);
      if (box) {
        const [px, py] = this.position;
        const gaps = [[px - box[0], box[0] - 0.03, py], [box[2] - px, box[2] + 0.03, py], [py - box[1], px, box[1] - 0.03], [box[3] - py, px, box[3] + 0.03]];
        gaps.sort((a, b) => a[0] - b[0]);
        this.position = [gaps[0][1], gaps[0][2]];
      }
    }
    this.stepLift = Math.max(0, (this.stepLift || 0) - dt * 3.2);
    this.avatar.position.set(this.position[0], this.foot + this.jumpY, -this.position[1]);
    // Authoritative collision position is corrected immediately. Ease only the visual residual.
    if (this.visualCorrection) {
      const c = this.visualCorrection;
      c.multiplyScalar(Math.exp(-dt * 18));
      this.avatar.position.add(c);
      if (c.lengthSq() < .000025) this.visualCorrection = null;
    }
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
    if (this.actionPending) { this.moveDirty = true; return; }
    const now = performance.now();
    const guarded = !!GUARDS[this.state.progress.scene];
    const interval = guarded ? 165 : this.riding ? 220 : this.sprinting ? 270 : 325;
    if (!force && now - (this.lastMoveSent || 0) < interval) return;
    const pos = this.riding ? this.position.slice() : this.position.map(v => +v.toFixed(2));
    const sprint = !!this.sprinting;
    const last = this.moveQueued?.pos || this.lastSentPos || this.state.progress.position;
    if (Math.hypot(pos[0]-last[0],pos[1]-last[1]) < (force ? .001 : .05)) return;
    this.lastMoveSent = now;
    this.lastSentPos = pos;
    if (this.moveFlight) this.moveQueued = {pos, sprint};
    else this.moveTask = this.postMove(pos, sprint);
  }
  async postMove(pos, sprint) {
    if (!this.state) return;
    if (this.moveFlight) { if (pos) this.moveQueued = {pos, sprint}; return; }
    this.moveFlight = true;
    try {
      const request = pos ? {action:"move", position:pos, sprint} : {action:"tick"};
      const start = performance.now();
      const packet = await this.api.request("action", {...request, delta:1, revision:this.state.revision});
      if (packet.base === undefined) { this.acceptMove(packet); return; }
      if (packet.base !== this.state.revision) { await this.recoverMove(); return; }
      const now = performance.now();
      this.serverEpoch = packet.clock - (start+now)/2000;
      this.tickAt = now;
      const old = this.state;
      const progress = {...old.progress, ...packet.progress};
      for (const key of packet.removed || []) delete progress[key];
      const world = {...old.world, ...packet.world};
      if (packet.deer) world.deer = {...world.deer, ...packet.deer};
      const state = {...old, progress, world, revision:packet.revision, updated_at:packet.updated_at ?? old.updated_at};
      if (old.progress.detected !== progress.detected) {
        this.correctPosition(progress.position, true);
        this.applyState(state);
      } else {
        this.acceptMove(state);
        if (packet.world?.goal) this.syncHud(progress);
      }
    } catch (error) {
      this.moveQueued = this.lastSentPos = null;
      try { await this.recoverMove(); } catch { this.lastSentPos = null; }
    } finally {
      this.moveFlight = false;
      const next = this.moveQueued;
      this.moveQueued = null;
      if (next) await this.postMove(next.pos, next.sprint);
    }
  }
  acceptMove(state) {
    const previous = this.state?.progress;
    const next = state.progress;
    if (previous && (previous.scene !== next.scene || previous.ending !== next.ending || previous.phase !== next.phase)) {
      this.applyState(state, true); return;
    }
    this.state = state;
    if (previous && previous.message !== next.message) this.syncDialogue(next, {progress:previous});
  }
  correctPosition(pos, teleport=false) {
    const dx = this.position[0]-pos[0], dy = this.position[1]-pos[1];
    this.visualCorrection = !teleport && Math.hypot(dx,dy)<1.25 ? new THREE.Vector3(dx,0,-dy) : null;
    this.position = pos.slice();
    this.foot = this.nav?.elevation(...pos) ?? this.foot;
    this.route = [];
    this.goal = this.moveQueued = this.lastSentPos = null;
  }
  async recoverMove() {
    const state = await this.api.request("session");
    if (!state.progress) return;
    this.moveQueued = null;
    if (state.progress.scene !== this.state.progress.scene || state.progress.riding !== this.state.progress.riding) {
      this.applyState(state, true);
    } else {
      this.correctPosition(state.progress.position);
      this.applyState(state);
    }
  }
  updatePatrol(dt) {
    const p = this.state.progress, spec = GUARDS[p.scene];
    if (!spec || !p.night_entered_at || !this.nav || this.transition) return;
    const now = this.serverEpoch == null ? Date.now()/1000 : this.serverEpoch + performance.now()/1000;
    const elapsed = now - p.night_entered_at;
    if (elapsed < spec.delay) return;
    const [[ax,ay],[bx,by]] = spec.sweep;
    const phase = (elapsed % spec.period) / spec.period;
    const t = 1 - Math.abs(phase*2-1);
    const x = ax+(bx-ax)*t, y = ay+(by-ay)*t;
    let angle = Math.atan2(by-ay,bx-ax) + (phase < .5 ? 0 : Math.PI);
    if (p.noise && now-p.noise.at < 2) angle = Math.atan2(p.noise.position[1]-y,p.noise.position[0]-x);
    const guard = this.state.world.guard = {x,y,angle,name:spec.name,radius:spec.radius};
    if (!this.figures.has("guard")) this.syncFigures(this.state);
    const figure = this.figures.get("guard");
    if (!figure) return;
    const g = figure.group, blend = 1-Math.exp(-dt*30);
    g.position.x += (x-g.position.x)*blend;
    g.position.z += (-y-g.position.z)*blend;
    figure.ground = g.position.y = this.nav.elevation(x,y) ?? 0;
    g.rotation.y = angle + Math.PI/2;
    this.updateGuardCone(guard,[g.position.x,g.position.y,g.position.z]);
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
    // 开场信纸还摊开着：镜头停在小镇上空，等收信后一起降下去。
    const letter = $("letter");
    if (letter && !letter.hidden) {
      const pivotY = this.foot + 1.55;
      const pivot = new THREE.Vector3(this.position[0], pivotY, -this.position[1]);
      this.camera.position.set(pivot.x + 6.5, pivot.y + 22, pivot.z + 11);
      this.camera.lookAt(pivot.x, pivot.y, pivot.z);
      return;
    }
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
    if (this.transition) return;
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
    if (shot !== this.cineShot) { this.cineShot = shot; this.speakBlip(shot === 0 ? 470 : 260); if (shot === 0) this.playSfx("curtain"); if (shot === 2) this.playSfx("applause"); }
    // 第一镜开头：舞台幕布向两侧缓缓拉开，灯光同步亮起来。
    if (shot === 0 && !this.curtains) this.curtains = this.findCurtains();
    if (shot === 0 && this.curtains?.length) {
      const e = Math.min(1, t / 3.4);
      const ease = e * e * (3 - 2 * e);
      this.curtains.forEach((c, i) => { c.position.x = c.userData.baseX + (i % 2 ? 1 : -1) * ease * 1.3; });
    }
    if (shot === 0 && t < 3.5) {
      const e = Math.min(1, t / 3.5), s = e * e * (3 - 2 * e);
      this.stageLights?.forEach(l => { if (l.userData.baseI != null) l.intensity = l.userData.baseI * (1 + .9 * s); });
    }
    // 从第一镜结尾起，观众席轻轻欢跳。
    if (this.stageCast && t > 8) {
      for (const entry of this.stageCast) {
        if (entry === this.stageNora) continue;
        const b = Math.abs(Math.sin(entry.phase + (t - 8) * 4.6));
        if (entry.jumpBase == null) entry.jumpBase = entry.group.position.y;
        entry.group.position.y = entry.jumpBase + b * .17;
      }
    }
    // 第三镜：诺拉从幕布后探身鞠躬。
    if (shot === 2 && this.stageNora) {
      const bt = clamp((t - 29.5) / 2.2, 0, 1);
      this.stageNora.group.rotation.x = Math.sin(bt * Math.PI) * .5;
    }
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
    } else {
      // 每镜加一点缓慢的呼吸式横移，让固定机位活起来。
      const sway = [Math.sin(t * .5) * .4, Math.sin(t * .37) * .16, Math.cos(t * .43) * .4];
      this.camera.position.lerp(new THREE.Vector3(px + sway[0], py + sway[1], pz + sway[2]), .06);
    }
    this.camera.lookAt(lx, ly, lz);
  }

  // ---------- 衔接小动画 ----------
  sleep(ms) { return new Promise(r => setTimeout(r, ms)); }
  // 合成音效：门轴吱呀 / 淡出风声 / 时段钟声 / 降落风 / 幕布摩擦。跟随音量开关。
  // ---------- 诺拉的立体练习本 ----------
  // 走到练习本前按 E：渐黑切入独立书场景（接管渲染循环），自由翻页、纸片立牌、碎碎念，Esc 合上回游戏。
  // 页面完成度来自任务进度：完成 = 蜡笔上色，未完成 = 铅笔线稿。
  async openNotebook() {
    if (this.transition || this.notebook) return;
    this.transition = true;
    try {
      // 第一次翻开就算读过：服务端记下 diary_read，任务栏随之解锁（不等待，开书不被网络拖住）。
      if (!this.state.progress.diary_read) this.action("interact", {target:"diary"});
      this.playSfx("paper");
      this.route = []; this.goal = null;
      document.exitPointerLock?.();
      await this.fadeTo(1, 520);
      document.body.classList.add("book-on");
      this.buildNotebook();
      $("book-root").hidden = false;
      this.fadeTo(0, 800);
      const nb = this.notebook;
      nb.book.rotation.y = -.5; nb.book.position.y = -.22; nb.book.scale.setScalar(.88);
      await this.playTween(720, e => {
        const s = e * e * (3 - 2 * e);
        nb.book.rotation.y = -.5 * (1 - s);
        nb.book.position.y = -.22 * (1 - s);
        nb.book.scale.setScalar(.88 + .12 * s);
      });
      this.showPopups(nb.spread);
      this.notebookCaption();
      this.playSfx("mumble");
    } finally { this.transition = false; }
  }
  buildNotebook() {
    const lang = this.prefs.lang;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x16121d);
    const camera = new THREE.PerspectiveCamera(46, this.camera.aspect, .1, 30);
    camera.position.set(0, 2.18, 2.35);
    camera.lookAt(0, -.04, 0);
    scene.add(new THREE.AmbientLight(0xfff1d8, 1.15));
    const lamp = new THREE.PointLight(0xffd9a0, 26, 0, 2); lamp.position.set(1.2, 2.5, 1.9); scene.add(lamp);
    const cool = new THREE.PointLight(0x8fa2c8, 9, 0, 2); cool.position.set(-2.2, 1.4, -1.6); scene.add(cool);
    // 桌面与红绒布垫
    const desk = new THREE.Mesh(new THREE.CircleGeometry(7, 40).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({color:0x3b2d24, roughness:1}));
    scene.add(desk);
    const cloth = new THREE.Mesh(new THREE.PlaneGeometry(4.7, 3.3).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({color:0x5d2733, roughness:1}));
    cloth.position.y = .006; scene.add(cloth);
    // 缓慢飘落的纸雪
    const snowPos = new Float32Array(70 * 3);
    for (let i = 0; i < 70; i++) { snowPos[i*3] = (Math.random()*2-1)*4.5; snowPos[i*3+1] = Math.random()*3; snowPos[i*3+2] = (Math.random()*2-1)*3; }
    const snow = new THREE.Points(new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(snowPos, 3)),
      new THREE.PointsMaterial({color:0xf2ecd8, size:.02, transparent:true, opacity:.55, sizeAttenuation:true}));
    scene.add(snow);

    const book = new THREE.Group();
    scene.add(book);
    const W = 1.5, H = 1.02, pageY = .096;
    // 封面换成薄盒，书有了看得见的壳厚；书脊垫在中间。
    const coverMat = new THREE.MeshStandardMaterial({color:0x6e3434, roughness:.85});
    const coverGeo = new THREE.BoxGeometry(W + .16, .035, H + .14);
    const coverL = new THREE.Mesh(coverGeo, coverMat); coverL.position.set(-(W + .16) / 2, .018, 0);
    const coverR = new THREE.Mesh(coverGeo, coverMat); coverR.position.set((W + .16) / 2, .018, 0);
    const spine = new THREE.Mesh(new THREE.BoxGeometry(.14, .07, H + .14), coverMat); spine.position.y = .032;
    book.add(coverL, coverR, spine);
    // 两侧的页堆：一摞略缩小的纸页错开叠起，露出参差的纸边——书的厚度感。
    const stackW = W - .05, stackH = H - .04;
    const stackGeoL = bendPage(new THREE.PlaneGeometry(stackW, stackH).rotateX(-Math.PI / 2).translate(-stackW / 2, 0, 0));
    const stackGeoR = bendPage(new THREE.PlaneGeometry(stackW, stackH).rotateX(-Math.PI / 2).translate(stackW / 2, 0, 0));
    for (let i = 0; i < 11; i++) {
      for (const [geo, sx] of [[stackGeoL, -1], [stackGeoR, 1]]) {
        const tone = .88 + Math.random() * .14;
        const sheet = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({color:new THREE.Color(.95 * tone, .87 * tone, .72 * tone), roughness:1}));
        sheet.position.set(sx * Math.random() * .015, .04 + i * .0052, sx * Math.random() * .013);
        sheet.rotation.y = (Math.random() - .5) * .05;
        book.add(sheet);
      }
    }
    // 左右内容页带拱面；书脊相接处平贴、页缘翘起，中央自然出现一道凹沟。
    const leftGeo = bendPage(new THREE.PlaneGeometry(W, H).rotateX(-Math.PI / 2).translate(-W / 2, 0, 0));
    const rightGeo = bendPage(new THREE.PlaneGeometry(W, H).rotateX(-Math.PI / 2).translate(W / 2, 0, 0));
    const leftMat = new THREE.MeshStandardMaterial({roughness:.92});
    const rightMat = new THREE.MeshStandardMaterial({roughness:.92});
    const left = new THREE.Mesh(leftGeo, leftMat); left.position.y = pageY;
    const right = new THREE.Mesh(rightGeo, rightMat); right.position.y = pageY;
    book.add(left, right);
    // 翻动页：正面贴当前右页，背面贴下一张左页；绕书脊旋转，抬升走过拱面。
    const flipFront = new THREE.Mesh(rightGeo, new THREE.MeshStandardMaterial({roughness:.92}));
    // 背面页反向拱：翻过去落地时刚好与左页的拱面同向贴合，不会钻到页面下面。
    const flipBack = new THREE.Mesh(bendPage(new THREE.PlaneGeometry(W, H).rotateY(Math.PI).rotateX(-Math.PI / 2).translate(W / 2, 0, 0), -1), new THREE.MeshStandardMaterial({roughness:.92}));
    flipBack.position.y = .004;
    const flip = new THREE.Group();
    flip.position.y = pageY + .007;
    flip.add(flipFront, flipBack);
    flip.visible = false;
    book.add(flip);
    // 合书用的平几何：拱面左页翻向右侧时会与右页的拱面交叉，换成平页抬高盖上去。
    const leftFlatGeo = new THREE.PlaneGeometry(W, H).rotateX(-Math.PI / 2).translate(-W / 2, 0, 0);

    const p = this.state.progress;
    const nb = this.notebook = {
      scene, camera, book, left, right, leftMat, rightMat, flip, snow,
      coverL, pageY, spread:0, flipping:false, mouse:[0,0], leftFlatGeo, extraGeos:[leftFlatGeo],
      flipFrontMat:flipFront.material, flipBackMat:flipBack.material, texCache:{}, popups:[],
      pages:{
        cover:{spread:0, side:0, done:true},
        puppets:{spread:0, side:1, done:!!p.prepared.puppets},
        stage:{spread:1, side:0, done:!!(p.prepared.backdrop && p.prepared.curtain)},
        lights:{spread:1, side:1, done:!!p.prepared.lights},
        cookies:{spread:2, side:0, done:!!p.prepared.cookies},
        card:{spread:2, side:1, done:p.card_step >= 3},
        end:{spread:3, side:0, done:true},
        finale:{spread:3, side:1, done:!!p.ending},
      },
      spreads:[
        {left:"cover", right:"puppets"},
        {left:"stage", right:"lights"},
        {left:"cookies", right:"card"},
        {left:"end", right:"finale"},
      ],
    };
    nb.tex = key => {
      const meta = nb.pages[key];
      const id = key + ":" + (meta.done ? 1 : 0) + ":" + meta.side;
      if (!nb.texCache[id]) nb.texCache[id] = drawPageTexture(key, meta.done, meta.side, lang);
      return nb.texCache[id];
    };
    leftMat.map = nb.tex("cover"); rightMat.map = nb.tex("puppets");
    // 立体纸片：文字页（扉页/尾声）不放，其余每页一个立牌。
    for (const key of ["puppets","stage","lights","cookies","card","finale"]) {
      const meta = nb.pages[key];
      const pop = makePopup(key, meta.done);
      pop.position.set(meta.side ? .8 : -.8, pageY + .017, .18);
      pop.userData.key = key;
      pop.visible = false;
      book.add(pop);
      nb.popups.push(pop);
    }
    $("book-prev").disabled = true;
    $("book-next").disabled = false;
  }
  showPopups(spread) {
    const nb = this.notebook;
    let index = 0;
    for (const pop of nb.popups) {
      const on = nb.pages[pop.userData.key].spread === spread;
      pop.visible = on;
      pop.userData.stand.rotation.x = -Math.PI / 2;
      pop.scale.setScalar(.55);
      if (!on) continue;
      const delay = 160 * index++;
      setTimeout(() => {
        if (!this.notebook || !pop.visible) return;
        this.playSfx("paper");
        this.playTween(600, e => {
          const s = e * e * (3 - 2 * e);
          pop.userData.stand.rotation.x = -Math.PI / 2 + s * (Math.PI / 2 - .27);
          pop.scale.setScalar(.55 + s * .45);
        });
      }, delay);
    }
  }
  async flipNotebook(dir) {
    const nb = this.notebook;
    if (!nb || nb.flipping || this.transition) return;
    const next = nb.spread + dir;
    if (next < 0 || next >= nb.spreads.length) return;
    nb.flipping = true;
    this.playSfx("paper");
    this.playSfx("mumble");
    for (const pop of nb.popups) pop.visible = false;
    if (dir > 0) {
      nb.flipFrontMat.map = nb.tex(nb.spreads[nb.spread].right);
      nb.flipBackMat.map = nb.tex(nb.spreads[next].left);
    } else {
      nb.flipFrontMat.map = nb.tex(nb.spreads[next].right);
      nb.flipBackMat.map = nb.tex(nb.spreads[nb.spread].left);
    }
    nb.flipFrontMat.needsUpdate = nb.flipBackMat.needsUpdate = true;
    nb.flip.visible = true;
    const from = dir > 0 ? 0 : -Math.PI, to = dir > 0 ? -Math.PI : 0;
    await this.playTween(680, eased => {
      nb.flip.rotation.y = from + (to - from) * eased;
      nb.flip.position.y = nb.pageY + .007 + Math.sin(Math.PI * eased) * .22;
    });
    nb.spread = next;
    nb.leftMat.map = nb.tex(nb.spreads[next].left);
    nb.rightMat.map = nb.tex(nb.spreads[next].right);
    nb.leftMat.needsUpdate = nb.rightMat.needsUpdate = true;
    nb.flip.visible = false;
    $("book-prev").disabled = next <= 0;
    $("book-next").disabled = next >= nb.spreads.length - 1;
    this.notebookCaption();
    this.showPopups(next);
    nb.flipping = false;
  }
  // 当前跨页的碎碎念台词：优先完成页，未完成页念计划；字幕常驻到下次翻页。
  notebookCaption() {
    const nb = this.notebook;
    const {left, right} = nb.spreads[nb.spread];
    const pick = nb.pages[right].done ? right : (nb.pages[left].done ? left : right);
    const cap = $("book-caption");
    cap.textContent = this.t("book." + pick + (nb.pages[pick].done ? ".done" : ".plan"));
    cap.classList.remove("show");
    void cap.offsetWidth;
    cap.classList.add("show");
  }
  notebookFrame(dt) {
    const nb = this.notebook, t = performance.now() / 1000;
    // 鼠标视差：书与镜头随指针轻轻偏转，像凑在灯下看本子。
    nb.book.rotation.y += (nb.mouse[0] * .13 - nb.book.rotation.y) * Math.min(1, dt * 5);
    nb.book.rotation.x += (nb.mouse[1] * .09 - nb.book.rotation.x) * Math.min(1, dt * 5);
    for (const pop of nb.popups) if (pop.visible) pop.rotation.z = Math.sin(t * 1.7 + pop.userData.phase) * .05;
    const pos = nb.snow.geometry.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      let y = pos.getY(i) - dt * .13;
      if (y < -.25) y = 3;
      pos.setY(i, y);
    }
    pos.needsUpdate = true;
    this.renderer.render(nb.scene, nb.camera);
  }
  async closeNotebook() {
    if (!this.notebook || this.transition) return;
    const nb = this.notebook;
    this.transition = true;
    try {
      this.playSfx("paper");
      for (const pop of nb.popups) pop.visible = false;
      $("book-caption").classList.remove("show");
      // 合书：左页换成平几何抬高翻过去，封面再盖在最上层；书身轻轻立起一点。
      nb.left.geometry = nb.leftFlatGeo;
      await this.playTween(600, e => {
        const s = e * e * (3 - 2 * e);
        nb.left.rotation.y = -Math.PI * .95 * s;
        nb.left.position.y = nb.pageY + .12 * s;
        nb.coverL.rotation.y = -Math.PI * .99 * s;
        nb.coverL.position.y = .018 + .27 * s;
        nb.book.rotation.x = -.16 * s;
      });
      await this.fadeTo(1, 420);
      this.disposeNotebook();
      $("book-root").hidden = true;
      document.body.classList.remove("book-on");
      this.fadeTo(0, 760);
      // 首次读完练习本：合上书时提醒任务栏解锁了。
      if (!this.diaryTipShown && this.state.progress.diary_read && !this.state.progress.stage_seen) {
        this.diaryTipShown = true;
        this.showSubtitle("task.unlock-tip", 4600);
      }
    } finally { this.transition = false; }
  }
  disposeNotebook() {
    (this.notebook.extraGeos || []).forEach(g => g.dispose());
    this.notebook.scene.traverse(node => {
      if (node.isMesh || node.isPoints) node.geometry.dispose();
      const mats = Array.isArray(node.material) ? node.material : node.material ? [node.material] : [];
      mats.forEach(m => { m.map?.dispose(); m.dispose(); });
    });
    this.notebook = null;
  }
  playSfx(kind) {
    if (!this.musicOn) return;
    try {
      this.audioCtx ??= new (window.AudioContext || window.webkitAudioContext)();
      this.audioCtx.resume?.();
      const ctx = this.audioCtx, now = ctx.currentTime, vol = this.prefs.volume;
      const tone = (type, freq, at, dur, gain, sweep) => {
        const osc = ctx.createOscillator(), g = ctx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, now + at);
        if (sweep) osc.frequency.exponentialRampToValueAtTime(sweep, now + at + dur);
        g.gain.setValueAtTime(0.0001, now + at);
        g.gain.linearRampToValueAtTime(gain * vol, now + at + Math.min(.05, dur / 3));
        g.gain.exponentialRampToValueAtTime(.0001, now + at + dur);
        osc.connect(g).connect(ctx.destination);
        osc.start(now + at); osc.stop(now + at + dur + .02);
      };
      const noise = (dur, gain, freq, sweepTo, at = 0) => {
        const len = Math.ceil(ctx.sampleRate * (dur + at + .05));
        const buf = ctx.createBuffer(1, len, ctx.sampleRate);
        const data = buf.getChannelData(0);
        for (let i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
        const src = ctx.createBufferSource(); src.buffer = buf;
        const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.Q.value = 1.1;
        bp.frequency.setValueAtTime(freq, now + at);
        if (sweepTo) bp.frequency.exponentialRampToValueAtTime(sweepTo, now + at + dur);
        const g = ctx.createGain();
        g.gain.setValueAtTime(0.0001, now + at);
        g.gain.linearRampToValueAtTime(gain * vol, now + at + dur * .3);
        g.gain.exponentialRampToValueAtTime(.0001, now + at + dur);
        src.connect(bp).connect(g).connect(ctx.destination);
        src.start(now + at); src.stop(now + at + dur + .05);
      };
      if (kind === "door") { tone("sawtooth", 150, 0, .5, .045, 70); tone("sine", 80, .42, .18, .1, 55); }
      else if (kind === "whoosh") noise(.45, .06, 900, 2600);
      else if (kind === "bell") {
        // 教堂钟：低频基音叠金属泛音，敲两下，尾音拖长。
        const strike = at => {
          tone("sine", 196, at, 3.4, .07);
          tone("sine", 392, at, 2.6, .045);
          tone("sine", 587, at, 1.9, .028);
          tone("sine", 941, at, 1.2, .015);
          noise(.18, .02, 2200, 1200, at);
        };
        strike(0); strike(2.5);
      }
      else if (kind === "chime") { tone("sine", 660, 0, 1.1, .06); tone("sine", 990, .18, 1.0, .045); tone("sine", 440, .02, 1.2, .035); }
      else if (kind === "wind") noise(2.3, .08, 420, 950);
      else if (kind === "curtain") noise(1.6, .05, 500, 1500);
      else if (kind === "musicbox") [1319, 1568, 1976, 2637].forEach((f, i) => tone("sine", f, .1 + i * .24, 1.4, .045));
      else if (kind === "paper") noise(.16, .04, 1800, 900);
      else if (kind === "mumble") {
        // 诺拉的碎碎念：动森式无意义音节，音高忽上忽下，像小孩自言自语。
        const syllables = 3 + Math.floor(Math.random() * 4);
        let at = 0;
        for (let i = 0; i < syllables; i++) {
          const base = 380 + Math.random() * 300, dur = .08 + Math.random() * .06;
          tone("triangle", base, at, dur, .05, base * (.72 + Math.random() * .55));
          if (Math.random() < .35) tone("sine", base * 2.1, at, dur * .7, .018);
          at += dur + .04 + Math.random() * .05;
        }
      }
      else if (kind === "applause") for (let i = 0; i < 18; i++) noise(.05, .035, 1400 + Math.random() * 900, 0, i * .09 + Math.random() * .04);
    } catch {}
  }
  // 衔接字幕：淡入停留后自动收起。
  showSubtitle(text, ms = 2200) {
    const el = $("subtitle");
    if (!el) return;
    el.textContent = this.tr(text) || text;
    el.classList.add("show");
    clearTimeout(this.subT);
    this.subT = setTimeout(() => el.classList.remove("show"), ms);
  }
  fadeTo(opacity, ms) {
    const el = $("fade");
    el.style.transitionDuration = ms + "ms";
    el.style.opacity = opacity;
    return this.sleep(ms + 40);
  }
  // requestAnimationFrame 驱动的补间；调用方自己负责 this.transition 的开关。
  playTween(ms, frame) {
    const t0 = performance.now();
    return new Promise(resolve => {
      const tick = now => {
        const t = Math.min(1, (now - t0) / ms);
        frame(t * t * (3 - 2 * t), t);
        if (t < 1) requestAnimationFrame(tick);
        else resolve();
      };
      requestAnimationFrame(tick);
    });
  }
  findMesh(fragments) {
    if (!fragments?.length || !this.currentModel) return null;
    let found = null;
    this.currentModel.traverse(node => {
      if (found || !node.isMesh) return;
      const name = node.name || "";
      if (fragments.some(f => name === f || name.startsWith(f) || name.includes(f))) found = node;
    });
    return found;
  }
  findCurtains() {
    const list = [];
    this.currentModel?.traverse(node => {
      if (node.isMesh && /curtain|drape|幕/i.test(node.name || "")) {
        node.userData.baseX = node.position.x;
        list.push(node);
      }
    });
    return list.slice(0, 4);
  }
  // 绕门框铰链把门扇转开一个角度；镜头顺势向门口推近一点。
  swingDoor(mesh, angle, ms) {
    const box = new THREE.Box3().setFromObject(mesh);
    const hinge = new THREE.Vector3(box.min.x, box.min.y, box.max.z);
    const parent = mesh.parent;
    const saved = {pos: mesh.position.clone(), quat: mesh.quaternion.clone()};
    const wrapper = new THREE.Group();
    wrapper.position.copy(hinge);
    parent.add(wrapper);
    wrapper.attach(mesh);
    const spot = hinge.clone(); spot.y += 1.3;
    return this.playTween(ms, t => {
      wrapper.rotation.y = angle * t;
      const dir = this.camera.position.clone().sub(spot);
      if (dir.lengthSq() < .01) dir.set(.3, .4, 1.6);
      dir.setLength(1.35);
      this.camera.position.lerp(spot.clone().add(dir), .14);
      this.camera.lookAt(hinge.x, hinge.y + 1.0, hinge.z);
    }).then(() => ({
      setAngle: a => { wrapper.rotation.y = a; },
      restore: () => {
        wrapper.remove(mesh);
        parent.add(mesh);
        mesh.position.copy(saved.pos);
        mesh.quaternion.copy(saved.quat);
        parent.remove(wrapper);
      }
    }));
  }
  // 进出门衔接：门扇转开 → 推镜 → 淡出 → 切场景 → 淡入。
  // 服务端拒绝（比如没戴墨镜被孩子拦住）时把门悄悄关回去。
  async enterDoor(obj) {
    if (this.transition || !this.nav) return;
    const from = this.state?.progress?.scene;
    const mesh = this.findMesh(DOOR_MESHES[from]?.[obj.id]);
    this.transition = true;
    try {
      this.playSfx("door");
      const handle = mesh ? await this.swingDoor(mesh, 1.9, 640) : null;
      // 模型里没有独立门扇时，用"穿门视角"：镜头顺着进门方向滑过门框。
      if (!handle) {
        const doorObj = this.state.world.objects.find(o => o.id === obj.id);
        if (doorObj) await this.walkThrough(doorObj, 560);
      }
      this.playSfx("whoosh");
      await this.fadeTo(1, 300);
      await this.action("interact", {target: obj.id});
      if (this.state?.progress?.scene !== from) {
        await this.waitSceneReady(5000);
        await this.sleep(60);
        await this.fadeTo(0, 460);
        const key = ARRIVE_SUBTITLES[this.state.progress.scene];
        if (key) this.showSubtitle(this.t(key));
      } else {
        await this.fadeTo(0, 260);
        if (handle) { await this.playTween(240, t => handle.setAngle(1.9 * (1 - t))); handle.restore(); }
      }
    } finally { this.transition = false; }
  }
  // 第一人称穿过门框的推镜：给没有独立门扇网格的建筑用。
  walkThrough(obj, ms) {
    const from = new THREE.Vector3(this.position[0], this.foot + 1.5, -this.position[1]);
    const doorP = new THREE.Vector3(obj.x, this.foot + 1.45, -obj.y);
    const dir = doorP.clone().sub(from); dir.y = 0;
    if (dir.lengthSq() < .01) dir.set(0, 0, -1);
    dir.setLength(1);
    const end = doorP.clone().addScaledVector(dir, .85);
    return this.playTween(ms, t => {
      this.camera.position.copy(from.clone().lerp(end, t));
      this.camera.lookAt(end.x + dir.x * 2, this.foot + 1.35, end.z + dir.z * 2);
    });
  }
  async waitSceneReady(timeout = 5000) {
    const t0 = performance.now();
    while (performance.now() - t0 < timeout) {
      if (document.body.dataset.loading === "false" && this.nav) return;
      await this.sleep(60);
    }
  }
  // 时段流转：屏幕轻轻暗下去再亮起来，光线已在中途重新布置。
  async phaseShift(phase) {
    if (this.transition || this.cinema) return;
    this.transition = true;
    this.playSfx("chime");
    const key = PHASE_SUBTITLES[phase];
    if (key) this.showSubtitle(this.t(key), 2000);
    try {
      await this.fadeTo(.5, 480);
      await this.sleep(240);
      await this.fadeTo(0, 680);
    } finally { this.transition = false; }
  }
  // 开场降落：从信纸上空的高度缓缓落进操控视角。
  descend() {
    if (this.transition || !this.nav) return;
    this.playSfx("wind");
    this.showSubtitle(this.t("subtitle.descend"), 2600);
    const pivotY = this.foot + 1.55;
    const pivot = new THREE.Vector3(this.position[0], pivotY, -this.position[1]);
    const start = new THREE.Vector3(pivot.x + 6.5, pivot.y + 22, pivot.z + 11);
    const end = pivot.clone().add(new THREE.Vector3(Math.sin(this.yaw) * -3.4, 1.35, Math.cos(this.yaw) * -3.4));
    this.camera.position.copy(start);
    this.transition = true;
    const t0 = performance.now();
    const tick = () => {
      const t = Math.min(1, (performance.now() - t0) / 2400);
      const e = t * t * (3 - 2 * t);
      this.camera.position.copy(start.clone().lerp(end, e));
      this.camera.lookAt(pivot.x, pivot.y - .15, pivot.z);
      if (t < 1) requestAnimationFrame(tick);
      else this.transition = false;
    };
    requestAnimationFrame(tick);
  }

  // ---------- 剧情过场 ----------
  // 开场分镜：雪落 → 村庄缓缓旋转 → 花店门口（诺拉出来看雪）→ 二楼窗 → 面包房 → 社区中心。
  // 每镜之间直接切，镜内只做很缓的推、摇、升，慢一点更耐看。
  introShots() {
    // 绕镇中心转的那一镜：起点与终点都在这条圆弧上，切进切出对得上。
    const spin = {cx: -2, cz: 2, r: 34, y: 18.5};
    const at = a => [spin.cx + Math.cos(a) * spin.r, spin.y, spin.cz + Math.sin(a) * spin.r];
    return [
      // 一、雪从天上落下来：站在面包房街口仰头看天，再慢慢把视线放低到屋檐。
      {dur: 4600, cut: true, from: [27, 2.2, 24], fromLook: [24, 15, 20], cam: [27, 2.5, 24.3], look: [23.6, 7.4, 19.6],
       text: "story.intro-1", sfx: function() { this.playSfx("wind"); }},
      // 二、俯瞰村庄，绕着镇中心缓缓转过去。
      {dur: 5800, cut: true, from: at(.22), fromLook: [-2, 3.2, 2], cam: at(.22), look: [-2, 3.2, 2],
       text: "story.intro-2", sfx: function() { this.playSfx("bell"); },
       animate: function(t) {
         const a = .22 + 1.02 * t;
         this.camera.position.set(spin.cx + Math.cos(a) * spin.r, spin.y, spin.cz + Math.sin(a) * spin.r);
         this.lastLook = new THREE.Vector3(-2, 3.2, 2);
         this.camera.lookAt(this.lastLook);
       }},
      // 三、花店：从门口一路升到二楼，诺拉推门出来抬头看雪。
      {dur: 5000, cut: true, from: [-20, 2.8, 30], fromLook: [-30.16, 3.4, 20.52], cam: [-21.2, 6.8, 30.4], look: [-30.16, 5.4, 20.52],
       text: "story.intro-3", sfx: function() { this.playSfx("door"); this.spawnDoorNora(); },
       animate: function(t) { this.walkOutNora(t); }},
      // 四、摇到二楼窗与阳台。
      {dur: 4400, from: [-21.2, 6.8, 30.4], fromLook: [-30.16, 5.4, 20.52], cam: [-24, 7.6, 29], look: [-30.16, 6.4, 20.52],
       text: "story.intro-4"},
      // 五、面包房。
      {dur: 4200, cut: true, from: [26, 5.2, 24], fromLook: [20.7, 3.6, 15.7], cam: [25.2, 5.5, 23.5], look: [20.7, 3.9, 15.7],
       text: "story.intro-5", sfx: function() { this.playSfx("bell"); }},
      // 六、社区中心空舞台。
      {dur: 4800, cut: true, from: [4, 6, 9], fromLook: [-9.2, 3.8, -1.5], cam: [3.1, 6.3, 8.5], look: [-9.2, 4, -1.5],
       text: "story.intro-6", sfx: function() { this.playSfx("chime"); }},
    ];
  }
  // 从设置重播开场空镜：播完淡黑一次把镜头交还给角色，不碰存档与信纸流程。
  async replayIntro() {
    if (this.transition) return;
    await this.playStory(this.introShots());
    await this.fadeTo(1, 700);
    this.lastLook = null;
    await this.fadeTo(0, 700);
  }
  // 放卡之夜机位：二楼地板高度从导航取；床在房间左侧深处（约 -0.9, 1.5）。
  nightShots() {
    const gy = this.nav?.elevation(1.2, 1.2) ?? 3.56;
    return [
      {dur: 3000, cam: [1.05, gy + 1.0, .2], look: [-.55, gy + .5, -1.35], text: "story.card-1", sfx: function() { this.playSfx("paper"); }},
      {dur: 3600, cam: [.85, gy + 1.35, .65], look: [-.85, gy + .55, -1.5], text: "story.card-2", sfx: function() { this.playSfx("musicbox"); this.spawnSleeper(); },
       animate: function(t) { const n = this.stageCast?.[0]; if (n) n.group.scale.y = 1 + Math.sin(t * 21) * .02; }},
    ];
  }
  // 黑边大字幕 + 镜头滑移；逐镜播完交还控制。过场里出现的小人都记在 stageCast，结束时释放。
  async playStory(shots, opts = {}) {
    if (this.transition) return;
    this.transition = true;
    const prevExposure = this.renderer.toneMappingExposure;
    if (opts.night) {
      this.renderer.toneMappingExposure = Math.max(prevExposure, 2.0);   // 夜戏提亮
      // 过场补光：夜里的房间太暗，给镜头挂一盏跟随的暖光。
      this.storyFill = new THREE.PointLight(0xffe2bb, 26, 9, 2);
      this.scene.add(this.storyFill);
    }
    const avatarVisible = this.avatar.visible;
    this.avatar.visible = false;   // 玩家刚站在床边，别让背影挡镜头
    // 过场期间收起对话面板与操作提示，免得压在画面中间；播完按原样放回。
    const dialogue = $("dialogue");
    const dialogueHidden = dialogue.hidden;
    dialogue.hidden = true;
    const hint = $("hint");
    const hintHidden = hint.hidden;
    hint.hidden = true;
    // 场景里的名牌、光圈也一起收起来，画面干净些。
    const hiddenMarkers = [];
    for (const marker of this.markers.values()) {
      if (marker.group.visible) { marker.group.visible = false; hiddenMarkers.push(marker.group); }
    }
    document.body.classList.add("cinema-on");
    $("cinema").hidden = false;
    $("cinema-progress").hidden = true;
    try {
      for (const shot of shots) {
        if (shot.sfx) shot.sfx.call(this);
        // 硬切的分镜：先把机位直接摆到起点，省掉镜头自己飞过去的那段。
        if (shot.cut) {
          const p = shot.from || shot.cam, l = shot.fromLook || shot.look;
          this.camera.position.set(p[0], p[1], p[2]);
          this.lastLook = new THREE.Vector3(l[0], l[1], l[2]);
          this.camera.lookAt(this.lastLook);
        }
        const target = new THREE.Vector3(...shot.cam);
        const lookTo = new THREE.Vector3(...shot.look);
        const from = this.camera.position.clone();
        const lookFrom = this.lastLook?.clone() ?? lookTo.clone();
        // 起点或落点贴地、又跨得远的一镜，抬高走弧线绕开屋顶；两端都在高空（横移）就走直线。
        const span = Math.hypot(target.x - from.x, target.z - from.z);
        const lowEnd = Math.min(from.y, target.y) < 12;
        const arc = lowEnd && span > 10 ? new THREE.Vector3((from.x + target.x) / 2, Math.max(from.y, target.y, 11) + 5, (from.z + target.z) / 2) : null;
        // 字幕在镜头走到一半时上：既不太早，也不等停住。
        let textShown = false;
        await this.playTween(shot.dur, (eased, t) => {
          // 匀速：整镜一直慢慢动着，切的时候画面还在走，接下一镜就不突兀。
          const k = t;
          if (!textShown && k > .5) { $("cinema-text").textContent = this.t(shot.text); textShown = true; }
          if (arc) {
            const u = 1 - k;
            this.camera.position.set(
              u * u * from.x + 2 * u * k * arc.x + k * k * target.x,
              u * u * from.y + 2 * u * k * arc.y + k * k * target.y,
              u * u * from.z + 2 * u * k * arc.z + k * k * target.z);
          }
          else this.camera.position.copy(from.clone().lerp(target, k));
          this.lastLook = lookFrom.clone().lerp(lookTo, k);
          this.camera.lookAt(this.lastLook);
          if (this.storyFill) this.storyFill.position.copy(this.camera.position).add(new THREE.Vector3(0, .3, 0));
          this.tickStageCast();
          shot.animate?.call(this, k);
        });
      }
    } finally {
      this.renderer.toneMappingExposure = prevExposure;
      this.avatar.visible = avatarVisible;
      if (this.storyFill) { this.scene.remove(this.storyFill); this.storyFill = null; }
      dialogue.hidden = dialogueHidden;
      hint.hidden = hintHidden;
      for (const group of hiddenMarkers) group.visible = true;
      document.body.classList.remove("cinema-on");
      $("cinema-progress").hidden = false;
      $("cinema").hidden = true;
      this.transition = false;
      this.releaseStageCast();
      this.lastLook = null;
    }
  }
  // 熟睡的诺拉：侧躺在床面，胸口轻轻起伏。
  spawnSleeper() {
    if (this.stageCast) return;
    this.stageCast = [];
    const nora = this.makeActor("nora", "");
    const gy = this.nav?.elevation(1.2, 1.2) ?? 3.56;
    nora.group.position.set(-.85, gy + .52, -1.5);
    nora.group.rotation.set(0, 0, 1.5);   // 身体沿床面放平
    this.scene.add(nora.group);
    this.stageCast.push(nora);
  }
  // 开场用：花店门口的小诺拉，推门出来、站住抬头看雪。
  spawnDoorNora() {
    if (this.stageCast) return;
    this.stageCast = [];
    const entry = this.makeActor("nora", "");
    const door = [-30.16, 20.52];              // 花店临街的门（世界坐标）
    const gy = this.nav?.elevation(door[0], -door[1]) ?? 0;
    entry.door = new THREE.Vector3(door[0], gy, door[1]);
    // 门口朝街心，出门后往镜头这边走。
    entry.heading = new THREE.Vector3(.72, 0, .69).normalize();
    entry.group.position.copy(entry.door);
    entry.group.rotation.y = Math.atan2(entry.heading.x, entry.heading.z);
    this.scene.add(entry.group);
    entry.child = entry.group.children[0];
    this.playClip(entry.child, "walk", 0);
    this.castTickAt = performance.now();
    this.stageCast.push(entry);
  }
  // 演出用的临时角色自己走动画：playStory 每帧调一次。
  tickStageCast() {
    const now = performance.now();
    const dt = Math.min(.12, (now - (this.castTickAt || now)) / 1000);
    this.castTickAt = now;
    for (const entry of this.stageCast || []) entry.group.traverse(node => node.userData.rig?.mixer.update(dt));
  }
  // 出门 → 站住 → 仰头：前四成时间走两步，之后停在门口看雪。
  walkOutNora(t) {
    const entry = this.stageCast?.[0];
    if (!entry || !entry.door) return;
    const walk = Math.min(1, t / .42);
    const eased = walk * walk * (3 - 2 * walk);
    entry.group.position.copy(entry.door).addScaledVector(entry.heading, 1.25 * eased);
    if (walk >= 1) this.playClip(entry.child, "idle", .25);
    // 停住后整个身子微微后仰，看起来是抬头看雪。
    entry.group.rotation.x = -.1 * Math.max(0, (t - .55) / .35);
  }
  // 木偶戏观众：两排大人 + 一排孩子 + 台上的诺拉。
  spawnAudience() {
    if (this.stageCast) return;
    this.stageCast = [];
    this.stageLights = [];
    this.lighting.traverse(node => { if (node.isLight) { node.userData.baseI = node.intensity; this.stageLights.push(node); } });
    const rows = [["rose", "萝丝", -2.2, -1.55], ["finn", "芬恩", -1.15, -2.4], ["hank", "汉克", -.05, -1.5], ["ada", "艾达", 1.0, -2.4], ["gwen", "格温", 2.05, -1.55]];
    for (const [sig, name, x, y] of rows) {
      const entry = this.makeActor(sig, name);
      const gy = this.nav.elevation(x, y);
      entry.group.position.set(x, gy ?? 0, -y);
      entry.group.rotation.y = Math.PI;
      this.scene.add(entry.group);
      this.stageCast.push(entry);
    }
    const kids = this.makeActor("kids", "");
    const kgy = this.nav.elevation(.3, -.85);
    kids.group.position.set(.3, kgy ?? 0, .85);
    kids.group.rotation.y = Math.PI;
    this.scene.add(kids.group);
    this.stageCast.push(kids);
    const nora = this.makeActor("nora", "");
    // 台口前沿（幕布外侧），从幕布边探出身来；台面比大厅地面高约半米。
    const ny = (this.nav.elevation(.15, 1.75) ?? 0) + .55;
    nora.group.position.set(.15, ny, -1.75);
    this.scene.add(nora.group);
    this.stageCast.push(nora);
    this.stageNora = nora;
  }
  releaseStageCast() {
    this.stageLights?.forEach(l => { if (l.userData.baseI != null) l.intensity = l.userData.baseI; });
    this.stageLights = null;
    this.stageNora = null;
    this.stageCast?.forEach(entry => this.releaseActor(entry));
    this.stageCast = null;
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
    // 立体练习本打开期间完全接管渲染循环，世界暂停更新。
    if (this.notebook) { this.notebookFrame(dt); return; }
    if (this.holding) {
      const held = (performance.now() - this.holdStart) / 1000;
      $("hold-progress").firstElementChild.style.width = Math.min(100, held / 2 * 100) + "%";
    }
    this.updateMovement(dt);
    this.updatePatrol(dt);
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
    const p = this.state.progress;
    const patrol = GUARDS[p.scene] && !p.hiding;
    const finale = p.cutscene_at && !p.ending && Date.now()/1000 - p.cutscene_at >= 40;
    if ((patrol || finale) && !this.stairPending && !this.deerPending && !this.busy && !this.moveFlight &&
        !this.transition && (this.tickAt === undefined || time - this.tickAt > 1200)) {
      this.tickAt = time;
      this.moveTask = this.postMove(null, false);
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
    if (this.notebook) {
      this.notebook.camera.aspect = this.camera.aspect;
      this.notebook.camera.updateProjectionMatrix();
    }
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
      // 立体练习本开着时，方向键只管翻页。
      if (this.notebook) {
        if (event.code === "ArrowLeft") this.flipNotebook(-1);
        else if (event.code === "ArrowRight") this.flipNotebook(1);
        return;
      }
      if ($("choice-dialog").open || this.deerPending) return;
      if (BIND_ORDER.some(id => id.startsWith("slot") && b[id] === event.code)) event.preventDefault();
      this.keys.add(event.code);
      if (event.repeat) return;
      if (event.code === b.view) this.toggleView();
      if (event.code === b.jump) this.startJump();
      if (event.code === b.pickup) { this.interact(); this.beginHold(); }
      if (event.code === b.talk) {
        // 聊天框开着时，F 一定能把它关掉；没开时再去找身边的诺拉。
        if (!this.closeChat()) {
          const best = this.candidates()[0];
          if (best?.obj.id === "nora") this.openChat();
        }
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
      // 聊天框开着时不抢鼠标，不然光标消失就没法点面板上的关闭按钮。
      if ($("chat-box") && !$("chat-box").hidden) return;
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
    // 立体练习本的翻页与合上：按钮拦截冒泡，页面其余部分按左右半区翻页。
    $("book-prev").onclick = event => { event.stopPropagation(); this.flipNotebook(-1); };
    $("book-next").onclick = event => { event.stopPropagation(); this.flipNotebook(1); };
    $("book-close").onclick = event => { event.stopPropagation(); this.closeNotebook(); };
    $("book-root").addEventListener("click", event => {
      if (event.target.closest("button") || this.transition) return;
      const rect = event.currentTarget.getBoundingClientRect();
      this.flipNotebook(event.clientX - rect.left < rect.width / 2 ? -1 : 1);
    });
    $("book-root").addEventListener("mousemove", event => {
      if (this.notebook) this.notebook.mouse = [(event.clientX / innerWidth - .5) * 2, (event.clientY / innerHeight - .5) * 2];
    });
    $("drop-item").onclick = () => this.action("drop", {});
    $("close-dialogue").onclick = () => { $("dialogue").hidden = true; };
    $("close-chat").onclick = () => this.closeChat();
    $("task-toggle").onclick = () => { $("task-details").hidden = !$("task-details").hidden; };
    $("close-map").onclick = () => { $("map-panel").hidden = true; };
    $("close-settings").onclick = () => { $("settings-panel").hidden = true; };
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
    if (id === "task-panel" && !panel.hidden && !this.taskPanelSeen) {
      this.taskPanelSeen = true;
      try { localStorage.setItem("apple-town-task-seen", "1"); } catch (e) {}
    }
    if (!panel.hidden) document.exitPointerLock?.();
  }

  // Esc 逐层关界面：先关弹出的对话框，再关面板，最后关诺拉的聊天框。
  // 返回 true 表示这次按键已经被界面消化掉，不该再传给移动逻辑。
  closeOverlays() {
    if (this.notebook) { this.closeNotebook(); return true; }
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
    if (this.closeChat()) return true;
    return false;
  }
  // 和诺拉聊天要打字，先把鼠标锁定放开：否则指针还被画布抓着，
  // 面板上的 × 根本点不到，Esc 又会被浏览器吃掉用来退出锁定。
  openChat() {
    $("chat-box").hidden = false;
    document.exitPointerLock?.();
    $("chat-input").focus();
  }
  closeChat() {
    const chat = $("chat-box");
    if (!chat || chat.hidden) return false;
    chat.hidden = true;
    $("chat-input").blur();
    return true;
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
    // 想再看一遍开场：从设置里重播空镜，播完淡回游戏，不动存档。
    $("replay-intro").onclick = () => {
      $("settings-panel").hidden = true;
      this.replayIntro();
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
    $("letter-close").onclick = () => {
      $("letter").hidden = true;
      if (this.state?.progress && !this.state.progress.alias) $("alias-dialog").showModal();
    };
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

// ---------- 立体练习本的纸面：牛皮纸、钢笔字、蜡笔涂鸦 ----------
// 固定种子的伪随机，保证每次打开同一页斑点一致。
let PAPER_SEED = 7;
const srand = () => (PAPER_SEED = PAPER_SEED * 16807 % 2147483647) / 2147483647;
const HAND = "'Segoe Print','Comic Sans MS','Microsoft YaHei',cursive";

function paperBase(ctx, w, h) {
  PAPER_SEED = 7;
  const grad = ctx.createLinearGradient(0, 0, w, h);
  grad.addColorStop(0, "#f0e4c3"); grad.addColorStop(.55, "#eadbb4"); grad.addColorStop(1, "#e0cc9a");
  ctx.fillStyle = grad; ctx.fillRect(0, 0, w, h);
  for (let i = 0; i < 80; i++) {
    ctx.fillStyle = "rgba(120,90,50," + (.03 + srand() * .06).toFixed(3) + ")";
    ctx.beginPath(); ctx.arc(srand() * w, srand() * h, 1 + srand() * 3, 0, 7); ctx.fill();
  }
  const edge = ctx.createRadialGradient(w / 2, h / 2, h * .3, w / 2, h / 2, w * .7);
  edge.addColorStop(0, "rgba(0,0,0,0)"); edge.addColorStop(1, "rgba(90,60,30,.2)");
  ctx.fillStyle = edge; ctx.fillRect(0, 0, w, h);
  // 练习本横线与左侧装订孔
  ctx.strokeStyle = "rgba(180,80,80,.22)"; ctx.lineWidth = 1;
  for (let y = 108; y < h - 18; y += 46) { ctx.beginPath(); ctx.moveTo(26, y); ctx.lineTo(w - 26, y); ctx.stroke(); }
  ctx.fillStyle = "rgba(80,60,40,.25)";
  for (let y = 84; y < h; y += 96) { ctx.beginPath(); ctx.arc(22, y, 7, 0, 7); ctx.fill(); }
}

function writeText(ctx, text, x, y, size, color, align = "left") {
  ctx.fillStyle = color; ctx.font = size + "px " + HAND;
  ctx.textAlign = align; ctx.textBaseline = "top";
  String(text).split("\n").forEach((line, i) => ctx.fillText(line, x, y + i * size * 1.55));
}

const INK = "#3a4a6b", PENCIL = "#8a8578";
// 儿童蜡笔色卡：高饱和、微微不匀。轮廓用深蜡笔红棕，线稿仍用铅笔灰。
const CRAYON = {red:"#e2453a", orange:"#f28c2a", yellow:"#f7c948", green:"#5aa64c", blue:"#4a90d9", pink:"#ef8fb0", purple:"#8e6fc1", brown:"#9c6b3c", white:"#fdf6e8", sky:"#bfe3f2"};
const CRAYON_LINE = "#c04a30";

// 蜡笔笔触：路径碎化加抖动（歪扭手绘线），先铺一层宽而透的底（蜡质扩散），再压一条窄的重线（重压痕）。
function crayonStroke(ctx, pts, color, w = 5) {
  const dense = [];
  pts.forEach(([x, y], i) => {
    if (!i) { dense.push([x, y]); return; }
    const [px, py] = pts[i - 1];
    const n = Math.max(1, Math.round(Math.hypot(x - px, y - py) / 16));
    for (let k = 1; k <= n; k++)
      dense.push([px + (x - px) * k / n + (Math.random() * 3.2 - 1.6), py + (y - py) * k / n + (Math.random() * 3.2 - 1.6)]);
  });
  ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.strokeStyle = color;
  for (const [alpha, lw] of [[.34, w * 2.1], [.88, w]]) {
    ctx.globalAlpha = alpha; ctx.lineWidth = lw;
    ctx.beginPath();
    dense.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
}

// 蜡笔填色：向外放大偏移（涂出轮廓线外），两层半透明叠出不匀的蜡感。
function crayonFill(ctx, pts, color, grow = 1.06) {
  const cx = pts.reduce((s, p) => s + p[0], 0) / pts.length;
  const cy = pts.reduce((s, p) => s + p[1], 0) / pts.length;
  const grown = pts.map(([x, y]) => [cx + (x - cx) * grow + (Math.random() * 7 - 3.5), cy + (y - cy) * grow + (Math.random() * 7 - 3.5)]);
  ctx.fillStyle = color;
  for (const alpha of [.5, .48]) {
    ctx.globalAlpha = alpha;
    ctx.beginPath();
    grown.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
    ctx.closePath(); ctx.fill();
  }
  ctx.globalAlpha = 1;
}

// 蜡笔斜涂排线：填充区内不匀的来回涂抹。
function scribbleShade(ctx, x0, y0, x1, y1, color) {
  ctx.save();
  ctx.globalAlpha = .22; ctx.strokeStyle = color; ctx.lineWidth = 3.4; ctx.lineCap = "round";
  for (let x = x0; x < x1; x += 8 + Math.random() * 7) {
    ctx.beginPath();
    ctx.moveTo(x + Math.random() * 4, y0 + Math.random() * 10);
    ctx.lineTo(x - 4 + Math.random() * 9, y1 - Math.random() * 10);
    ctx.stroke();
  }
  ctx.restore();
}

function crayonCircle(ctx, cx, cy, r, color, fill, lw = 4.5) {
  const pts = [];
  const start = Math.random() * 6.28;
  for (let a = 0; a <= 6.6; a += .42) pts.push([cx + Math.cos(a + start) * r, cy + Math.sin(a + start) * r]);
  if (fill) crayonFill(ctx, pts.slice(0, 16), color, 1.05);
  crayonStroke(ctx, pts, color, lw);
}

// 小孩画的太阳：亮黄圆 + 放射线，永远画在角落。
function crayonSun(ctx, cx, cy, r = 34) {
  crayonCircle(ctx, cx, cy, r, CRAYON.yellow, true);
  for (let i = 0; i < 8; i++) {
    const a = i * Math.PI / 4 + Math.random() * .2;
    crayonStroke(ctx, [[cx + Math.cos(a) * (r + 6), cy + Math.sin(a) * (r + 6)], [cx + Math.cos(a) * (r + 22), cy + Math.sin(a) * (r + 22)]], CRAYON.orange, 4);
  }
}

function crayonCloud(ctx, cx, cy, s = 1) {
  const puff = (dx, dy, r) => crayonCircle(ctx, cx + dx * s, cy + dy * s, r * s, CRAYON.blue, false, 3.6);
  puff(-26, 4, 16); puff(0, -8, 20); puff(26, 4, 16);
}

function crayonHeart(ctx, cx, cy, s = 1, color = CRAYON.pink) {
  const pts = [];
  for (let a = 0; a <= 6.4; a += .45) {
    const r = s * (2.2 - 2 * Math.cos(a) * Math.cos(a));
    pts.push([cx + Math.sin(a) * r * 10, cy - Math.cos(a) * r * 10 - s * 8]);
  }
  crayonFill(ctx, pts, color, 1.1);
  crayonStroke(ctx, pts, color, 3);
}

function crayonStar(ctx, cx, cy, r = 14, color = CRAYON.yellow, fill = true) {
  const pts = [];
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + i * Math.PI / 5;
    const rr = i % 2 ? r * .45 : r;
    pts.push([cx + Math.cos(a) * rr, cy + Math.sin(a) * rr]);
  }
  if (fill) crayonFill(ctx, pts, color, 1.12);
  crayonStroke(ctx, pts, color, 3.4);
}

// 页边角的小涂鸦：螺旋蜗牛线、波浪、小草。
function crayonMarginDoodles(ctx, w, h, side) {
  const mx = side ? w - 26 : 40;
  for (let i = 0; i < 3; i++) {
    const cx = mx + (Math.random() * 14 - 7), cy = 210 + i * 116 + Math.random() * 30;
    const pts = [];
    for (let a = 0; a < 9; a += .3) pts.push([cx + Math.cos(a) * a * 1.9, cy + Math.sin(a) * a * 1.9]);
    crayonStroke(ctx, pts, [CRAYON.purple, CRAYON.green, CRAYON.orange][i], 2.8);
  }
}

// 一只袜子木偶：蜡笔描边、涂出线的条纹、圆点眼、大弧笑、腮红、连指圆手。done 上蜡笔色，否则铅笔线稿。
function sockPuppet(ctx, cx, cy, scale, done, tilt = 0) {
  ctx.save(); ctx.translate(cx, cy); ctx.rotate(tilt); ctx.scale(scale, scale);
  const body = [[-52,-90],[30,-96],[58,-40],[62,20],[44,78],[-8,86],[-50,66],[-64,10],[-58,-40]];
  const line = done ? CRAYON_LINE : PENCIL;
  if (done) {
    crayonFill(ctx, body, CRAYON.red, 1.07);
    scribbleShade(ctx, -50, -70, 55, 60, "#b23830");
    // 涂出轮廓的白条纹
    ctx.save(); ctx.globalAlpha = .85; ctx.strokeStyle = CRAYON.white; ctx.lineWidth = 9; ctx.lineCap = "round";
    ctx.beginPath(); ctx.moveTo(-56, -30); ctx.quadraticCurveTo(0, -12, 58, -34); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(-50, 22); ctx.quadraticCurveTo(0, 36, 50, 16); ctx.stroke();
    ctx.restore();
  }
  crayonStroke(ctx, [...body, body[0]], line, 4.4);
  if (done) { crayonCircle(ctx, -6, -104, 13, CRAYON.white, true, 3.4); }
  else crayonStroke(ctx, [[-20,-104],[-8,-104]], PENCIL, 3);
  // 圆点眼 + 大弧笑 + 腮红
  ctx.fillStyle = done ? "#33261c" : PENCIL;
  ctx.beginPath(); ctx.arc(-24, -60, 7.5, 0, 7); ctx.fill();
  ctx.beginPath(); ctx.arc(16, -60, 7.5, 0, 7); ctx.fill();
  crayonStroke(ctx, [[-22, -40], [-4, -26], [18, -38]], line, 4);
  if (done) { ctx.globalAlpha = .55; ctx.fillStyle = CRAYON.pink;
    ctx.beginPath(); ctx.arc(-40, -44, 8, 0, 7); ctx.fill();
    ctx.beginPath(); ctx.arc(32, -44, 8, 0, 7); ctx.fill(); ctx.globalAlpha = 1; }
  // 连指圆手
  crayonCircle(ctx, -70, 26, 10, done ? CRAYON.orange : PENCIL, done, 3.4);
  crayonCircle(ctx, 68, 30, 10, done ? CRAYON.orange : PENCIL, done, 3.4);
  ctx.restore();
}

function drawDoodle(ctx, key, done) {
  // 蜡笔画的主角画得夸张地大，其余一切小小的。
  const line = done ? CRAYON_LINE : PENCIL;
  if (key === "puppets") {
    sockPuppet(ctx, 360, 340, 1.5, done);
    crayonStar(ctx, 560, 258, 16, done ? CRAYON.yellow : PENCIL);
    if (done) { ctx.fillStyle = INK; ctx.font = "bold 40px " + HAND; ctx.fillText("×3", 540, 396); }
  } else if (key === "stage") {
    // 纸板山画得特别大，小屋小小的（小孩的比例感）
    if (done) { crayonFill(ctx, [[96,468],[268,266],[440,468]], CRAYON.green, 1.05); scribbleShade(ctx, 150, 380, 380, 460, "#4c8f42"); }
    crayonStroke(ctx, [[96,468],[268,266],[440,468], [96,468]], line, 5);
    if (done) { crayonFill(ctx, [[430,468],[430,368],[502,330],[576,368],[576,468]], CRAYON.orange, 1.05); }
    crayonStroke(ctx, [[430,468],[430,368],[502,330],[576,368],[576,468],[430,468]], line, 4.4);
    crayonStroke(ctx, [[466,468],[466,408],[528,408],[528,468]], line, 3.4);
    for (const s of [-1, 1]) {
      const x0 = s < 0 ? 60 : 640;
      if (done) crayonFill(ctx, [[x0,290],[x0 + s * 48,290],[x0 + s * 30,478],[x0,478]], CRAYON.red, 1.04);
      crayonStroke(ctx, [[x0,290],[x0 + s * 48,290],[x0 + s * 30,478],[x0,478],[x0,290]], line, 4);
    }
  } else if (key === "lights") {
    // 一串垂弧灯泡：灯泡画得又大又圆
    crayonStroke(ctx, [[110,286],[250,356],[384,296],[518,360],[658,286]], line, 4.4);
    const bulbs = [[150,312],[286,368],[384,312],[492,372],[624,306]];
    bulbs.forEach(([x, y], i) => {
      const color = [CRAYON.yellow, CRAYON.red, CRAYON.green, CRAYON.blue, CRAYON.pink][i];
      crayonStroke(ctx, [[x - 14, y - 6], [x + 14, y - 6], [x + 14, y + 4], [x - 14, y + 4], [x - 14, y - 6]], line, 3.2);
      crayonCircle(ctx, x, y + 28, 24, color, done, 4.4);
      if (done) { ctx.globalAlpha = .5; ctx.fillStyle = CRAYON.white;
        ctx.beginPath(); ctx.arc(x - 8, y + 20, 6, 0, 7); ctx.fill(); ctx.globalAlpha = 1; }
    });
  } else if (key === "cookies") {
    if (done) { crayonFill(ctx, [[196,442],[232,388],[536,388],[572,442],[536,486],[232,486]], CRAYON.sky, 1.04); }
    crayonStroke(ctx, [[196,442],[232,388],[536,388],[572,442],[536,486],[232,486],[196,442]], line, 4.4);
    [[318,398],[414,372],[478,416]].forEach(([x, y], i) => {
      crayonCircle(ctx, x, y, 40, done ? CRAYON.brown : PENCIL, done, 4.6);
      ctx.fillStyle = done ? "#5c3a1e" : PENCIL;
      [[-10,-8],[12,2],[-2,14],[8,-14]].forEach(([dx, dy]) => { ctx.beginPath(); ctx.arc(x + dx, y + dy, 5, 0, 7); ctx.fill(); });
      // 最大的那块缺了一口
      if (i === 0) crayonStroke(ctx, [[x + 22, y - 30], [x + 34, y - 16], [x + 30, y - 2]], done ? CRAYON.sky : PENCIL, 5);
    });
  } else if (key === "card") {
    if (done) crayonFill(ctx, [[250,300],[518,300],[518,470],[250,470]], CRAYON.white, 1.03);
    crayonStroke(ctx, [[250,300],[518,300],[518,470],[250,470],[250,300]], line, 4.6);
    crayonStroke(ctx, [[250,300],[384,420],[518,300]], line, 4);
    crayonHeart(ctx, 384, 468, 1.5, done ? CRAYON.red : PENCIL);
    crayonHeart(ctx, 300, 350, .7, done ? CRAYON.pink : PENCIL);
    crayonHeart(ctx, 470, 340, .55, done ? CRAYON.purple : PENCIL);
  } else if (key === "end") {
    // 一颗大星星和彩虹弧
    crayonStar(ctx, 384, 330, 52, done ? CRAYON.yellow : PENCIL);
    if (done) {
      const arcs = [CRAYON.red, CRAYON.orange, CRAYON.yellow, CRAYON.green, CRAYON.blue, CRAYON.purple];
      arcs.forEach((c, i) => crayonStroke(ctx, [[190, 470 - i * 13], [286, 400 - i * 13], [384, 388 - i * 13], [482, 400 - i * 13], [578, 470 - i * 13]], c, 6));
    } else {
      crayonStroke(ctx, [[190, 470], [286, 400], [384, 388], [482, 400], [578, 470]], PENCIL, 4);
    }
  } else if (key === "finale") {
    // 小舞台全景：拉开的帘、三个木偶、灯、撒花
    if (done) crayonFill(ctx, [[168,478],[168,270],[588,270],[588,478]], CRAYON.sky, 1.03);
    crayonStroke(ctx, [[168,478],[168,270],[588,270],[588,478],[168,478]], line, 5);
    for (const [x0, x1] of [[168, 306], [450, 588]]) {
      if (done) crayonFill(ctx, [[x0,270],[x1,270],[x1 - 30,478],[x0 + 30,478]], CRAYON.red, 1.03);
      crayonStroke(ctx, [[x0,270],[x1,270],[x1 - 30,478],[x0 + 30,478]], line, 4);
    }
    [[302, .72], [384, .9], [468, .72]].forEach(([x, s]) => sockPuppet(ctx, x, 428 - s * 22, s, done, (x - 384) * .0016));
    if (done) {
      [[214,240],[384,206],[556,240]].forEach(([x, y]) => crayonCircle(ctx, x, y, 16, CRAYON.yellow, true, 4));
      [[250,486],[340,500],[430,492],[520,500]].forEach(([x, y], i) =>
        crayonHeart(ctx, x, y, .5, [CRAYON.pink, CRAYON.purple, CRAYON.red, CRAYON.orange][i]));
    }
  }
}

function drawPageTexture(key, done, side, lang) {
  const T = k => window.townI18n ? window.townI18n.t(lang, k) : "";
  const canvas = document.createElement("canvas");
  canvas.width = 768; canvas.height = 576;
  const ctx = canvas.getContext("2d");
  paperBase(ctx, canvas.width, canvas.height);
  // 书脊阴影：右页贴图左端在书脊，左页贴图右端在书脊（左页几何 U 反向）。
  const shadow = ctx.createLinearGradient(side ? 0 : canvas.width, 0, side ? 90 : canvas.width - 90, 0);
  shadow.addColorStop(0, "rgba(60,40,20,.34)"); shadow.addColorStop(1, "rgba(60,40,20,0)");
  ctx.fillStyle = shadow; ctx.fillRect(0, 0, canvas.width, canvas.height);
  const title = T("book." + key + ".title"), body = T("book." + key + ".body");
  writeText(ctx, title, 58, 44, 40, done ? "#a03325" : "#5c5850");
  writeText(ctx, body, 58, 130, 27, INK);
  drawDoodle(ctx, key, done);
  // 小孩的页边装饰：角落大太阳、云、散落的心和星、蜗牛线圈
  const sunX = side ? 660 : 108;
  crayonSun(ctx, sunX, 252, 30);
  crayonCloud(ctx, side ? 150 : 620, 240, .9);
  crayonHeart(ctx, side ? 700 : 68, 470, .55, done ? CRAYON.pink : PENCIL);
  crayonStar(ctx, side ? 646 : 122, 508, 12, done ? CRAYON.orange : PENCIL);
  crayonStar(ctx, side ? 60 : 708, 300, 9, done ? CRAYON.blue : PENCIL);
  crayonMarginDoodles(ctx, canvas.width, canvas.height, side);
  if (!done) writeText(ctx, T("book.todo"), 706, 512, 22, PENCIL, "right");
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}

// 立牌纸卡底：白纸卡 + 歪扭的蜡笔边框，像从图画本上剪下来的一张画。
function popupCard(ctx, w, h) {
  ctx.fillStyle = "#fbf4e0";
  ctx.beginPath();
  ctx.moveTo(6, 6); ctx.lineTo(w - 6, 6); ctx.lineTo(w - 6, h - 6); ctx.lineTo(6, h - 6);
  ctx.closePath(); ctx.fill();
  const frame = [[10, 10], [w - 12, 8], [w - 8, h - 14], [12, h - 8], [10, 10]];
  crayonStroke(ctx, frame, CRAYON.orange, 4.5);
}

// 立牌画：每页一个放大主角，蜡笔风与页面涂鸦同一套笔触；完成度决定彩色或线稿。
function drawPopupTexture(key, done) {
  const canvas = document.createElement("canvas");
  canvas.width = 256; canvas.height = 224;
  const ctx = canvas.getContext("2d");
  popupCard(ctx, canvas.width, canvas.height);
  const line = done ? CRAYON_LINE : PENCIL;
  if (key === "puppets") {
    sockPuppet(ctx, 122, 122, .95, done);
    crayonStar(ctx, 200, 52, 12, done ? CRAYON.yellow : PENCIL);
    crayonHeart(ctx, 52, 178, .5, done ? CRAYON.pink : PENCIL);
  } else if (key === "stage") {
    if (done) crayonFill(ctx, [[58,198],[118,96],[180,198]], CRAYON.green, 1.05);
    crayonStroke(ctx, [[58,198],[118,96],[180,198],[58,198]], line, 4.4);
    if (done) crayonFill(ctx, [[168,198],[168,140],[200,120],[200,198]], CRAYON.orange, 1.05);
    crayonStroke(ctx, [[168,198],[168,140],[200,120],[200,198],[168,198]], line, 3.6);
    for (const s of [-1, 1]) {
      const x0 = 128 + s * 84;
      if (done) crayonFill(ctx, [[x0,44],[x0 + s * 34,44],[x0 + s * 22,198],[x0,198]], CRAYON.red, 1.04);
      crayonStroke(ctx, [[x0,44],[x0 + s * 34,44],[x0 + s * 22,198],[x0,198],[x0,44]], line, 3.8);
    }
  } else if (key === "lights") {
    crayonStroke(ctx, [[40,52],[128,102],[216,52]], line, 4);
    [[64,86],[128,110],[192,86]].forEach(([x, y], i) => {
      const color = [CRAYON.yellow, CRAYON.red, CRAYON.green][i];
      crayonStroke(ctx, [[x - 11, y - 4], [x + 11, y - 4], [x + 11, y + 6], [x - 11, y + 6], [x - 11, y - 4]], line, 3);
      crayonCircle(ctx, x, y + 26, 20, color, done, 4);
    });
  } else if (key === "cookies") {
    if (done) crayonFill(ctx, [[36,192],[58,160],[198,160],[220,192],[198,216],[58,216]], CRAYON.sky, 1.04);
    crayonStroke(ctx, [[36,192],[58,160],[198,160],[220,192],[198,216],[58,216],[36,192]], line, 4);
    [[88,132],[148,104],[188,144]].forEach(([x, y], i) => {
      crayonCircle(ctx, x, y, 24, done ? CRAYON.brown : PENCIL, done, 4.2);
      ctx.fillStyle = done ? "#5c3a1e" : PENCIL;
      [[-6,-6],[8,0],[-2,8]].forEach(([dx, dy]) => { ctx.beginPath(); ctx.arc(x + dx, y + dy, 3.6, 0, 7); ctx.fill(); });
    });
  } else if (key === "card") {
    if (done) crayonFill(ctx, [[56,60],[200,60],[200,186],[56,186]], CRAYON.white, 1.03);
    crayonStroke(ctx, [[56,60],[200,60],[200,186],[56,186],[56,60]], line, 4.2);
    crayonStroke(ctx, [[56,60],[128,140],[200,60]], line, 3.8);
    crayonHeart(ctx, 128, 184, 1.1, done ? CRAYON.red : PENCIL);
  } else if (key === "finale") {
    if (done) crayonFill(ctx, [[34,206],[34,42],[222,42],[222,206]], CRAYON.sky, 1.03);
    crayonStroke(ctx, [[34,206],[34,42],[222,42],[222,206],[34,206]], line, 4.4);
    for (const [x0, x1] of [[34, 88], [168, 222]]) {
      if (done) crayonFill(ctx, [[x0,42],[x1,42],[x1 - 16,206],[x0 + 16,206]], CRAYON.red, 1.03);
      crayonStroke(ctx, [[x0,42],[x1,42],[x1 - 16,206],[x0 + 16,206]], line, 3.6);
    }
    [[104, .55], [128, .68], [152, .55]].forEach(([x, s]) => sockPuppet(ctx, x, 172 - s * 16, s, done, 0));
    crayonStar(ctx, 128, 26, 10, done ? CRAYON.yellow : PENCIL);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

// 书页的自然拱面：书脊一侧平贴，向页缘渐渐翘起（三次曲线），立体书的页面从不平坦。
function bendPage(geo, sign = 1) {
  const pos = geo.attributes.position;
  let span = 0;
  for (let i = 0; i < pos.count; i++) span = Math.max(span, Math.abs(pos.getX(i)));
  for (let i = 0; i < pos.count; i++) {
    const t = Math.min(1, Math.abs(pos.getX(i)) / span);
    pos.setZ(i, pos.getZ(i) + Math.pow(t, 3) * .11 * sign);
  }
  pos.needsUpdate = true;
  geo.computeVertexNormals();
  return geo;
}

// 立体纸片立牌：主画板底部带一条向后折的纸脚（真立体书的折翼做法），
// 立起时纸脚贴在页面上——不再用会插进页面下方的斜撑。
function makePopup(key, done) {
  const group = new THREE.Group();
  const stand = new THREE.Group();
  const material = new THREE.MeshStandardMaterial({map:drawPopupTexture(key, done), transparent:true, alphaTest:.08, side:THREE.DoubleSide, roughness:.9});
  const board = new THREE.Mesh(new THREE.PlaneGeometry(.44, .385), material);
  board.position.y = .19;
  const flap = new THREE.Mesh(
    new THREE.PlaneGeometry(.28, .15).translate(0, -.075, 0),
    new THREE.MeshStandardMaterial({color:0xf1e6cb, roughness:1, side:THREE.DoubleSide}));
  flap.position.y = -.186;
  flap.rotation.x = 1.62;
  board.add(flap);
  stand.add(board);
  stand.rotation.x = -Math.PI / 2;
  group.add(stand);
  group.userData = {stand, phase: Math.random() * 6.28, key};
  return group;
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
