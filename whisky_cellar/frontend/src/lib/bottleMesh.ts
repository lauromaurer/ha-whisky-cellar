// One bottle as three.js meshes, built from its BottleLook: glass, whisky, labels and cap.
import {
  BackSide, BufferAttribute, BufferGeometry, Color, DoubleSide, FrontSide, Group, Mesh, MeshBasicMaterial, MeshPhysicalMaterial,
  MeshStandardMaterial, NoColorSpace, ShaderMaterial, UniformsLib, UniformsUtils, type Material, type Texture,
} from "three";
import type { BottleLook } from "./api";
import { skinMaterial } from "./bottleSkin";
import { BASE, GLASS_TOP, WALL, cornerAt, crossSection, heightForFraction, outline, radiusAt } from "./bottleShape";

/** One ring of a surface: half width, height, corner share, and the slope of its outward direction. */
interface Ring {
  radius: number;
  height: number;
  corner: number;
  out: number;
  up: number;
}

function rings(profile: [number, number][], corner: (height: number) => number): Ring[] {
  return profile.map(([radius, height], i) => {
    const [r0, h0] = profile[Math.max(0, i - 1)];
    const [r1, h1] = profile[Math.min(profile.length - 1, i + 1)];
    const length = Math.hypot(h1 - h0, r1 - r0) || 1;
    return { radius, height, corner: corner(height), out: (h1 - h0) / length, up: (r0 - r1) / length };
  });
}

function grid(columns: number, rows: number): number[] {
  const index: number[] = [];
  for (let row = 0; row < rows - 1; row++) {
    for (let column = 0; column < columns; column++) {
      const a = row * (columns + 1) + column;
      const b = a + columns + 1;
      index.push(a, a + 1, b, b, a + 1, b + 1);
    }
  }
  return index;
}

/** A surface through the rings; `from`-`to` = the part around the bottle (0 = front centre, whole = -0.5 to 0.5). */
function surface(all: Ring[], columns: number, from = -0.5, to = 0.5): BufferGeometry {
  const position: number[] = [];
  const normal: number[] = [];
  const uv: number[] = [];
  // Photos show the label from the front, so the picture is laid on by width (x), not by length around the curve.
  const wide = (ring: Ring, at: number) => crossSection(1, ring.corner, (at + 1) % 1).x;
  for (const [row, ring] of all.entries()) {
    for (let column = 0; column <= columns; column++) {
      const at = from + ((to - from) * column) / columns;
      const p = crossSection(ring.radius, ring.corner, (at + 1) % 1);
      position.push(p.x, ring.height, p.z);
      normal.push(p.nx * ring.out, ring.up, p.nz * ring.out);
      const u = to - from < 0.5 ? 0.5 + wide(ring, at) / (2 * wide(ring, to)) : column / columns;
      uv.push(u, row / (all.length - 1));
    }
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new BufferAttribute(new Float32Array(position), 3));
  geometry.setAttribute("normal", new BufferAttribute(new Float32Array(normal), 3));
  geometry.setAttribute("uv", new BufferAttribute(new Float32Array(uv), 2));
  geometry.setIndex(grid(columns, all.length));
  return geometry;
}

const circle = () => 1;
/** A turned part (cap, cork): closed on top, given as its profile. */
const turned = (profile: [number, number][], columns: number) => surface(rings(profile, circle), columns);

const GLASS: Record<BottleLook["glass"], { colour: string; opacity: number; edge: number; seeThrough: number }> = {
  clear: { colour: "#aebbb4", opacity: 0.05, edge: 0.5, seeThrough: 0 },
  green: { colour: "#0d4a1d", opacity: 0.6, edge: 0.4, seeThrough: 0.4 },
  brown: { colour: "#5a2504", opacity: 0.6, edge: 0.4, seeThrough: 0.4 },
  blue: { colour: "#0d3a80", opacity: 0.55, edge: 0.4, seeThrough: 0.5 },
  black: { colour: "#0b0b0d", opacity: 0.8, edge: 0.2, seeThrough: 0.38 },
};

