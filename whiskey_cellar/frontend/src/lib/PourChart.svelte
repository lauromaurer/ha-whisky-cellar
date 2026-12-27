<script lang="ts">
  // Statistics tab: what was poured in each of the last months, one bar per month.
  import { i18n, t } from "./i18n.svelte";
  import type { MonthPoint } from "./stats";
  import { formatMl } from "./whiskey";

  let { months }: { months: MonthPoint[] } = $props();

  const W = 600, H = 200, B = 26, TOP = 26;
  const max = $derived(Math.max(1, ...months.map((m) => m.poured_ml)));
  const bw = $derived((W - 12) / Math.max(1, months.length));
  const h = (ml: number) => (ml / max) * (H - B - TOP);

  function label(month: string, long = false): string {
    const [yy, mm] = month.split("-").map(Number);
    return new Date(yy, mm - 1, 1).toLocaleDateString(`${i18n.lang}-CH`, long ? { month: "long", year: "numeric" } : { month: "narrow" });
  }
  const text = (m: MonthPoint) => `${label(m.month, true)}: ${formatMl(m.poured_ml)}`;
</script>

<svg viewBox="0 0 {W} {H}" role="img" aria-label={`${t("stats.poured")}. ${months.map(text).join(", ")}`}>
  <line class="base" x1="6" x2={W - 6} y1={H - B} y2={H - B} />
  {#each months as m, i (m.month)}
    {@const bx = 6 + i * bw}
    <g>
      <title>{text(m)}</title>
      <rect x={bx} y={TOP} width={bw} height={H - B - TOP} fill="transparent" />
      {#if m.poured_ml}
        <rect class="bar" x={bx + 5} y={H - B - h(m.poured_ml)} width={bw - 10} height={h(m.poured_ml)} rx="3" />
        <text class="val" x={bx + bw / 2} y={H - B - h(m.poured_ml) - 5} text-anchor="middle">{Math.round(m.poured_ml / 10)}</text>
      {/if}
      <text class="axis" x={bx + bw / 2} y={H - 7} text-anchor="middle">{label(m.month)}</text>
    </g>
  {/each}
</svg>

<style>
  svg { display: block; width: 100%; height: auto; }
  .base { stroke: var(--border); }
  .bar { fill: var(--whiskey); }
  .axis { fill: var(--muted); font-size: 13px; }
  .val { fill: var(--text); font-size: 13px; font-variant-numeric: tabular-nums; }
  /* The chart shrinks with the phone; its text must not. */
  @media (max-width: 600px) { .axis, .val { font-size: 20px; } }
</style>
