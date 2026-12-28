// The shape of a bottle and how high a volume of whisky stands in it. Pure functions, shared by the
// 3D bottle, its drawing and the level slider. Lengths are fractions of the bottle height.
import type { BottleLook, WhiskyType } from "./api";

/** Top of the glass; the cap ends at 1. */
export const GLASS_TOP = 0.95;
/** Thickness of the glass: walls and the heavy base. */
export const WALL = 0.011;
export const BASE = 0.034;
/** Corner radius of a square body as a share of its half width. 1 = a circle. */
const SQUARE_CORNER = 0.36;

const SINGLE_MALT: BottleLook = {
  section: "round", body_width: 0.29, shoulder_height: 0.62, neck_height: 0.74, neck_width: 0.105, shoulder_round: 0.85,
  glass: "clear", liquid: "#c8791e", cap: "cork", cap_colour: "#2a1c14",
  label_bottom: 0.14, label_top: 0.5, label_wrap: 0.42, label_colour: "#efe6d2",
  front_crop: null, back_crop: null, model: null,
};

/** The usual bottle of each type, until the AI or the user describes the real one. */
export const DEFAULT_LOOKS: Record<WhiskyType, BottleLook> = {
  single_malt: SINGLE_MALT,
  blended_malt: { ...SINGLE_MALT, body_width: 0.32, shoulder_height: 0.56, neck_height: 0.7, liquid: "#c98a2e", cap_colour: "#5a3a22", label_colour: "#e6dcc4", label_top: 0.46 },
  blend: { ...SINGLE_MALT, section: "square", body_width: 0.27, shoulder_height: 0.66, neck_height: 0.76, shoulder_round: 0.6, liquid: "#cf8a2a", cap: "screw", cap_colour: "#8c2f22", label_colour: "#f3ecdc", label_wrap: 0.24, label_top: 0.54 },
  bourbon: { ...SINGLE_MALT, body_width: 0.36, shoulder_height: 0.52, neck_height: 0.7, shoulder_round: 0.95, liquid: "#a9501a", cap: "wax", cap_colour: "#8a1f1a", label_colour: "#ead9b8", label_top: 0.42 },
  rye: { ...SINGLE_MALT, body_width: 0.31, shoulder_height: 0.6, neck_height: 0.72, shoulder_round: 0.4, liquid: "#b8601f", cap_colour: "#1f1a18", label_colour: "#d9c9a6" },
  other: { ...SINGLE_MALT, shoulder_height: 0.6, neck_height: 0.75, shoulder_round: 0.5, liquid: "#cc8f3a", cap: "screw", cap_colour: "#3a3a3c", label_colour: "#eeeae0" },
};

export function lookOf(whisky: { type: WhiskyType; look: BottleLook | null }): BottleLook {
  return tidyLook(whisky.look ?? DEFAULT_LOOKS[whisky.type] ?? SINGLE_MALT);
}

const clamp = (value: number, low: number, high: number): number => Math.min(high, Math.max(low, value));

/** Every number within its range and the parts in the right order, so any look can be drawn. */
export function tidyLook(look: BottleLook): BottleLook {
  const body_width = clamp(look.body_width, 0.2, 0.7);
  const shoulder_height = clamp(look.shoulder_height, 0.35, 0.85);
  const label_bottom = clamp(look.label_bottom, 0.03, 0.8);
  return {
    ...look,
    body_width,
    shoulder_height,
    neck_height: clamp(look.neck_height, shoulder_height + 0.03, 0.92),
    neck_width: clamp(look.neck_width, 0.08, Math.min(0.3, body_width * 0.9)),
    shoulder_round: clamp(look.shoulder_round, 0, 1),
    label_bottom,
    label_top: clamp(look.label_top, label_bottom + 0.05, 0.9),
    label_wrap: clamp(look.label_wrap, 0.2, 1),
  };
}

const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;