/** Glass without real refraction, cheap enough for phones: nearly invisible from the front, denser at the edges, and
 *  every reflection keeps its full strength. */
function glassMaterial(kind: BottleLook["glass"], inside: boolean): MeshPhysicalMaterial {
  const { colour, opacity, edge } = GLASS[kind];
  const material = new MeshPhysicalMaterial({
    color: colour, roughness: 0.06, metalness: 0, ior: 1.5, transparent: true, depthWrite: false,
    opacity: inside ? opacity * 0.7 : opacity, side: inside ? BackSide : FrontSide, envMapIntensity: inside ? 0.35 : 1.1,
  });
  material.onBeforeCompile = (shader) => {
    shader.uniforms.edge = { value: edge };
    shader.fragmentShader = shader.fragmentShader
      .replace("void main() {", "uniform float edge;\nvoid main() {")
      .replace(
        "#include <opaque_fragment>",
        `float facing = abs(dot(normal, normalize(vViewPosition)));
         float shine = dot(totalSpecular, vec3(0.34));
         diffuseColor.a = clamp(diffuseColor.a + edge * pow(1.0 - facing, 2.2) + shine, 0.0, 1.0);
         #include <opaque_fragment>`,
      );
  };
  return material;
}

/** Whisky with light behind it: glowing in the middle, deep at the edges where one looks through more of it. */
function liquidMaterial(colour: string, opacity: number): ShaderMaterial {
  return new ShaderMaterial({
    uniforms: UniformsUtils.merge([UniformsLib.fog, { colour: { value: new Color(colour) }, opacity: { value: opacity } }]),
    fog: true,
    transparent: opacity < 1,
    depthWrite: opacity === 1,
    vertexShader: `
      varying vec3 vNormalView; varying vec3 vToEye; varying float vHeight;
      #include <fog_pars_vertex>
      void main() {
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        vNormalView = normalMatrix * normal; vToEye = -mvPosition.xyz; vHeight = position.y;
        gl_Position = projectionMatrix * mvPosition;
        #include <fog_vertex>
      }`,
    fragmentShader: `
      uniform vec3 colour; uniform float opacity;
      varying vec3 vNormalView; varying vec3 vToEye; varying float vHeight;
      #include <fog_pars_fragment>
      void main() {
        vec3 n = normalize(vNormalView);
        float facing = clamp(dot(n, normalize(vToEye)), 0.0, 1.0);
        // The bottle works like a lens: a bright core, dark flanks, and light gathered above the thick base.
        float core = smoothstep(0.25, 1.0, facing);
        float gather = exp(-(vHeight - 0.034) * 16.0);
        vec3 deep = colour * colour * vec3(0.55, 0.42, 0.35);
        vec3 bright = colour * 1.12 + vec3(0.05, 0.025, 0.0);
        vec3 light = mix(deep, bright, core * (0.72 + 0.28 * smoothstep(0.6, -0.4, n.x)));
        light *= 0.82 + 0.4 * gather;
        gl_FragColor = vec4(light, opacity);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
        #include <fog_fragment>
      }`,
  });
}

/** A level mark: strong at the sides, faint in the middle so that the label stays readable. */
function markMaterial(colour: string, strength: number): ShaderMaterial {
  return new ShaderMaterial({
    uniforms: { colour: { value: new Color(colour) }, strength: { value: strength } },
    transparent: true,
    depthWrite: false,
    vertexShader: `
      varying float vFacing;
      void main() {
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        vFacing = dot(normalize(normalMatrix * normal), normalize(-mvPosition.xyz));
        gl_Position = projectionMatrix * mvPosition;
      }`,
    fragmentShader: `
      uniform vec3 colour; uniform float strength; varying float vFacing;
      void main() {
        gl_FragColor = vec4(colour, strength * mix(1.0, 0.3, smoothstep(0.45, 0.9, vFacing)));
        #include <colorspace_fragment>
      }`,
  });
}

