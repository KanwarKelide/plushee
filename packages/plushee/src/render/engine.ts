import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { parseContract } from '../contract/parse';
import { BODY_NODE, EXTRAS_KEY, type ErrorCode, type MascotContract, type Palette, REQUIRED_ATTRIBUTES } from '../contract/types';
import { type MascotState, type Motion, type MotionFrame, createMotion } from '../motion/motion';
import { buildFace, type Face, faceInk } from './face';
import { placeholder } from './placeholder';
import { type PresetName, createPresetMaterials, recolorPresetMaterials } from './presets';
import { faceOnRegionB, splitByRegion } from './region';
import { sharedShadow } from './textures';

export interface RendererLike {
  setSize(w: number, h: number, updateStyle?: boolean): void;
  setPixelRatio(r: number): void;
  render(scene: THREE.Scene, camera: THREE.Camera): void;
  dispose(): void;
  forceContextLoss(): void;
  /** WebGLRenderer has it (three >= r158); fakes may not. */
  compileAsync?(scene: THREE.Object3D, camera: THREE.Camera): Promise<unknown>;
}

export interface EngineOptions {
  canvas: HTMLCanvasElement;
  createRenderer?: (canvas: HTMLCanvasElement) => RendererLike;
  loadGltf?: (src: string) => Promise<{ scene: THREE.Object3D }>;
  random?: () => number;
}

const TINT = new THREE.Color('#8f9bb0');
/** Look test: the frown and the O-mouth sit 0.02 below the smile at eye radius 0.15. */
const MOUTH_DROP = 0.02 / 0.15;
/** three.js names (as GLTFLoader maps them) for the glTF attributes the validator requires. */
const THREE_ATTRIBUTE: Record<(typeof REQUIRED_ATTRIBUTES)[number], string> = {
  POSITION: 'position',
  NORMAL: 'normal',
  TEXCOORD_0: 'uv',
  _REGION: '_region',
};

function defaultRenderer(canvas: HTMLCanvasElement): RendererLike {
  const r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  r.toneMapping = THREE.ACESFilmicToneMapping;
  return r;
}

function defaultLoad(src: string) {
  return new GLTFLoader().loadAsync(src);
}

export class MascotEngine {
  readonly scene = new THREE.Scene();
  readonly camera = new THREE.PerspectiveCamera(28, 1, 0.1, 100);
  private renderer: RendererLike;
  private loadGltf: (src: string) => Promise<{ scene: THREE.Object3D }>;
  private motion: Motion;
  private root = new THREE.Group();
  private hop = new THREE.Group();
  private squash = new THREE.Group();
  private upper = new THREE.Group();
  private content = new THREE.Group();
  private body: THREE.Mesh | null = null;
  private face: Face | null = null;
  private faceOnB = false;
  private contract: MascotContract | null = null;
  private materials: [THREE.MeshPhysicalMaterial, THREE.MeshPhysicalMaterial] | null = null;
  private baseA = new THREE.Color();
  private state: MascotState = 'idle';
  private preset: PresetName = 'plush';
  private palette: Palette | null = null;
  private pointer = { x: 0, y: 0, active: false };
  private pointerMoved = false;
  private hovered = false;
  private loadToken = 0;
  /** frames: renders completed; renderMs: smoothed CPU time per render() call (GPU cost shows up as lower fps). */
  readonly stats = { frames: 0, renderMs: 0 };
  // Look-test parity (design D1): contact shadow + success sparks.
  private shadow = new THREE.Mesh(
    new THREE.PlaneGeometry(2.4, 2.4),
    new THREE.MeshBasicMaterial({ map: sharedShadow(), transparent: true, depthWrite: false }),
  );
  private sparkGeometry = new THREE.SphereGeometry(0.06, 10, 8);
  private sparks = Array.from({ length: 10 }, () => ({ mesh: new THREE.Mesh(this.sparkGeometry), v: new THREE.Vector3(), life: 0 }));
  private random: () => number;
  private reduced = false;
  private disposed = false;
  private warned = new Set<ErrorCode>();
  private ray = new THREE.Raycaster();
  /** @internal Last motion frame; for tests and debugging only. */
  debugFrame: MotionFrame | null = null;
  /** @internal Name of the mounted mascot; for tests and debugging only. */
  mascotName = '';

