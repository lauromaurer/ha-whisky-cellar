<script lang="ts">
  import type { BottleLook } from "./api";
  import BottleGrip from "./BottleGrip.svelte";
  import { inkOn, type LabelText } from "./labelText";
  import { ShownLevel, type OnLevel } from "./bottleLevel.svelte";
  import { GLASS_TOP, WALL, heightForFraction, outline, radiusAt, tidyLook } from "./bottleShape";

  /** The bottle as a flat drawing with the same shape, level and controls as Bottle3D: used where WebGL is missing. */
  let {
    look, frontUrl, backUrl, fraction, editable = false, onlevel, height = 320, text = null, step,
  }: {
    look: BottleLook;
    frontUrl: string | null;
    backUrl: string | null;
    fraction: number;
    editable?: boolean;
    onlevel?: OnLevel;
    height?: number;
    /** What an arrow key changes, as a share of the volume; 0.01 when not given. */
    step?: number;
    text?: LabelText | null;
  } = $props();

  const GLASS = {
    clear: ["#aebbb4", 0.16], green: ["#1f4a2a", 0.55], brown: ["#4a220c", 0.5], blue: ["#173f78", 0.5], black: ["#0b0b0d", 0.68],
  } as const;
  const id = $props.id();

  const level = new ShownLevel(() => fraction, () => onlevel);
  let back = $state(false);
  const shape = $derived(tidyLook(look));
  const unit = $derived(height / 1.08);
  const floor = $derived(height * (1 - 0.04 / 1.08));

  // Drawn in units of 1000 per bottle height, x = 0 in the middle, y down from the top.
  const X = 420;
  const up = (h: number): number => 1000 - h * 1000;
  function path(points: [number, number][]): string {
    const right = points.map(([r, h]) => `${(r * 1000).toFixed(1)} ${up(h).toFixed(1)}`);
    const left = [...points].reverse().map(([r, h]) => `${(-r * 1000).toFixed(1)} ${up(h).toFixed(1)}`);
    return `M${right.join("L")}L${left.join("L")}Z`;
  }
  const glass = $derived(path(outline(shape)));
  const inside = $derived(path(outline(shape).map(([r, h]) => [Math.max(0, r - WALL), Math.max(0.034, h)])));
  const surface = $derived(heightForFraction(shape, level.value));
  const surfaceRadius = $derived((radiusAt(shape, surface) - WALL) * 1000);
  const crop = $derived(back ? shape.back_crop : shape.front_crop);
  const photo = $derived(crop && (back ? backUrl : frontUrl));
  const label = $derived.by(() => {
    const share = shape.section === "square" ? Math.min(1, shape.label_wrap * 3.4) : Math.sin(Math.min(0.5, shape.label_wrap) * Math.PI);
    const wide = radiusAt(shape, (shape.label_bottom + shape.label_top) / 2) * 1000 * Math.min(1, share);
    return { x: -wide, y: up(shape.label_top), width: 2 * wide, height: (shape.label_top - shape.label_bottom) * 1000 };
  });
  const cap = $derived.by(() => {
    const wide = (shape.neck_width / 2 + 0.008) * 1000;
    const low = shape.cap === "cork" ? GLASS_TOP : Math.max(0.86, shape.neck_height + 0.45 * (GLASS_TOP - shape.neck_height));
    return { x: -wide, y: 0, width: 2 * wide, height: up(low) };
  });
</script>

<div class="drawing" style:height="{height}px">
  <svg viewBox="{-X} -40 {2 * X} 1080" aria-hidden="true">
    <defs>
      <clipPath id="{id}-inside"><path d={inside} /></clipPath>
      <linearGradient id="{id}-liquid">
        <stop offset="0" stop-color="#000" stop-opacity="0.45" /><stop offset="0.35" stop-color="#ffe2a8" stop-opacity="0.3" />
        <stop offset="0.6" stop-color="#ffe2a8" stop-opacity="0.12" /><stop offset="1" stop-color="#000" stop-opacity="0.5" />
      </linearGradient>
      <linearGradient id="{id}-shine">
        <stop offset="0" stop-color="#000" stop-opacity="0.3" /><stop offset="0.12" stop-color="#fff" stop-opacity="0.05" />
        <stop offset="0.17" stop-color="#fff" stop-opacity="0.5" /><stop offset="0.24" stop-color="#fff" stop-opacity="0.04" />
        <stop offset="0.85" stop-color="#fff" stop-opacity="0" /><stop offset="1" stop-color="#000" stop-opacity="0.35" />
      </linearGradient>
    </defs>
    <ellipse cx="0" cy="1000" rx={shape.body_width * 620} ry="16" fill="#000" opacity="0.25" />
    <path d={glass} fill={GLASS[shape.glass][0]} fill-opacity={GLASS[shape.glass][1]} />
    {#if level.value > 0.001}
      <g clip-path="url(#{id}-inside)">
        <rect x={-X} y={up(surface)} width={2 * X} height="1000" fill={shape.liquid} />
        <rect x={-shape.body_width * 500} y={up(surface)} width={shape.body_width * 1000} height="1000" fill="url(#{id}-liquid)" />
      </g>
      {#if shape.glass !== "clear"}<path d={glass} fill={GLASS[shape.glass][0]} fill-opacity={GLASS[shape.glass][1] * 0.7} />{/if}
      <ellipse cx="0" cy={up(surface)} rx={surfaceRadius} ry={surfaceRadius * 0.09} fill="#ffe0a6" opacity="0.8" />
    {/if}
    {#if !back || photo}
      <rect {...label} fill={shape.label_colour} />
      {#if photo && crop}
        <!-- The photo is stretched to a unit square, so its crop can be the view box. -->
        <svg {...label} viewBox="{crop.left} {crop.top} {crop.right - crop.left} {crop.bottom - crop.top}" preserveAspectRatio="none">
          <image href={photo} width="1" height="1" preserveAspectRatio="none" />
        </svg>
      {:else if text}
        <g fill={inkOn(shape.label_colour)} text-anchor="middle">
          <text y={label.y + label.height * 0.3} font-size="26" textLength={text.top.length > 14 ? label.width * 0.8 : undefined} lengthAdjust="spacingAndGlyphs">{text.top}</text>
          <text y={label.y + label.height * 0.6} font-size="36" font-family="Georgia, serif" font-weight="600" textLength={text.main.length > 11 ? label.width * 0.84 : undefined} lengthAdjust="spacingAndGlyphs">{text.main}</text>
        </g>
      {/if}
    {/if}
    <path d={glass} fill="url(#{id}-shine)" stroke="#8d9992" stroke-opacity="0.7" stroke-width="3" />
    <rect {...cap} rx="7" fill={shape.cap_colour} />
    <rect {...cap} rx="7" fill="url(#{id}-shine)" />
    {#if level.value < 0.999 && level.value > 0.001}
      <line x1={-surfaceRadius - 14} x2={surfaceRadius + 14} y1={up(surface)} y2={up(surface)} stroke="#ffd796" stroke-width="4" opacity="0.8" />
    {/if}
  </svg>
  <BottleGrip look={shape} {level} {unit} {floor} {editable} {step} onturn={() => {}} onturned={(pixels) => { if (Math.abs(pixels) > 30) back = !back; }} />
</div>

<style>
  .drawing { position: relative; width: 100%; overflow: hidden; }
  svg { display: block; width: 100%; height: 100%; }
</style>