const LIQUID_ROWS = 34;
/** Glass bends the light, so the whisky seems to reach almost to its outside. */
const SEEN_WALL = 0.0045;

/** The whisky: its geometry is moved in place, because the level changes with every finger movement. */
class Liquid {
  readonly body = new BufferGeometry();
  readonly top = new BufferGeometry();
  private readonly radii: number[] = [];
  private readonly step = (GLASS_TOP - BASE) / 240;

  constructor(private readonly look: BottleLook, private readonly columns: number) {
    for (let i = 0; i <= 240; i++) {
      const above = i * this.step;
      const heel = 0.014;
      const rounding = above < heel ? heel - Math.sqrt(heel ** 2 - (heel - above) ** 2) : 0;
      this.radii.push(radiusAt(look, BASE + above) - SEEN_WALL - rounding);
    }
    const points = (columns + 1) * LIQUID_ROWS;
    const attribute = (count: number) => new BufferAttribute(new Float32Array(count * 3), 3);
    this.body.setAttribute("position", attribute(points));
    this.body.setAttribute("normal", attribute(points));
    this.body.setIndex(grid(columns, LIQUID_ROWS));
    this.top.setAttribute("position", attribute(columns + 2));
    this.top.setIndex(Array.from({ length: columns }, (_, i) => [0, i + 1, i + 2]).flat());
  }

  private radius(height: number): number {
    const at = Math.min(239.999, Math.max(0, (height - BASE) / this.step));
    const i = Math.floor(at);
    return this.radii[i] + (this.radii[i + 1] - this.radii[i]) * (at - i);
  }

  /** `lean` tips the surface sideways (slosh), as a slope. */
  set(level: number, lean: number): void {
    const body = this.body.getAttribute("position") as BufferAttribute;
    const normal = this.body.getAttribute("normal") as BufferAttribute;
    const top = this.top.getAttribute("position") as BufferAttribute;
    const wide = this.radius(level);
    top.setXYZ(0, 0, level, 0);
    for (let column = 0; column <= this.columns; column++) {
      const around = column / this.columns;
      const rim = Math.min(GLASS_TOP - 0.01, Math.max(BASE + 0.001, level + lean * crossSection(wide, cornerAt(this.look, level), around).x));
      for (let row = 0; row < LIQUID_ROWS; row++) {
        // More rows near the floor, where the shape is rounded.
        const share = (row / (LIQUID_ROWS - 1)) ** 1.3;
        const height = BASE + (rim - BASE) * share;
        const radius = this.radius(height);
        const p = crossSection(radius, cornerAt(this.look, height), around);
        const slope = (this.radius(height - 0.004) - this.radius(height + 0.004)) / 0.008;
        const length = Math.hypot(1, slope);
        const at = row * (this.columns + 1) + column;
        body.setXYZ(at, p.x, height, p.z);
        normal.setXYZ(at, p.nx / length, slope / length, p.nz / length);
        if (row === LIQUID_ROWS - 1) top.setXYZ(column + 1, p.x, height, p.z);
      }
    }
    body.needsUpdate = normal.needsUpdate = top.needsUpdate = true;
  }

  dispose(): void {
    this.body.dispose();
    this.top.dispose();
  }
}

export type Side = "front" | "back";
/** How far a photo reaches around from the centre: further the camera did not see it. */
const PHOTO_REACH = 0.21;

export class BottleMesh {
  readonly group = new Group();
  private readonly liquid: Liquid;
  private readonly whisky: Group;
  /** The level mark: a dark band with a bright one on it, readable on any label and glass. */
  private readonly marks: Mesh<BufferGeometry, ShaderMaterial>[];
  private readonly labels: Partial<Record<Side, Mesh<BufferGeometry, MeshStandardMaterial>>> = {};
  private readonly owned = new Set<{ dispose(): void }>();
  private shown = [-1, 0, 0];
  /** The surface made from the product picture: far wall and near wall. */
  private readonly skins: Mesh<BufferGeometry, ShaderMaterial>[] = [];
  /** The picture from photos all around, instead of skins. */
  private around: Texture | null = null;