/** The outside of the glass from the floor to the rim, as [radius, height]. Radius = half the width. */
export function outline(look: BottleLook): [number, number][] {
  if (look.model) return look.model.outline.map((radius, i, all) => [radius, i / (all.length - 1)]);
  const { shoulder_height: low, neck_height: high, shoulder_round: round } = look;
  const [body, neck] = [look.body_width / 2, look.neck_width / 2];
  const points: [number, number][] = [];
  const heel = 0.018;
  for (let i = 0; i <= 6; i++) {
    const angle = (i / 6) * (Math.PI / 2);
    points.push([body - heel + heel * Math.sin(angle), heel - heel * Math.cos(angle)]);
  }
  for (let i = 1; i <= 8; i++) points.push([body, lerp(heel, low, i / 8)]);
  // A Bezier curve from the body into the neck: its two handles go from a straight slope to a full round shoulder.
  const up = high - low;
  const handles = [
    [lerp(lerp(body, neck, 1 / 3), body, round), low + up * lerp(1 / 3, 0.72, round)],
    [lerp(lerp(body, neck, 2 / 3), lerp(neck, body, 0.12), round), low + up * lerp(2 / 3, 0.8, round)],
  ];
  for (let i = 1; i <= 24; i++) {
    const t = i / 24;
    const [a, b, c, d] = [(1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3];
    points.push([
      a * body + b * handles[0][0] + c * handles[1][0] + d * neck,
      a * low + b * handles[0][1] + c * handles[1][1] + d * high,
    ]);
  }
  for (let i = 1; i <= 4; i++) points.push([neck, lerp(high, GLASS_TOP, i / 4)]);
  return points;
}

function radiusIn(points: [number, number][], height: number): number {
  let i = 1;
  while (i < points.length - 1 && points[i][1] < height) i++;
  const [[r0, h0], [r1, h1]] = [points[i - 1], points[i]];
  return h1 === h0 ? r1 : lerp(r0, r1, clamp((height - h0) / (h1 - h0), 0, 1));
}

/** Half the outer width at a height. */
export function radiusAt(look: BottleLook, height: number): number {
  return radiusIn(outline(look), height);
}

/** Corner radius of the cross-section at a height, as a share of the half width: a square body turns round towards the neck. */
export function cornerAt(look: BottleLook, height: number): number {
  if (look.section === "round") return 1;
  const t = clamp((height - look.shoulder_height) / (look.neck_height - look.shoulder_height), 0, 1);
  return lerp(SQUARE_CORNER, 1, t);
}

export interface SectionPoint {
  x: number;
  z: number;
  /** Outward direction. */
  nx: number;
  nz: number;
}

/** A point on the cross-section; `around` 0-1 goes once around by length: 0 = front centre (+z), 0.25 = right (+x). */
export function crossSection(radius: number, corner: number, around: number): SectionPoint {
  const turn = (around % 1) * 4;
  const quarter = Math.floor(turn);
  const arc = corner * (Math.PI / 2);
  const flat = 1 - corner;
  const along = (turn - quarter) * (2 * flat + arc); // front centre -> corner -> right centre
  let [x, z, nx, nz] = [along, 1, 0, 1];
  if (along > flat + arc) [x, z, nx, nz] = [1, 2 * flat + arc - along, 1, 0];
  else if (along > flat) {
    const angle = (along - flat) / corner;
    [nx, nz] = [Math.sin(angle), Math.cos(angle)];
    [x, z] = [flat + corner * nx, flat + corner * nz];
  }
  for (let i = 0; i < quarter; i++) [x, z, nx, nz] = [z, -x, nz, -nx];
  return { x: x * radius, z: z * radius, nx, nz };
}

/** Height of the whisky in a full bottle: a little into the neck. */
export function fullHeight(look: BottleLook): number {
  if (look.model) return look.model.fill;
  return lerp(look.neck_height, GLASS_TOP, 0.3);
}

const SLICES = 400;

interface Scale {
  low: number;
  step: number;
  /** Share of the volume below each slice, 0 to 1. */
  below: number[];
}

function measure(look: BottleLook): Scale {
  const points = outline(look);
  const low = BASE;
  const step = (fullHeight(look) - low) / SLICES;
  const below = [0];
  for (let i = 0; i < SLICES; i++) {
    const height = low + (i + 0.5) * step;
    const radius = radiusIn(points, height) - WALL;
    const corner = cornerAt(look, height);
    below.push(below[i] + radius * radius * (4 - (4 - Math.PI) * corner * corner));
  }
  return { low, step, below: below.map((sum) => sum / below[SLICES]) };
}

// Dragging and pouring ask for the same bottle again and again.
const scales = new Map<string, Scale>();
function scaleOf(look: BottleLook): Scale {
  const key = [look.section, look.body_width, look.shoulder_height, look.neck_height, look.neck_width, look.shoulder_round, look.model?.fill, look.model?.outline].join();
  let scale = scales.get(key);
  if (!scale) {
    if (scales.size > 100) scales.clear();
    scales.set(key, (scale = measure(look)));
  }
  return scale;
}

/** How high the whisky stands when this share (0-1) of its volume is left. */
export function heightForFraction(look: BottleLook, fraction: number): number {
  const { low, step, below } = scaleOf(look);
  const f = clamp(fraction, 0, 1);
  let [a, b] = [0, SLICES];
  while (b - a > 1) {
    const middle = (a + b) >> 1;
    if (below[middle] <= f) a = middle;
    else b = middle;
  }
  return low + (a + (f - below[a]) / (below[b] - below[a])) * step;
}

/** The share of the volume (0-1) that is left when the whisky stands this high. */
export function fractionForHeight(look: BottleLook, height: number): number {
  const { low, step, below } = scaleOf(look);
  const at = clamp((height - low) / step, 0, SLICES);
  const i = Math.min(SLICES - 1, Math.floor(at));
  return lerp(below[i], below[i + 1], at - i);
}

const KEYS: Record<string, "up" | "down" | "pageUp" | "pageDown" | "empty" | "full"> = {
  ArrowUp: "up", ArrowRight: "up", ArrowDown: "down", ArrowLeft: "down", PageUp: "pageUp", PageDown: "pageDown", Home: "empty", End: "full",
};

/** The level after a key press on the level slider, null = not a key for it. `step` = the smallest change worth saving, at least 1 %. */
export function levelForKey(level: number, key: string, step = 0.01): number | null {
  const move = KEYS[key];
  if (!move) return null;
  if (move === "empty" || move === "full") return Number(move === "full");
  const small = Math.max(0.01, step);
  const way = move.startsWith("page") ? Math.max(0.1, small) : small;
  const next = level + (move === "up" || move === "pageUp" ? way : -way);
  return clamp(Math.round(next / small) * small, 0, 1);
}
