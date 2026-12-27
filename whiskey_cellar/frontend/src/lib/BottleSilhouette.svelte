<script lang="ts">
  // A small drawn bottle in the colour of its type, in the shape of the real one: filled up to its
  // level, without its cap when open, with a lock when it is to stay sealed. Decoration only: whoever
  // shows it also says it in words.
  import type { Bottle, WhiskeyBrief } from "./api";
  import { GLASS_TOP, heightForFraction, lookOf, outline } from "./bottleShape";

  type Shown = Pick<Bottle, "size_ml" | "level_ml" | "state" | "keep_sealed"> & Pick<WhiskeyBrief, "type" | "look">;
  let { bottle }: { bottle: Shown } = $props();

  const uid = $props.id();
  const H = 100;
  const look = $derived(lookOf(bottle));
  const W = $derived(look.body_width * H + 4);
  const x = (radius: number) => W / 2 + radius * H;
  const y = (height: number) => H - height * H;
  const path = $derived.by(() => {
    const points = outline(look);
    const right = points.map(([r, h]) => `${x(r).toFixed(1)},${y(h).toFixed(1)}`);
    const left = points.map(([r, h]) => `${x(-r).toFixed(1)},${y(h).toFixed(1)}`).reverse();
    return `M${[...right, ...left].join("L")}Z`;
  });
  const surface = $derived(bottle.level_ml > 0 ? y(heightForFraction(look, bottle.level_ml / bottle.size_ml)) : H);
  const neck = $derived(look.neck_width * H);
  const label = $derived({ y: y(look.label_top), height: (look.label_top - look.label_bottom) * H, width: look.body_width * H * 0.72 });
</script>

<svg viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMax meet" aria-hidden="true" style:--colour="var(--type-{bottle.type.replace('_', '-')})">
  <clipPath id="{uid}-glass"><path d={path} /></clipPath>
  <path class="glass" d={path} />
  <rect class="whisky" x="0" y={surface} width={W} height={H - surface} clip-path="url(#{uid}-glass)" />
  <path class="edge" d={path} />
  {#if bottle.state === "sealed"}
    <rect class="cap" x={W / 2 - neck / 2 - 1} y="0.5" width={neck + 2} height={H - GLASS_TOP * H + 6} rx="1.5" />
  {/if}
  <rect class="label" x={W / 2 - label.width / 2} y={label.y} width={label.width} height={label.height} rx="1.5" />
  {#if bottle.keep_sealed}
    <g class="lock" transform="translate({W / 2} {label.y + label.height / 2})">
      <path d="M-3.6 -1v-3a3.6 3.6 0 0 1 7.2 0v3" />
      <rect x="-5.5" y="-1.5" width="11" height="8.5" rx="1.5" />
    </g>
  {/if}
</svg>

<style>
  svg { display: block; width: 100%; height: 100%; }
  .glass { fill: color-mix(in oklab, var(--colour) 14%, var(--surface)); }
  .whisky { fill: var(--colour); }
  .edge { fill: none; stroke: color-mix(in oklab, var(--colour) 60%, var(--text)); stroke-width: 1.6; stroke-linejoin: round; }
  .cap { fill: color-mix(in oklab, var(--colour) 45%, var(--text)); }
  .label { fill: var(--surface); opacity: 0.72; }
  .lock path { fill: none; stroke: var(--text); stroke-width: 2; }
  .lock rect { fill: var(--text); }
</style>