  /** `columns` = how finely round parts are cut. */
  constructor(readonly look: BottleLook, private readonly columns: number) {
    const shell = this.own(surface(rings(outline(look), (h) => cornerAt(look, h)), columns));
    const inside = this.add(shell, glassMaterial(look.glass, true), 1);
    inside.name = "inside";
    this.liquid = this.own(new Liquid(look, columns));
    this.whisky = new Group();
    this.group.add(this.whisky);
    const { seeThrough } = GLASS[look.glass];
    this.add(this.liquid.body, liquidMaterial(look.liquid, 1), 2, this.whisky);
    const surfaceColour = new Color(look.liquid).lerp(new Color("#ffe3b0"), 0.35);
    this.add(this.liquid.top, new MeshBasicMaterial({ color: surfaceColour, side: DoubleSide }), 3, this.whisky);
    this.add(shell, glassMaterial(look.glass, false), 5);
    // Dark glass hides the whisky, so it shines through a little more than it really would.
    if (seeThrough) this.add(this.liquid.body, liquidMaterial(look.liquid, seeThrough), 6, this.whisky);

    this.marks = ["#3a1c08", "#ffc870"].map((color, i) =>
      this.add(new BufferGeometry(), markMaterial(color, i ? 1 : 0.55), 7 + i),
    );
    // Photos from all around show the real cap and labels.
    if (look.model?.around) return;
    this.buildCap();
    this.buildPaper();
  }

  /** The level as a share of the volume. `line` marks it with a thin ring around glass and label. */
  setLevel(fraction: number, lean: number, line: boolean): void {
    if (this.shown[0] === fraction && this.shown[1] === lean && this.shown[2] === Number(line)) return;
    const moved = this.shown[0] !== fraction;
    this.shown = [fraction, lean, Number(line)];
    this.whisky.visible = fraction > 0.001;
    const marked = line && fraction > 0.001;
    for (const mark of this.marks) mark.visible = marked;
    const height = heightForFraction(this.look, fraction);
    if (this.whisky.visible) this.liquid.set(height, lean);
    for (const { material } of this.skins) {
      material.uniforms.level.value = fraction > 0.001 ? height : 0;
      material.uniforms.lean.value = lean;
    }
    if (!marked || !moved) return;
    for (const [i, mark] of this.marks.entries()) {
      const half = i ? 0.0016 : 0.0034;
      const ring = (h: number): [number, number] => [radiusAt(this.look, h) + 0.004 + i * 0.0008, h];
      mark.geometry.dispose();
      mark.geometry = surface(rings([ring(height - half), ring(height + half)], (h) => cornerAt(this.look, h)), this.columns);
    }
  }

  /** Width / height of the label as seen from the front. */
  get labelAspect(): number {
    const { label_bottom, label_top } = this.look;
    const reach = Math.min(PHOTO_REACH, this.look.label_wrap / 2);
    const middle = (label_bottom + label_top) / 2;
    return (2 * crossSection(radiusAt(this.look, middle), cornerAt(this.look, middle), reach).x) / (label_top - label_bottom);
  }

  /** The label goes further around the bottle than a photo can show. */
  get labelGoesOn(): boolean {
    return this.look.label_wrap / 2 > PHOTO_REACH + 0.005;
  }

  /** The picture on the front. */
  get picture(): Texture | null {
    return this.around ?? this.skins[1]?.material.uniforms.skin.value ?? this.labels.front?.material.map ?? null;
  }

  /** Put a picture on a side; null takes it off. The texture stays with whoever made it. */
  setLabel(side: Side, texture: Texture | null): void {
    if (this.look.model?.around) return;
    const old = this.labels[side];
    if (!texture) {
      if (old) old.visible = false;
      return;
    }
    if (old) {
      old.material.map = texture;
      old.visible = side === "back" || !this.skins.length;
      return;
    }
    const reach = Math.min(PHOTO_REACH, this.look.label_wrap / 2);
    const label = this.add(
      this.labelSurface(reach, 0.0028),
      new MeshStandardMaterial({ map: texture, roughness: 0.75, envMapIntensity: 0.9, transparent: true }),
      this.skins.length ? 5 : 4,
    );
    if (side === "back") label.rotation.y = Math.PI;
    this.labels[side] = label;
    if (side === "front" && this.skins.length) label.visible = false;
    else if (side === "back" || !this.labelGoesOn) this.addPaperBack(label);
  }