  constructor(opts: EngineOptions) {
    this.loadGltf = opts.loadGltf ?? defaultLoad;
    this.motion = createMotion(opts.random ? { random: opts.random } : {});
    this.random = opts.random ?? Math.random;
    this.renderer = (opts.createRenderer ?? defaultRenderer)(opts.canvas);
    try {
      this.init();
    } catch (e) {
      // Don't leak a WebGL context per failed mount (browsers cap live contexts at ~16).
      try {
        this.renderer.dispose();
        this.renderer.forceContextLoss();
      } catch {
        /* already broken */
      }
      throw e;
    }
  }

  private init() {
    this.applyPixelRatio();
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x9a8578, 1.9));
    const key = new THREE.DirectionalLight(0xffffff, 3.3);
    key.position.set(3, 6, 5);
    const rim = new THREE.DirectionalLight(0xffffff, 1.1);
    rim.position.set(-4, 3, -4);
    this.scene.add(key, rim, this.root);
    this.root.add(this.hop);
    this.shadow.rotation.x = -Math.PI / 2;
    this.shadow.position.y = 0.005;
    this.root.add(this.shadow);
    for (const p of this.sparks) {
      p.mesh.visible = false;
      this.root.add(p.mesh);
    }
    this.hop.add(this.squash);
    this.squash.add(this.upper);
    this.upper.add(this.content);
    if (this.renderer instanceof THREE.WebGLRenderer) this.buildEnvironment(this.renderer);
    const p = placeholder();
    this.mount(p.geometry, p.contract);
    this.placeCamera(1);
  }

  get debugMaterials() {
    return this.materials ?? [];
  }

  get debugFace() {
    return this.face;
  }

  get debugBody() {
    return this.body;
  }

  get debugShadow() {
    return this.shadow;
  }

  get debugSparks() {
    return this.sparks.map((s) => s.mesh);
  }

  /** Resolves true when this call mounted something (the mascot or the failure placeholder), false if superseded. */
  async load(src: string): Promise<boolean> {
    const token = ++this.loadToken;
    const stale = () => this.disposed || token !== this.loadToken;
    try {
      const gltf = await this.loadGltf(src);
      if (stale()) return false;
      // Contract v1 (same rule as the validator): node "body" is a single-primitive mesh carrying extras.plushee.
      // GLTFLoader turns a multi-primitive node into a Group, which fails isMesh here.
      const body = gltf.scene.getObjectByName(BODY_NODE) as THREE.Mesh | undefined;
      if (!body?.isMesh) {
        this.warn('PLUSHEE_CONTRACT_MISMATCH', `no single-primitive mesh named "${BODY_NODE}"`);
        this.mountPlaceholder();
        return true;
      }
      const missing = REQUIRED_ATTRIBUTES.find((a) => !body.geometry?.getAttribute(THREE_ATTRIBUTE[a]));
      if (missing) {
        this.warn('PLUSHEE_CONTRACT_MISMATCH', `body is missing attribute ${missing}`);
        this.mountPlaceholder();
        return true;
      }
      const parsed = parseContract(body.userData?.[EXTRAS_KEY]);
      if (!parsed.ok) {
        this.warn('PLUSHEE_CONTRACT_MISMATCH', parsed.reason);
        this.mountPlaceholder();
        return true;
      }
      gltf.scene.updateMatrixWorld(true);
      // Anchors are in scene space, so bake the body node's world transform into the geometry.
      this.mount(body.geometry.clone().applyMatrix4(body.matrixWorld), parsed.contract);
      return true;
    } catch (e) {
      if (stale()) return false;
      this.warn('PLUSHEE_LOAD_FAILED', `${src}: ${(e as Error)?.message ?? String(e)}`);
      this.mountPlaceholder();
      return true;
    }
  }

  setState(s: MascotState) { this.state = s; }
  setMaterial(p: PresetName) { this.preset = p; this.applyMaterials(); }
  /** Palette-only changes recolour in place; preset changes (setMaterial) rebuild. */
  setPalette(p: Palette | null) {
    this.palette = p;
    if (!this.materials) return this.applyMaterials();
    this.applyColours();
  }
  /** Keep the current mascot and drop any pending load (e.g. src removed). */
  cancelLoad() { this.loadToken++; }
  setReducedMotion(r: boolean) { this.reduced = r; }
  /** Pointer in canvas NDC (x right, y up); values outside [-1,1] are fine. */
  setPointer(x: number, y: number, active: boolean) { this.pointer = { x, y, active }; this.pointerMoved = true; }
  poke() { this.motion.poke(); }
  /** Compile shaders ahead of the first reveal so the pop-in doesn't hitch. Never rejects. */
  async precompile(): Promise<void> {
    if (this.disposed || !this.renderer.compileAsync) return;
    try {
      await this.renderer.compileAsync(this.scene, this.camera);
    } catch {
      /* optional optimisation: first render compiles instead */
    }
  }
  /** First reveal: entrance squash (skipped under reduced motion). */
  enter() { this.motion.enter(this.reduced); }

  /** Is the mascot under the given canvas NDC point (default: the tracked pointer)? Never changes gaze. */
  hitTest(x?: number, y?: number): boolean {
    if (!this.body) return false;
    if (x === undefined || y === undefined) {
      if (!this.pointer.active) return false;
      ({ x, y } = this.pointer);
    }
    if (!Number.isFinite(x) || !Number.isFinite(y)) return false;
    this.root.updateMatrixWorld();
    this.ray.setFromCamera(new THREE.Vector2(x, y), this.camera);
    return this.ray.intersectObject(this.body, false).length > 0;
  }

  resize(w: number, h: number) {
    if (this.disposed || w <= 0 || h <= 0) return;
    this.applyPixelRatio(); // the window may have moved to a screen with another DPR
    this.renderer.setSize(w, h, false);
    this.placeCamera(w / h);
  }

  /** Also called from the constructor, so the camera is valid before the first non-zero resize. */
  private placeCamera(aspect: number) {
    this.camera.aspect = aspect;
    const tan = Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2));
    const d = Math.max(1.4 / tan, 1.3 / (tan * this.camera.aspect));
    this.camera.position.set(0, 1.4, d);
    this.camera.lookAt(0, 1.1, 0);
    this.camera.updateProjectionMatrix();
    this.camera.updateMatrixWorld();
  }

  tick(dt: number) {
    if (this.disposed || !this.face || !this.materials) return;
    const centre = new THREE.Vector3(0, 1.15, 0).project(this.camera);
    const gaze = this.pointer.active ? { x: this.pointer.x - centre.x, y: this.pointer.y - centre.y } : null;
    if (this.pointerMoved) { this.hovered = this.hitTest(); this.pointerMoved = false; } // raycast only when the pointer moved
    const f = this.motion.step({ dt, state: this.state, gazeTarget: gaze, hovered: this.hovered, reducedMotion: this.reduced });
    this.debugFrame = f;
    const s = f.squash;
    this.squash.scale.set(1 / Math.sqrt(s), s, 1 / Math.sqrt(s));
    this.hop.position.y = f.hop;
    this.shadow.scale.setScalar(1 / (1 + f.hop * 0.6));
    this.shadow.material.opacity = 1 / (1 + f.hop);
    if (f.burst) this.burst();
    const sdt = Number.isFinite(dt) ? Math.min(Math.max(dt, 0), 0.05) : 0;
    for (const p of this.sparks) {
      if (p.life <= 0) continue;
      p.life -= sdt * 1.2;
      p.v.y -= 6 * sdt;
      p.mesh.position.addScaledVector(p.v, sdt);
      p.mesh.scale.setScalar(Math.max(0, p.life));
      if (p.life <= 0) p.mesh.visible = false;
    }
    this.upper.rotation.set(f.pitch * 0.6, f.yaw, f.roll);
    this.materials[0].color.copy(this.baseA).lerp(TINT, f.error * 0.45);
    for (const e of this.face.eyes) {
      e.open.visible = !f.happy;
      e.arc.visible = f.happy;
      e.open.scale.y = f.eyeOpen * (1 - f.error * 0.3);
      e.pivot.rotation.z = -e.side * f.error * 0.35;
      e.group.position.x = e.base.x + f.yaw * 0.015 * (this.contract?.height ?? 2); // look-test eye shift (0.03 at height 2)
    }
    this.face.mouthSmile.visible = f.mouth !== 'o';
    this.face.mouthO.visible = f.mouth === 'o';
    this.face.mouthSmile.rotation.z = f.mouth === 'frown' ? 0 : Math.PI;
    const drop = -MOUTH_DROP * (this.contract?.eyes[0].radius ?? 0.15);
    this.face.mouthSmile.position.y = f.mouth === 'frown' ? drop : 0;
    this.face.mouthO.position.y = drop;
    for (const c of this.face.cheeks) c.scale.setScalar(f.happy ? 1.25 : 1);
    const h = this.contract?.height ?? 2;
    this.face.dots.forEach((d, i) => {
      d.scale.setScalar(f.dots);
      d.position.y = h * 1.15 + (f.dotBounce[i as 0 | 1 | 2] * h) / 2; // contract space
    });
    const t0 = performance.now();
    this.renderer.render(this.scene, this.camera);
    this.stats.frames++;
    this.stats.renderMs += (performance.now() - t0 - this.stats.renderMs) * 0.1;
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    this.unmount();
    this.shadow.geometry.dispose();
    this.shadow.material.dispose();
    this.sparkGeometry.dispose();
    this.scene.environment?.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
  }

  private mountPlaceholder() {
    const p = placeholder();
    this.mount(p.geometry, p.contract);
  }

  private mount(geometry: THREE.BufferGeometry, contract: MascotContract) {
    this.unmount();
    this.contract = contract;
    this.mascotName = contract.name;
    splitByRegion(geometry);
    this.faceOnB = faceOnRegionB(geometry, contract.eyes);
    const scale = 2 / contract.height;
    this.content.scale.setScalar(scale);
    this.content.position.set(-contract.pivot[0] * scale, -contract.pivot[1] * scale - 0.55, -contract.pivot[2] * scale);
    this.upper.position.y = 0.55;
    this.body = new THREE.Mesh(geometry);
    this.body.name = 'body';
    this.face = buildFace(contract);
    this.content.add(this.body, this.face.root);
    this.applyMaterials();
  }

  private unmount() {
    if (this.body) {
      this.body.geometry.dispose();
      this.content.remove(this.body);
      this.body = null;
    }
    if (this.face) {
      this.face.root.traverse((o) => (o as THREE.Mesh).geometry?.dispose());
      this.face.materials.forEach((m) => m.dispose());
      this.content.remove(this.face.root);
      this.face = null;
    }
    this.materials?.forEach((m) => m.dispose());
    this.materials = null;
  }

  private applyPixelRatio() {
    this.renderer.setPixelRatio(Math.min(globalThis.devicePixelRatio ?? 1, 2));
  }

  private applyMaterials() {
    if (!this.body || !this.contract) return;
    this.materials?.forEach((m) => m.dispose());
    this.materials = createPresetMaterials(this.preset, this.palette ?? this.contract.palette);
    this.body.material = this.materials;
    for (const p of this.sparks) p.mesh.material = this.materials[1];
    this.applyColours();
  }

  private applyColours() {
    if (!this.materials || !this.contract) return;
    recolorPresetMaterials(this.materials, this.palette ?? this.contract.palette);
    this.baseA.copy(this.materials[0].color);
    if (this.face) {
      const { ink, spark } = faceInk(this.palette ?? this.contract.palette, this.faceOnB);
      this.face.ink.color.set(ink);
      this.face.spark.color.set(spark);
    }
  }

  /** Success burst: 10 sparks in palette b (the motion core never bursts under reduced motion). */
  private burst() {
    for (const p of this.sparks) {
      const a = this.random() * Math.PI * 2;
      p.mesh.visible = true;
      p.life = 1;
      p.mesh.position.set(0, 1.4, 0);
      p.v.set(Math.cos(a) * (1.5 + this.random() * 1.5), 2.5 + this.random() * 2, Math.sin(a) * 0.8);
    }
  }

  private buildEnvironment(r: THREE.WebGLRenderer) {
    const pm = new THREE.PMREMGenerator(r);
    const env = new THREE.Scene();
    env.add(new THREE.Mesh(new THREE.BoxGeometry(20, 20, 20), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.45, 0.43, 0.42), side: THREE.BackSide })));
    for (const [x, y, z, s, k] of [[0, 9, 2, 8, 3], [-9, 3, 5, 4, 2.2], [9, 4, -3, 4, 1.6], [0, 2, 10, 6, 1.2]] as const) {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(s, s), new THREE.MeshBasicMaterial({ color: new THREE.Color(k, k, k), side: THREE.DoubleSide }));
      m.position.set(x, y, z);
      m.lookAt(0, 0, 0);
      env.add(m);
    }
    this.scene.environment = pm.fromScene(env, 0.04).texture;
    pm.dispose();
  }

  private warn(code: ErrorCode, detail: string) {
    if (this.warned.has(code)) return;
    this.warned.add(code);
    console.warn(`${code}: ${detail}`);
  }
}
