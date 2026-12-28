// Label pictures for the 3D bottles: cut out of the photo and shrunk, or a plain paper label.
import { CanvasTexture, SRGBColorSpace } from "three";
import type { BottleLook, Crop } from "./api";
import { inkOn, type LabelText } from "./labelText";

function toTexture(canvas: HTMLCanvasElement): CanvasTexture {
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}

function canvasOf(width: number, height: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(width));
  canvas.height = Math.max(1, Math.round(height));
  return [canvas, canvas.getContext("2d")!];
}

/** The surface made from a product picture, see bottleSkin.ts. */
export async function skinTexture(url: string): Promise<CanvasTexture> {
  const image = new Image();
  image.decoding = "async";
  image.src = url;
  await image.decode();
  const [canvas, context] = canvasOf(image.naturalWidth, image.naturalHeight);
  context.drawImage(image, 0, 0);
  const texture = toTexture(canvas);
  texture.anisotropy = 8;
  return texture;
}

/** The cropped photo, at most `size` pixels on its long side. `fade` = soft left and right edges, for labels that go on around the bottle. */
export async function photoLabel(url: string, crop: Crop, size: number, fade: boolean): Promise<CanvasTexture> {
  const image = new Image();
  image.decoding = "async";
  image.src = url;
  await image.decode();
  const [width, height] = [(crop.right - crop.left) * image.naturalWidth, (crop.bottom - crop.top) * image.naturalHeight];
  const scale = Math.min(1, size / Math.max(width, height));
  const [canvas, context] = canvasOf(width * scale, height * scale);
  context.imageSmoothingQuality = "high";
  context.drawImage(image, crop.left * image.naturalWidth, crop.top * image.naturalHeight, width, height, 0, 0, canvas.width, canvas.height);
  if (fade) {
    const edge = context.createLinearGradient(0, 0, canvas.width, 0);
    edge.addColorStop(0, "transparent");
    edge.addColorStop(0.08, "#000");
    edge.addColorStop(0.92, "#000");
    edge.addColorStop(1, "transparent");
    context.globalCompositeOperation = "destination-in";
    context.fillStyle = edge;
    context.fillRect(0, 0, canvas.width, canvas.height);
  }
  return toTexture(canvas);
}

/** Break a text into at most three lines that fit; the last one is cut with "…". */
function wrap(context: CanvasRenderingContext2D, text: string, width: number): string[] {
  const lines: string[] = [];
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const longer = lines.length ? `${lines.at(-1)} ${word}` : word;
    if (lines.length && context.measureText(longer).width <= width) lines[lines.length - 1] = longer;
    else lines.push(word);
  }
  if (lines.length > 3) lines.splice(2, lines.length, `${lines[2]} …`);
  return lines;
}

/** A plain paper label with a thin frame, with the name when there is one. `aspect` = width / height. */
export function paperLabel(look: BottleLook, aspect: number, text: LabelText | null, size: number, frame: boolean): CanvasTexture {
  const [canvas, context] = canvasOf(aspect > 1 ? size : size * aspect, aspect > 1 ? size / aspect : size);
  const { width, height } = canvas;
  const ink = inkOn(look.label_colour);
  context.fillStyle = look.label_colour;
  context.fillRect(0, 0, width, height);
  const unit = Math.min(width, height);
  context.strokeStyle = context.fillStyle = ink;
  context.globalAlpha = 0.55;
  if (frame) {
    context.lineWidth = unit * 0.012;
    context.strokeRect(unit * 0.05, unit * 0.05, width - unit * 0.1, height - unit * 0.1);
    context.lineWidth = unit * 0.005;
    context.strokeRect(unit * 0.075, unit * 0.075, width - unit * 0.15, height - unit * 0.15);
  }
  context.globalAlpha = 1;
  context.textAlign = "center";
  context.textBaseline = "middle";
  const room = width * 0.78;
  if (text) {
    context.font = `600 ${unit * 0.085}px system-ui, sans-serif`;
    context.fillText(text.top.toUpperCase(), width / 2, height * 0.24, room);
    context.font = `600 ${unit * 0.15}px Georgia, "Times New Roman", serif`;
    const lines = wrap(context, text.main, room);
    lines.forEach((line, i) => context.fillText(line, width / 2, height * 0.52 + (i - (lines.length - 1) / 2) * unit * 0.17, room));
  }
  context.globalAlpha = 0.55;
  const rule = (y: number) => context.fillRect(width * 0.32, height * y, width * 0.36, Math.max(1, unit * 0.008));
  rule(text ? 0.31 : 0.42);
  rule(text ? 0.8 : 0.58);
  return toTexture(canvas);
}