  /** Dress the bottle in its product picture (needs `look.model`). The texture stays with whoever made it. */
  setSkin(skin: Texture): void {
    if (this.skins.length || this.around || !this.look.model) return;
    if (this.look.model.around) return this.wrapAround(skin);
    const shell = this.own(surface(rings(outline(this.look), (h) => cornerAt(this.look, h)), this.columns));
    this.skins.push(this.add(shell, skinMaterial(this.look, skin, true), 1), this.add(shell, skinMaterial(this.look, skin, false), 4));
    const back = this.labels.back;
    if (back) back.renderOrder = 5;
    for (const part of this.group.children) {
      if (part !== this.whisky && part !== back && !this.skins.includes(part as never) && !this.marks.includes(part as never)) part.visible = false;
    }
    for (const part of this.whisky.children) part.visible = (part as Mesh).geometry === this.liquid.top;
    const [fraction, lean, line] = this.shown;
    this.shown = [-1, 0, 0];
    this.setLevel(fraction, lean, line === 1);
  }

  /** Labels and cap from photos all around, on the drawn glass. The file holds them and, beside, where they are. */
  private wrapAround(skin: Texture): void {
    this.around = skin;
    const half = (offset: number, colours: boolean): Texture => {
      const part = this.own(skin.clone());
      part.repeat.set(0.5, 1);
      part.offset.set(offset, 0);
      part.colorSpace = colours ? skin.colorSpace : NoColorSpace;
      part.needsUpdate = true;
      return part;
    };
    const [map, alphaMap] = [half(0, true), half(0.5, false)];
    const profile = outline(this.look).map(([radius, height]): [number, number] => [radius + 0.0028, height]);
    const shell = surface(rings(profile, circle), this.columns);
    this.add(shell, new MeshStandardMaterial({ map, alphaMap, alphaTest: 0.5, roughness: 0.65, envMapIntensity: 0.8 }), 0);
    // The unprinted side, seen through the empty bottle.
    this.add(
      shell,
      new MeshStandardMaterial({ color: this.look.label_colour, alphaMap, side: BackSide, transparent: true, opacity: 0.22, roughness: 1, depthWrite: false }),
      0,
    );
  }

  dispose(): void {
    this.group.removeFromParent();
    for (const mark of this.marks) mark.geometry.dispose();
    for (const thing of this.owned) thing.dispose();
  }

  private own<T extends { dispose(): void }>(thing: T): T {
    this.owned.add(thing);
    return thing;
  }

  private add<G extends BufferGeometry, M extends Material>(geometry: G, material: M, order: number, to = this.group): Mesh<G, M> {
    const mesh = new Mesh(this.own(geometry), this.own(material));
    mesh.renderOrder = order;
    to.add(mesh);
    return mesh;
  }

  private labelSurface(reach: number, off: number): BufferGeometry {
    const low = Math.max(0.02, this.look.label_bottom);
    const high = Math.min(GLASS_TOP - 0.02, this.look.label_top);
    const profile = Array.from({ length: 17 }, (_, i): [number, number] => {
      const height = low + ((high - low) * i) / 16;
      return [radiusAt(this.look, height) + off, height];
    });
    return surface(rings(profile, (h) => cornerAt(this.look, h)), Math.max(12, Math.round(this.columns * reach * 2)), -reach, reach);
  }

  /** The unprinted side of a label, seen through an empty bottle: faint, or its edge would look like the level. */
  private addPaperBack(label: Mesh): void {
    const paper = new MeshStandardMaterial({
      color: this.look.label_colour, roughness: 1, side: BackSide, transparent: true, opacity: 0.22, depthWrite: false,
    });
    const back = this.add(label.geometry, paper, 0);
    back.rotation.y = label.rotation.y;
  }

