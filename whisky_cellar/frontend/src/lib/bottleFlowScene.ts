// The scroll-through: bottles on a dark wooden bar with light behind it. Only the bottles around the middle
// exist; the rest are built when they come near. Loaded by BottleFlow.svelte with a dynamic import.
import {
  AdditiveBlending, CanvasTexture, Color, Fog, Mesh, MeshBasicMaterial, MeshStandardMaterial, PlaneGeometry, RepeatWrapping, SpotLight,
  SRGBColorSpace, type Texture,
} from "three";
import { skinUrl, type BottleLook } from "./api";
import { paperLabel, photoLabel, skinTexture } from "./bottleLabel";
import type { LabelText } from "./labelText";
import { BottleMesh } from "./bottleMesh";
import { shadowTexture } from "./bottleScene";
import { Stage } from "./bottleStage";

export interface FlowBottle {
  look: BottleLook;
  frontUrl: string | null;
  text: LabelText;
  /** Level of the open bottle; null = sealed. */
  fraction: number | null;
}

/** Distance between neighbours, and how much further the middle one keeps them away. */
const GAP = 0.4;
const ROOM = 0.12;
const FORWARD = 0.42;
const LABEL_PIXELS = 384;
const KEPT_LABELS = 24;

function random(seed: number): () => number {
  return () => (seed = (seed * 16807) % 2147483647) / 2147483647;
}

/** Dark boards with grain, drawn once. */
function wood(): CanvasTexture {
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [1024, 256];
  const context = canvas.getContext("2d")!;
  context.fillStyle = "#4a2d1a";
  context.fillRect(0, 0, 1024, 256);
  const next = random(7);
  for (let i = 0; i < 420; i++) {
    const y = next() * 256;
    const wave = 2 + next() * 5;
    context.strokeStyle = next() < 0.6 ? `rgb(20 9 3 / ${0.06 + next() * 0.22})` : `rgb(176 116 66 / ${0.03 + next() * 0.1})`;
    context.lineWidth = 0.5 + next() * 2;
    context.beginPath();
    // Whole waves, so the pattern repeats without a seam.
    const turns = 1 + Math.floor(next() * 2);
    const shift = next() * 6;
    for (let x = 0; x <= 1024; x += 32) context.lineTo(x, y + Math.sin((x / 1024) * Math.PI * 2 * turns + shift) * wave);
    context.stroke();
  }
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.wrapS = texture.wrapT = RepeatWrapping;
  texture.anisotropy = 8;
  return texture;
}

function glowTexture(stops: [number, string][]): CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 256;
  const context = canvas.getContext("2d")!;
  const glow = context.createRadialGradient(128, 128, 0, 128, 128, 128);
  for (const [at, colour] of stops) glow.addColorStop(at, colour);
  context.fillStyle = glow;
  context.fillRect(0, 0, 256, 256);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  return texture;
}

interface Standing {
  item: FlowBottle;
  mesh: BottleMesh;
  shadow: Mesh<PlaneGeometry, MeshBasicMaterial>;
  pool: Mesh<PlaneGeometry, MeshBasicMaterial>;
  scale: number;
  labelled: boolean;
  /** Its own paper label; photos are shared and kept in `labels`. */
  paper: Texture | null;
}

export interface FlowOptions {
  onlost: () => void;
  /** The bottle in the middle changed. */
  onmiddle: (index: number) => void;
  still: boolean;
}

export class BottleFlowScene {
  private readonly stage: Stage;
  private items: FlowBottle[] = [];
  private readonly standing = new Map<number, Standing>();
  private readonly labels = new Map<string, Texture>();
  private readonly loading = new Set<string>();
  private readonly broken = new Set<string>();
  private readonly flat = new PlaneGeometry(1, 1);
  private readonly shadowMap = shadowTexture();
  private readonly poolMap = glowTexture([[0, "rgb(255 255 255 / 0.9)"], [0.4, "rgb(255 255 255 / 0.3)"], [1, "rgb(255 255 255 / 0)"]]);
  private readonly wood = wood();
  private readonly furniture: Mesh<PlaneGeometry, MeshBasicMaterial | MeshStandardMaterial>[] = [];
  private position = 0;
  private speed = 0;
  private goal = 0;
  private held = false;
  private middle = -1;
  private lean = 0;
  private leanSpeed = 0;
  private gone = false;

