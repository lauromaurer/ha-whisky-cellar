// The 3D view of a single bottle. Loaded by Bottle3D.svelte with a dynamic import.
import { AmbientLight, CanvasTexture, DirectionalLight, Mesh, MeshBasicMaterial, PlaneGeometry } from "three";
import { skinUrl, type BottleLook, type Crop } from "./api";
import { paperLabel, photoLabel, skinTexture } from "./bottleLabel";
import type { LabelText } from "./labelText";
import { BottleMesh, type Side } from "./bottleMesh";
import { Stage } from "./bottleStage";

export interface BottleSceneOptions {
  onlost: () => void;
  /** Where the bottle stands in the picture, in pixels. */
  onmetrics: (metrics: { unit: number; floor: number }) => void;
  still: boolean;
}

/** A soft round shadow where a bottle touches the floor. */
export function shadowTexture(): CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 128;
  const context = canvas.getContext("2d")!;
  const dark = context.createRadialGradient(64, 64, 18, 64, 64, 64);
  dark.addColorStop(0, "rgb(0 0 0 / 0.75)");
  dark.addColorStop(0.45, "rgb(0 0 0 / 0.32)");
  dark.addColorStop(1, "rgb(0 0 0 / 0)");
  context.fillStyle = dark;
  context.fillRect(0, 0, 128, 128);
  return new CanvasTexture(canvas);
}

export class BottleScene {
  private readonly stage: Stage;
  private readonly shadow: Mesh<PlaneGeometry, MeshBasicMaterial>;
  private bottle: BottleMesh | null = null;
  private readonly textures: Partial<Record<Side, CanvasTexture>> = {};
  private readonly wanted: Partial<Record<Side, string>> = {};
  private skin: { name: string; texture: CanvasTexture } | null = null;
  private fraction = 1;
  private turn: number;
  private spin = 0;
  private lean = 0;
  private leanSpeed = 0;
  private held = false;
  private gone = false;

  constructor(host: HTMLElement, private readonly options: BottleSceneOptions) {
    this.stage = new Stage(host, options.onlost);
    this.turn = options.still ? 0 : -0.9;
    this.shadow = new Mesh(
      new PlaneGeometry(1, 1),
      new MeshBasicMaterial({ map: shadowTexture(), transparent: true, depthWrite: false, opacity: 0.6 }),
    );
    this.shadow.rotation.x = -Math.PI / 2;
    const lamp = new DirectionalLight("#fff6ea", 1.5);
    lamp.position.set(-0.6, 1.2, 3);
    this.stage.scene.add(this.shadow, lamp, new AmbientLight("#ffffff", 0.7));
    this.stage.onresize = () => options.onmetrics(this.stage.metrics);
    this.stage.onframe = (seconds) => this.move(seconds);
  }

  setLook(look: BottleLook): void {
    this.bottle?.dispose();
    this.bottle = new BottleMesh(look, 72);
    this.stage.scene.add(this.bottle.group);
    void this.dress(this.bottle);
    this.shadow.scale.setScalar(look.body_width * 1.55);
    this.stage.look({ middle: 0.475, height: 1.12, width: look.body_width + 0.12, eye: 0.78 });
    this.stage.invalidate();
  }

  /** Put on the product picture; if it cannot be loaded, the drawn bottle stays. */
  private async dress(bottle: BottleMesh): Promise<void> {
    const { model } = bottle.look;
    if (!model) return;
    if (this.skin?.name !== model.skin) {
      let texture: CanvasTexture;
      try {
        texture = await skinTexture(skinUrl(model));
      } catch {
        return;
      }
      if (this.gone || this.bottle !== bottle) return texture.dispose();
      this.skin?.texture.dispose();
      this.skin = { name: model.skin, texture };
    }
    bottle.setSkin(this.skin.texture);
    this.stage.invalidate();
  }

  /** The label of a side from its photo; without one the front gets a paper label. Call after setLook. */
  async setLabel(side: Side, url: string | null, crop: Crop | null, text: LabelText | null): Promise<void> {
    const bottle = this.bottle;
    if (!bottle) return;
    const paper = () => (side === "front" ? paperLabel(bottle.look, bottle.labelAspect, text, 768, !bottle.labelGoesOn) : null);
    // A new wish makes an older, slower photo worthless.
    const wish = JSON.stringify([url, crop, text, bottle.labelGoesOn]);
    const known = this.wanted[side] === wish && url && crop ? this.textures[side] : undefined;
    this.wanted[side] = wish;
    if (known) return this.put(side, known);
    if (!url || !crop) return this.put(side, paper());
    let texture: CanvasTexture | null;
    try {
      texture = await photoLabel(url, crop, 1024, bottle.labelGoesOn);
    } catch {
      texture = this.gone ? null : paper();
    }
    if (this.gone || this.wanted[side] !== wish) texture?.dispose();
    else this.put(side, texture);
  }

  /** Show this level now; a change makes the surface slosh a little. */
  setFraction(fraction: number): void {
    if (!this.options.still) this.leanSpeed += Math.max(-1.6, Math.min(1.6, (this.fraction - fraction) * 14));
    this.fraction = fraction;
    this.stage.invalidate();
  }

  /** Turn by hand: `pixels` sideways. */
  turnBy(pixels: number, speed: number): void {
    this.held = true;
    this.turn += pixels * 0.011;
    this.spin = speed * 0.011;
    this.stage.invalidate();
  }

  letGo(): void {
    this.held = false;
    if (this.options.still) this.spin = 0;
    this.stage.invalidate();
  }

  destroy(): void {
    if (this.gone) return;
    this.gone = true;
    this.bottle?.dispose();
    for (const texture of Object.values(this.textures)) texture.dispose();
    this.skin?.texture.dispose();
    this.shadow.material.map?.dispose();
    this.shadow.material.dispose();
    this.shadow.geometry.dispose();
    this.stage.dispose();
  }

  private put(side: Side, texture: CanvasTexture | null): void {
    const old = this.textures[side];
    this.bottle?.setLabel(side, texture);
    if (texture) this.textures[side] = texture;
    else delete this.textures[side];
    if (old && old !== texture) old.dispose();
    this.stage.invalidate();
  }

  private move(seconds: number): boolean {
    if (!this.bottle) return false;
    if (!this.held) {
      this.turn += this.spin * seconds;
      this.spin *= Math.exp(-3.2 * seconds);
      // Left alone it comes to rest with the front or the back label towards you.
      if (Math.abs(this.spin) < 1.2) {
        const rest = Math.round(this.turn / Math.PI) * Math.PI;
        this.turn += (rest - this.turn) * (this.options.still ? 1 : 1 - Math.exp(-4 * seconds));
        if (Math.abs(rest - this.turn) < 0.002) [this.turn, this.spin] = [rest, 0];
      }
    }
    this.leanSpeed += (-this.lean * 160 - this.leanSpeed * 3.4) * seconds;
    this.lean = Math.max(-0.3, Math.min(0.3, this.lean + this.leanSpeed * seconds));
    const sloshing = Math.abs(this.lean) + Math.abs(this.leanSpeed) * 0.05 > 0.0015;
    if (!sloshing) this.lean = this.leanSpeed = 0;
    // The surface tips across the picture, however the bottle is turned: small enough to follow its x axis.
    this.bottle.group.rotation.y = this.turn;
    this.bottle.setLevel(this.fraction, this.lean, this.fraction < 0.999);
    const resting = !this.held && this.turn === Math.round(this.turn / Math.PI) * Math.PI;
    return sloshing || !(resting || this.held);
  }
}