  /** Paper that reaches further around than the picture on it. */
  private buildPaper(): void {
    if (!this.labelGoesOn) return;
    const reach = Math.min(0.4999, this.look.label_wrap / 2);
    const paper = new MeshStandardMaterial({ color: this.look.label_colour, roughness: 0.8, envMapIntensity: 0.9 });
    this.addPaperBack(this.add(this.labelSurface(reach, 0.0018), paper, 0));
  }

  private buildCap(): void {
    const { cap, cap_colour, neck_height, neck_width } = this.look;
    const neck = neck_width / 2;
    const { columns } = this;
    const low = Math.max(0.86, neck_height + 0.45 * (GLASS_TOP - neck_height));
    if (cap === "cork") {
      const lip = glassMaterial(this.look.glass, false);
      const bulge = Array.from({ length: 9 }, (_, i): [number, number] => {
        const angle = (i / 8 - 0.5) * Math.PI;
        return [neck + 0.0065 * Math.cos(angle), 0.934 + 0.014 * Math.sin(angle)];
      });
      this.add(turned(bulge, columns), lip, 5);
      const cork = new MeshStandardMaterial({ color: "#c39a63", roughness: 0.95 });
      this.add(turned([[0, 0.895], [neck - WALL * 0.8, 0.895], [neck - WALL * 0.8, 0.952]], columns), cork, 0);
      const wide = neck + 0.009;
      const head = new MeshPhysicalMaterial({ color: cap_colour, roughness: 0.45, clearcoat: 0.4, clearcoatRoughness: 0.3 });
      this.add(turned([[0, 0.9505], [wide - 0.003, 0.9505], [wide, 0.954], [wide, 0.99], [wide - 0.003, 0.996], [wide - 0.008, 0.9985], [0, 1]], columns), head, 0);
    } else if (cap === "screw") {
      const metal = new MeshStandardMaterial({ color: cap_colour, roughness: 0.32, metalness: 0.75, envMapIntensity: 1.5 });
      const wide = neck + 0.006;
      const profile: [number, number][] = [[neck, low], [wide, low + 0.002], [wide, low + 0.012], [wide - 0.003, low + 0.015], [wide, low + 0.018], [wide, 0.95]];
      for (let h = 0.953; h < 0.985; h += 0.008) profile.push([wide - 0.002, h], [wide, h + 0.004]);
      profile.push([wide, 0.992], [wide - 0.003, 0.998], [wide - 0.008, 1], [0, 1]);
      this.add(turned(profile, columns), metal, 0);
    } else {
      const wax = new MeshPhysicalMaterial({ color: cap_colour, roughness: 0.38, clearcoat: 0.6, clearcoatRoughness: 0.25 });
      const wide = neck + 0.0055;
      const geometry = turned(
        [[neck, low], [wide, low + 0.004], [wide, low + 0.02], [wide - 0.0005, 0.92], [wide + 0.004, 0.935], [wide + 0.004, 0.96], [wide, 0.978], [wide - 0.01, 0.99], [neck * 0.5, 0.995], [0, 0.996]],
        96,
      );
      // The hand-dipped edge runs down in drips.
      const position = geometry.getAttribute("position") as BufferAttribute;
      for (let i = 0; i < position.count; i++) {
        const height = position.getY(i);
        if (height > low + 0.021) continue;
        const around = Math.atan2(position.getX(i), position.getZ(i));
        const drip = (0.5 + 0.5 * Math.sin(around * 3 + 0.6)) ** 2 * 0.022 + (0.5 + 0.5 * Math.sin(around * 5 + 2)) ** 3 * 0.014;
        const radius = radiusAt(this.look, height - drip) + (height > low + 0.001 ? 0.0055 : 0.0004);
        position.setXYZ(i, Math.sin(around) * radius, height - drip, Math.cos(around) * radius);
      }
      this.add(geometry, wax, 0);
    }
  }
}