  constructor(host: HTMLElement, private readonly options: FlowOptions) {
    this.stage = new Stage(host, options.onlost);
    this.stage.scene.fog = new Fog("#120a05", 3.1, 5.4);
    this.furnish();
    this.stage.look({ middle: 0.44, height: 1.42, width: 0.95, eye: 0.88 });
    this.stage.onframe = (seconds) => this.move(seconds);
    // The distance follows the shape of the picture, and the fog follows the distance.
    this.stage.onresize = () => this.haze();
    this.haze();
  }

  setItems(items: FlowBottle[], middle: number): void {
    for (const index of [...this.standing.keys()]) this.remove(index);
    this.items = items;
    this.position = this.goal = this.within(middle);
    this.speed = 0;
    this.middle = -1;
    this.stage.invalidate();
  }

  get index(): number {
    return this.goal;
  }

  goTo(index: number): void {
    this.goal = this.within(Math.round(index));
    if (this.options.still) this.position = this.goal;
    this.stage.invalidate();
  }

  /** Follow the finger: `pixels` sideways. */
  dragBy(pixels: number): void {
    this.held = true;
    const before = this.position;
    const step = -pixels / (this.stage.metrics.unit * GAP);
    const beyond = this.position + step < 0 || this.position + step > this.items.length - 1;
    this.position = Math.max(-0.4, Math.min(this.items.length - 0.6, this.position + step * (beyond ? 0.3 : 1)));
    this.leanSpeed += (this.position - before) * 2.2;
    this.stage.invalidate();
  }

  /** Let go with a speed in pixels per second: a fast swipe carries on over several bottles. */
  letGo(speed: number): void {
    this.held = false;
    this.speed = -speed / (this.stage.metrics.unit * GAP);
    this.goTo(this.position + this.speed * 0.32);
  }

  /** Which bottle is at this x of the picture? */
  bottleAt(x: number): number | null {
    const at = (x - this.stage.width / 2) / this.stage.metrics.unit;
    let best: number | null = null;
    let near = GAP * 0.6;
    for (const [index, { mesh }] of this.standing) {
      const { x: across, z } = mesh.group.position;
      const seen = (across * this.stage.camera.position.z) / (this.stage.camera.position.z - z);
      const off = Math.abs(seen - at) - (index === this.goal ? 0.05 : 0);
      if (off < near) [best, near] = [index, off];
    }
    return best;
  }

  destroy(): void {
    if (this.gone) return;
    this.gone = true;
    for (const index of [...this.standing.keys()]) this.remove(index);
    for (const texture of this.labels.values()) texture.dispose();
    for (const { material } of this.furniture) {
      material.map?.dispose();
      material.dispose();
    }
    for (const texture of [this.shadowMap, this.poolMap, this.wood]) texture.dispose();
    this.flat.dispose();
    this.stage.dispose();
  }

  private within(index: number): number {
    return Math.max(0, Math.min(this.items.length - 1, index));
  }

  private haze(): void {
    const fog = this.stage.scene.fog as Fog;
    const { z } = this.stage.camera.position;
    [fog.near, fog.far] = [z - 0.1, z + 2.6];
  }

  private furnish(): void {
    const { scene } = this.stage;
    const place = (material: MeshBasicMaterial | MeshStandardMaterial, width: number, height: number, y: number, z: number) => {
      const mesh = new Mesh(this.flat, material);
      mesh.scale.set(width, height, 1);
      mesh.position.set(0, y, z);
      scene.add(mesh);
      this.furniture.push(mesh);
      return mesh;
    };
    // Light behind the bar, so the whiskies glow.
    place(new MeshBasicMaterial({ color: "#140b06", fog: false }), 24, 12, 0, -2.2);
    const glow = glowTexture([[0, "#a8622a"], [0.3, "#6d3a17"], [0.65, "#2c1609"], [1, "#140b06"]]);
    place(new MeshBasicMaterial({ map: glow, fog: false }), 6.5, 2.9, 0.62, -2.1);
    const boards = this.wood.clone();
    boards.repeat.set(6, 1);
    const bar = place(new MeshStandardMaterial({ map: boards, roughness: 0.42, envMapIntensity: 0.55 }), 12, 2.6, 0, -0.5);
    bar.rotation.x = -Math.PI / 2;
    const front = this.wood.clone();
    front.repeat.set(6, 0.12);
    place(new MeshStandardMaterial({ map: front, roughness: 0.5, envMapIntensity: 0.4, color: "#b39a86" }), 12, 0.5, -0.25, 0.8);

    const lamp = new SpotLight("#ffdcae", 26, 0, 0.42, 0.9, 1.6);
    lamp.position.set(0.5, 3.2, 2.6);
    lamp.target.position.set(0, 0.3, 0.3);
    scene.add(lamp, lamp.target);
    scene.environmentIntensity = 0.75;
  }

