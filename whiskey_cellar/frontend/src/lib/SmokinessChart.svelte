<script lang="ts">
  // Statistics tab: bottles per smokiness (0 none to 5 very smoky), stacked by type.
  import { t } from "./i18n.svelte";
  import { chartColour, type SmokinessBar } from "./stats";
  import { WHISKEY_TYPES } from "./types";

  let { bars }: { bars: SmokinessBar[] } = $props();

  const W = 600, H = 200, B = 24, TOP = 24;
  const max = $derived(Math.max(1, ...bars.map((b) => b.bottles)));
  const bw = $derived((W - 20) / Math.max(1, bars.length));
  const barWidth = $derived(Math.min(56, bw - 8));
  const h = (n: number) => (n / max) * (H - B - TOP);
  /** What the number means; the axis itself only has room for the number. */
  function name({ smokiness }: SmokinessBar): string {
    if (smokiness === null) return t("stats.smokinessUnknown");
    if (smokiness === 0) return `0 (${t("stats.smokinessNone")})`;
    return smokiness === 5 ? `5 (${t("stats.smokinessStrong")})` : String(smokiness);
  }

  function segments(bar: SmokinessBar) {
    let y0 = H - B;
    return WHISKEY_TYPES.filter((type) => bar.byType[type]).map((type) => {
      const height = h(bar.byType[type]);
      y0 -= height;
      return { type, y: y0, height };
    });
  }
</script>

<svg viewBox="0 0 {W} {H}" role="img" aria-label={`${t("stats.bySmokiness")}. ${bars.map((b) => `${name(b)}: ${b.bottles}`).join(", ")}`}>
  {#each bars as bar, i (bar.smokiness)}
    {@const bx = 10 + i * bw}
    <g>
      <title>{name(bar)}: {t("stats.bottles", { count: bar.bottles })}</title>
      <rect x={bx} y={TOP} width={bw} height={H - B - TOP} fill="transparent" />
      {#each segments(bar) as seg (seg.type)}
        <rect x={bx + (bw - barWidth) / 2} y={seg.y + 1} width={barWidth} height={Math.max(0, seg.height - 2)} rx="2" fill={chartColour(seg.type)} />
      {/each}
      {#if bar.bottles}
        <text class="val" x={bx + bw / 2} y={H - B - h(bar.bottles) - 4} text-anchor="middle">{bar.bottles}</text>
      {/if}
      <text class="axis" x={bx + bw / 2} y={H - 6} text-anchor="middle">{bar.smokiness ?? "?"}</text>
    </g>
  {/each}
</svg>
<p class="ends muted">
  <span>0 = {t("stats.smokinessNone")}</span><span>5 = {t("stats.smokinessStrong")}</span>
  {#if bars.some((b) => b.smokiness === null)}<span>? = {t("stats.smokinessUnknown")}</span>{/if}
</p>

<style>
  svg { display: block; width: 100%; height: auto; }
  .axis { fill: var(--muted); font-size: 13px; }
  .val { fill: var(--text); font-size: 13px; font-variant-numeric: tabular-nums; }
  .ends { display: flex; flex-wrap: wrap; gap: 2px 16px; font-size: 0.85rem; margin-top: 4px; }
  /* The chart shrinks with the phone; its text must not. */
  @media (max-width: 600px) { .axis, .val { font-size: 20px; } }
</style>
