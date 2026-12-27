// What every 3D view of bottles shares: one renderer that draws only when something changed and rests
// while hidden or off-screen, a studio to reflect in the glass (made here, nothing is downloaded), and a camera
// that keeps bottles upright. Only ever loaded by dynamic import, because three.js is large.
import {
  BackSide, Color, Mesh, MeshBasicMaterial, NeutralToneMapping, PerspectiveCamera, PlaneGeometry, PMREMGenerator, Scene, SphereGeometry,
  SRGBColorSpace, WebGLRenderer, type Texture,
} from "three";

const FOV = 24;

export interface View {
  /** The height shown in the middle of the picture, and how many units of height and width must fit. */
  middle: number;
  height: number;
  width: number;
  /** Height of the camera; it always looks straight ahead. */
  eye: number;
}

/** Dark room with light panels: tall ones left and right give a bottle its long highlights. */
function studio(renderer: WebGLRenderer): Texture {
  const room = new Scene();
  const add = (mesh: Mesh<PlaneGeometry | SphereGeometry, MeshBasicMaterial>) => (room.add(mesh), mesh);
  const light = (power: number, tint: string) => new MeshBasicMaterial({ color: new Color(tint).multiplyScalar(power) });
  const walls = light(0.32, "#cfc4b8");
  walls.side = BackSide;
  add(new Mesh(new SphereGeometry(10, 24, 12), walls));
  const panel = (width: number, height: number, x: number, y: number, z: number, power: number, tint = "#fff4e6") => {
    const mesh = add(new Mesh(new PlaneGeometry(width, height), light(power, tint)));
    mesh.position.set(x, y, z);
    mesh.lookAt(0, 0, 0);
  };
  panel(1.6, 9, -5.5, 1, 4, 9);
  panel(0.7, 8, 6, 1, 2.5, 7, "#ffe9d0");
  panel(6, 3, 0, 7, 2, 4);
  panel(5, 5, 0, 1, -7, 1.1);
  const generator = new PMREMGenerator(renderer);
  const map = generator.fromScene(room, 0.015).texture;
  generator.dispose();
  room.traverse((part) => {
    if (part instanceof Mesh) {
      part.geometry.dispose();
      part.material.dispose();
    }
  });
  return map;
}

export class Stage {
  readonly scene = new Scene();
  readonly camera = new PerspectiveCamera(FOV, 1, 0.5, 20);
  readonly renderer: WebGLRenderer;
  width = 1;
  height = 1;
  /** Called before each picture; returns true while something still moves. */
  onframe: (seconds: number) => boolean = () => false;
  onresize: () => void = () => {};
  private view: View = { middle: 0.5, height: 1.1, width: 0.5, eye: 0.7 };
  private frame = 0;
  private last = 0;
  private onScreen = true;
  private readonly watchers: { disconnect(): void }[] = [];
  private readonly wake = () => this.invalidate();
  private readonly lost: (event: Event) => void;

  /** Throws when the device has no WebGL. `onlost` = the browser took the context away. */
  constructor(private readonly host: HTMLElement, onlost: () => void) {
    this.renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
    this.renderer.debug.checkShaderErrors = import.meta.env.DEV; // waiting for the check makes pictures late
    this.renderer.outputColorSpace = SRGBColorSpace;
    this.renderer.toneMapping = NeutralToneMapping;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.scene.environment = studio(this.renderer);
    const canvas = this.renderer.domElement;
    canvas.style.cssText = "display:block;position:absolute;inset:0;width:100%;height:100%";
    canvas.setAttribute("aria-hidden", "true");
    this.lost = (event) => {
      event.preventDefault();
      onlost();
    };
    canvas.addEventListener("webglcontextlost", this.lost);
    host.prepend(canvas);

    const size = new ResizeObserver(() => this.resize());
    size.observe(host);
    const sight = new IntersectionObserver(([entry]) => {
      this.onScreen = entry.isIntersecting;
      this.invalidate();
    });
    sight.observe(host);
    this.watchers.push(size, sight);
    document.addEventListener("visibilitychange", this.wake);
    this.resize();
  }

  look(view: View): void {
    this.view = view;
    this.aim();
  }

  /** Ask for a new picture. Does nothing while nobody can see it. */
  invalidate(): void {
    if (this.frame || !this.onScreen || document.hidden) return;
    this.frame = requestAnimationFrame((now) => this.draw(now));
  }

  /** Pixels per unit of height at the distance of the bottle (z = 0), and where the floor is. */
  get metrics(): { unit: number; floor: number } {
    const unit = this.height / this.shownHeight();
    return { unit, floor: this.height / 2 + this.view.middle * unit };
  }

  dispose(): void {
    cancelAnimationFrame(this.frame);
    this.frame = -1; // no more pictures
    for (const watcher of this.watchers) watcher.disconnect();
    document.removeEventListener("visibilitychange", this.wake);
    this.renderer.domElement.removeEventListener("webglcontextlost", this.lost);
    this.scene.environment?.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss(); // browsers allow only a few contexts: give it back now
    this.renderer.domElement.remove();
  }

  private draw(now: number): void {
    this.frame = 0;
    // After a pause the clock starts again, so nothing jumps.
    const seconds = this.last ? Math.min((now - this.last) / 1000, 0.05) : 1 / 60;
    const moving = this.onframe(seconds);
    this.renderer.render(this.scene, this.camera);
    this.last = moving ? now : 0;
    if (moving) this.invalidate();
  }

  private resize(): void {
    const { clientWidth, clientHeight } = this.host;
    if (!clientWidth || !clientHeight) return;
    this.width = clientWidth;
    this.height = clientHeight;
    this.renderer.setSize(clientWidth, clientHeight, false);
    this.aim();
  }

  private shownHeight(): number {
    return Math.max(this.view.height, (this.view.width * this.height) / this.width);
  }

  private aim(): void {
    const { middle, eye } = this.view;
    const distance = this.shownHeight() / 2 / Math.tan((FOV / 2) * (Math.PI / 180));
    this.camera.aspect = this.width / this.height;
    this.camera.position.set(this.camera.position.x, eye, distance);
    this.camera.near = Math.max(0.1, distance - 2);
    this.camera.far = distance + 6;
    this.camera.updateProjectionMatrix();
    // Shift the lens instead of tilting the camera: verticals stay vertical and heights map evenly to pixels.
    const matrix = this.camera.projectionMatrix;
    matrix.elements[9] = (matrix.elements[5] * (middle - eye)) / distance;
    this.camera.projectionMatrixInverse.copy(matrix).invert();
    this.onresize();
    this.invalidate();
  }
}