  /** How many bottles fit on one side of the middle. */
  private get reach(): number {
    const half = this.stage.width / 2 / this.stage.metrics.unit;
    return Math.min(7, Math.ceil((half * 1.25) / GAP));
  }

  private build(index: number): void {
    const item = this.items[index];
    const mesh = new BottleMesh(item.look, 40);
    const scale = Math.min(1, 0.42 / item.look.body_width);
    mesh.group.scale.setScalar(scale);
    const lying = (map: Texture, material: Partial<ConstructorParameters<typeof MeshBasicMaterial>[0]>, size: number) => {
      const plane = new Mesh(this.flat, new MeshBasicMaterial({ map, transparent: true, depthWrite: false, ...material }));
      plane.rotation.x = -Math.PI / 2;
      plane.scale.setScalar(size * scale);
      this.stage.scene.add(plane);
      return plane;
    };
    const { body_width } = item.look;
    const shadow = lying(this.shadowMap, { opacity: 0.95 }, body_width * 1.7);
    const pool = lying(this.poolMap, { color: new Color(item.look.liquid), blending: AdditiveBlending, opacity: 0.5 }, body_width * 2.6);
    this.stage.scene.add(mesh.group);
    this.standing.set(index, { item, mesh, shadow, pool, scale, labelled: false, paper: null });
  }

  private remove(index: number): void {
    const bottle = this.standing.get(index);
    if (!bottle) return;
    this.standing.delete(index);
    bottle.mesh.dispose();
    bottle.paper?.dispose();
    for (const plane of [bottle.shadow, bottle.pool]) {
      plane.removeFromParent();
      plane.material.dispose();
    }
  }

  /** Give a bottle its label: the photo once it is there, paper until then. */
  private label(bottle: Standing): void {
    const { item, mesh } = bottle;
    const { model } = item.look;
    if (model && !this.broken.has(model.skin)) {
      const skin = this.labels.get(model.skin);
      if (skin) {
        this.labels.delete(model.skin);
        this.labels.set(model.skin, skin);
        mesh.setSkin(skin);
        bottle.labelled = true;
        return;
      }
      if (!this.loading.has(model.skin) && this.loading.size < 2) void this.load(model.skin, () => skinTexture(skinUrl(model)));
    }
    const crop = item.look.front_crop;
    let key = item.frontUrl && crop ? JSON.stringify([item.frontUrl, crop, mesh.labelGoesOn]) : "";
    if (this.broken.has(key)) {
      key = "";
      bottle.paper?.dispose(); // the empty one from waiting
      bottle.paper = null;
    }
    const photo = this.labels.get(key);
    if (photo) {
      this.labels.delete(key); // the last used go to the end
      this.labels.set(key, photo);
      mesh.setLabel("front", photo);
      bottle.labelled = true;
      return;
    }
    if (!bottle.paper) {
      bottle.paper = paperLabel(item.look, mesh.labelAspect, key ? null : item.text, LABEL_PIXELS, !mesh.labelGoesOn);
      mesh.setLabel("front", bottle.paper);
    }
    if (model && !this.broken.has(model.skin)) return; // its picture is on the way
    if (!key) bottle.labelled = true;
    else if (!this.loading.has(key) && this.loading.size < 2) void this.load(key, () => photoLabel(item.frontUrl!, crop!, LABEL_PIXELS, mesh.labelGoesOn));
  }

  private async load(key: string, make: () => Promise<CanvasTexture>): Promise<void> {
    this.loading.add(key);
    try {
      const texture = await make();
      if (this.gone) return texture.dispose();
      this.labels.set(key, texture);
    } catch {
      this.broken.add(key); // no second try for this photo
    } finally {
      this.loading.delete(key);
      this.stage.invalidate();
    }
  }

  private forgetOldLabels(): void {
    if (this.labels.size <= KEPT_LABELS) return;
    const shown = new Set([...this.standing.values()].map(({ mesh }) => mesh.picture));
    for (const [key, texture] of this.labels) {
      if (this.labels.size <= KEPT_LABELS) break;
      if (shown.has(texture)) continue;
      this.labels.delete(key);
      texture.dispose();
    }
  }

  private move(seconds: number): boolean {
    if (!this.items.length) return false;
    const before = this.speed;
    if (!this.held) {
      // A spring without overshoot, softer over long ways.
      const way = this.goal - this.position;
      const pull = Math.abs(way) > 3 ? 5 : 8;
      this.speed += (way * pull * pull - this.speed * 2 * pull) * seconds;
      this.position += this.speed * seconds;
      if (Math.abs(way) < 0.0015 && Math.abs(this.speed) < 0.01) [this.position, this.speed] = [this.goal, 0];
      if (!this.options.still) this.leanSpeed += Math.max(-1.2, Math.min(1.2, (this.speed - before) * 0.16));
    }
    this.leanSpeed += (-this.lean * 150 - this.leanSpeed * 4) * seconds;
    this.lean = Math.max(-0.22, Math.min(0.22, this.lean + this.leanSpeed * seconds));
    const sloshing = Math.abs(this.lean) + Math.abs(this.leanSpeed) * 0.05 > 0.0015;
    if (!sloshing) this.lean = this.leanSpeed = 0;

    const middle = this.within(Math.round(this.position));
    if (middle !== this.middle) this.options.onmiddle((this.middle = middle));
    const busy = this.stock(middle);
    for (const [index, bottle] of this.standing) this.put(bottle, index - this.position);
    for (const mesh of this.furniture.slice(2)) mesh.material.map!.offset.x = (this.position * GAP) / 2;
    const moving = this.held ? sloshing : sloshing || this.position !== this.goal;
    return moving || busy;
  }

  /** Build and clear away around the middle, one bottle per picture so that a fast swipe stays smooth. Returns true while some are missing. */
  private stock(middle: number): boolean {
    const { reach } = this;
    for (const index of [...this.standing.keys()]) if (Math.abs(index - middle) > reach + 1) this.remove(index);
    const near = Array.from({ length: 2 * reach + 1 }, (_, i) => middle + (i % 2 ? (i + 1) / 2 : -i / 2));
    const missing = near.filter((index) => index >= 0 && index < this.items.length && !this.standing.has(index));
    // The first picture shows all of them at once.
    for (const index of this.standing.size ? missing.slice(0, 1) : missing) this.build(index);
    if (Math.abs(this.speed) < 12) {
      const plain = near.map((index) => this.standing.get(index)).filter((bottle) => bottle && !bottle.labelled);
      for (const bottle of plain) this.label(bottle!);
      this.forgetOldLabels();
    }
    return missing.length > 1;
  }

  private put(bottle: Standing, off: number): void {
    const far = Math.abs(off);
    const near = 1 - Math.min(1, far);
    const front = near * near * (3 - 2 * near);
    const side = Math.max(-1, Math.min(1, off));
    const { group } = bottle.mesh;
    group.position.set(off * GAP + side * ROOM, 0, FORWARD * front - 0.12 * Math.max(0, far - 1));
    // The middle one turns to face you.
    group.rotation.y = -side * (this.options.still ? 0.3 : 0.85);
    group.rotation.z = this.options.still ? 0 : Math.max(-0.05, Math.min(0.05, this.lean * 0.25));
    for (const plane of [bottle.shadow, bottle.pool]) plane.position.set(group.position.x, 0.002, group.position.z);
    bottle.pool.position.z += 0.1;
    bottle.pool.position.y = 0.003;
    bottle.pool.material.opacity = 0.16 + 0.3 * front;
    const { fraction } = bottle.item;
    bottle.mesh.setLevel(fraction ?? 1, fraction === null || far > 2.5 ? 0 : this.lean, fraction !== null);
  }
}
