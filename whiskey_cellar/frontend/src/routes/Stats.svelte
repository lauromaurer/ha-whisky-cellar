<script lang="ts">
  // Statistics tab: dashboard (key figures + panels) with a map. Choosing a country,
  // on the map or in the country list, turns the whole page into that country's statistics.
  import { tick, untrack } from "svelte";
  import { api, type Stats } from "../lib/api";
  import { cellar } from "../lib/cellarRevision.svelte";
  import { atlasCountry } from "../lib/countries";
  import { i18n, t } from "../lib/i18n.svelte";
  import { bySmokiness, byType, cellarValue, chartColour, groupBy, lastMonths, lastYear, overTime, totals } from "../lib/stats";
  import StockChart from "../lib/StockChart.svelte";
  import PourChart from "../lib/PourChart.svelte";
  import SmokinessChart from "../lib/SmokinessChart.svelte";
  import { WHISKEY_TYPES } from "../lib/types";
  import { formatMl, whiskeyTitle } from "../lib/whiskey";
  import WorldMap from "../lib/WorldMap.svelte";

  let stats = $state<Stats | null>(null);
  let failed = $state(false);
  function load() {
    failed = false;
    api.getStats().then((s) => (stats = s), () => (failed = true));
  }
  // At the start, and again after a pour from the "Welcher Whisky?" sheet over this page.
  $effect(() => {
    void cellar.revision;
    untrack(load);
  });

  /** Scotland and Ireland are tiny on the world map, so it can also show just Europe. */
  let mapRegion = $state<"europe" | "world">("world");
  /**
   * The chosen countries as written on the whiskeys ("" = without country); null = everything.
   * More than one when they are one country on the map (Schottland, England).
   */
  let chosen = $state<string[] | null>(null);

  const allRows = $derived(stats?.stock ?? []);
  const rows = $derived(chosen === null ? allRows : allRows.filter((r) => chosen?.includes(r.country)));
  const timeline = $derived(
    (stats?.timeline ?? []).filter((m) => chosen === null || chosen.includes(m.country)),
  );

  const sum = $derived(totals(rows));
  const types = $derived(byType(rows));
  const countries = $derived(groupBy(allRows, (r) => r.country));
  const regions = $derived(groupBy(rows, (r) => r.region));
  const points = $derived(overTime(timeline, new Date()));
  const year = $derived(lastYear(points));
  const pours = $derived(lastMonths(points, 12, new Date()));
  const smokiness = $derived(bySmokiness(rows));
  const value = $derived(cellarValue(rows));
  const chf = (amount: number) =>
    new Intl.NumberFormat(`${i18n.lang}-CH`, { style: "currency", currency: "CHF", maximumFractionDigits: 0 }).format(amount);
  const topWhiskeys = $derived(rows.filter((r) => r.count).sort((a, b) => b.count - a.count));

  /** Map shading is always for everything in the cellar, so the chosen country stays in context. */
  const map = $derived.by(() => {
    const values = new Map<string, number>();
    /** Map name → the countries as written on the whiskeys. */
    const written = new Map<string, string[]>();
    for (const g of countries) {
      const name = atlasCountry(g.key);
      if (!name) continue;
      values.set(name, (values.get(name) ?? 0) + g.bottles);
      written.set(name, [...(written.get(name) ?? []), g.key]);
    }
    const labels = new Map([...written].map(([name, keys]) => [name, keys.join(", ")]));
    return { values, written, labels };
  });

  const countryName = (key: string) => key || t("stats.noCountry");
  const chosenName = $derived((chosen ?? []).map(countryName).join(", "));
  const regionName = (key: string) => key || t("stats.noRegion");
  const bottles = (count: number) => t("stats.bottles", { count });

  let scopeEl = $state<HTMLElement>();
  /** From the list further down: bring the chip under the map into view, to see and undo it. */
  async function choose(keys: string[] | null, scroll = false) {
    chosen = keys;
    if (!scroll) return;
    await tick();
    scopeEl?.scrollIntoView({ block: "center", behavior: "smooth" });
  }
</script>

{#if failed}
  <p class="error" role="alert">{t("load.error")} <button class="link" onclick={load}>{t("load.retry")}</button></p>
{:else if stats && allRows.length === 0 && stats.timeline.length === 0}
  <p class="muted empty">{t("stats.empty")}</p>
{:else if stats}
  <section class="kpis">
    <div class="kpi"><span class="n">{sum.bottles}</span><span>{t("stats.bottlesLabel", { count: sum.bottles })}</span><small>{t("stats.ofThemOpen", { count: sum.open })}</small></div>
    <div class="kpi"><span class="n">{sum.whiskeys}</span><span>{t("stats.whiskeys", { count: sum.whiskeys })}</span><small>{t("stats.left", { amount: formatMl(sum.level_ml) })}</small></div>
    {#if chosen === null}
      <div class="kpi"><span class="n">{sum.countries}</span><span>{t("stats.countries", { count: sum.countries })}</span><small>{t("stats.regionsCount", { count: sum.regions })}</small></div>
    {:else}
      <div class="kpi"><span class="n">{sum.regions}</span><span>{t("stats.regions", { count: sum.regions })}</span><small>{chosenName}</small></div>
    {/if}
    <div class="kpi"><span class="n">{formatMl(year.poured_ml)}</span><span>{t("stats.pouredLabel")}</span><small>{t("stats.lastYear")}</small></div>
  </section>

  <section class="panel value">
    <h3>{t("stats.value")}</h3>
    <p class="amount">{chf(value.total)}</p>
    <p class="muted value-notes">
      {#if value.paid}<span>{t("stats.valuePaid", { count: value.paid })}</span>{/if}
      {#if value.estimated}<span>{t("stats.valueEstimated", { count: value.estimated })}</span>{/if}
      {#if value.unknown}<span>{t("stats.valueUnknown", { count: value.unknown })}</span>{/if}
    </p>
  </section>

  <section class="panel">
    <div class="panel-head">
      <h3>{t("stats.origin")}</h3>
      <div class="seg" role="group" aria-label={t("stats.mapRegion")}>
        <button aria-pressed={mapRegion === "world"} onclick={() => (mapRegion = "world")}>{t("stats.world")}</button>
        <button aria-pressed={mapRegion === "europe"} onclick={() => (mapRegion = "europe")}>{t("stats.europe")}</button>
      </div>
    </div>
    <WorldMap
      values={map.values}
      labels={map.labels}
      region={mapRegion}
      selected={chosen?.length ? atlasCountry(chosen[0]) : null}
      onselect={(name) => choose(name ? (map.written.get(name) ?? null) : null)}
      unit={bottles}
    />
    <!-- Right under the map, so a selection is undone where it was made. -->
    <div class="scope" bind:this={scopeEl}>
      {#if chosen !== null}
        <button class="chosen" onclick={() => choose(null)} aria-label={`${chosenName}: ${t("stats.showAll")}`}>✕ {chosenName}</button>
        <span class="muted">{t("stats.onlyCountry")}</span>
      {:else}
        <span class="muted">{t("stats.hint")}</span>
      {/if}
    </div>
  </section>

  <div class="grid">
    <section class="panel">
      <h3>{t("stats.byType")}</h3>
      {#if sum.bottles}
        <div class="stackbar" role="img" aria-label={t("stats.byType")}>
          {#each WHISKEY_TYPES.filter((type) => types[type]) as type (type)}
            <span style:flex={types[type]} style:background={chartColour(type)} title="{t(`type.${type}`)}: {types[type]}"></span>
          {/each}
        </div>
      {/if}
      <ul class="rows">
        {#each WHISKEY_TYPES as type (type)}
          <li>
            <span class="sw" style:background={chartColour(type)}></span><span>{t(`type.${type}`)}</span>
            <b>{types[type]}</b><small>{sum.bottles ? Math.round((types[type] / sum.bottles) * 100) : 0} %</small>
          </li>
        {/each}
      </ul>
    </section>

    {#if chosen === null}
      <section class="panel">
        <h3>{t("stats.byCountry")}</h3>
        <ul class="hbars">
          {#each countries as c (c.key)}
            <li>
              <button onclick={() => choose([c.key], true)} title={bottles(c.bottles)}>
                <span class="label">{countryName(c.key)}</span>
                <span class="track"><span class="bar" style:width="{(c.bottles / countries[0].bottles) * 100}%"></span></span>
                <b>{c.bottles}</b>
              </button>
            </li>
          {/each}
        </ul>
      </section>
    {:else}
      <section class="panel">
        <h3>{t("stats.byRegion")}</h3>
        <ul class="hbars">
          {#each regions as r (r.key)}
            <li class="static" title={bottles(r.bottles)}>
              <span class="label">{regionName(r.key)}</span>
              <span class="track"><span class="bar" style:width="{(r.bottles / regions[0].bottles) * 100}%"></span></span>
              <b>{r.bottles}</b>
            </li>
          {/each}
        </ul>
      </section>
    {/if}

    <section class="panel wide">
      <h3>{t("stats.overTime")} <small class="muted">{t("stats.overTimeNote")}</small></h3>
      {#if points.length}<StockChart {points} />{:else}<p class="muted">{t("stats.noHistory")}</p>{/if}
    </section>

    <section class="panel wide">
      <h3>{t("stats.bySmokiness")}</h3>
      <SmokinessChart bars={smokiness} />
      <div class="legend">
        {#each WHISKEY_TYPES as type (type)}<span><span class="sw" style:background={chartColour(type)}></span>{t(`type.${type}`)}</span>{/each}
      </div>
    </section>

    <section class="panel wide">
      <h3>{t("stats.poured")} <small class="muted">{t("stats.pouredNote")}</small></h3>
      {#if year.poured_ml}<PourChart months={pours} />{:else}<p class="muted">{t("stats.nothingPoured")}</p>{/if}
    </section>

    {#if chosen !== null}
      <section class="panel wide">
        <h3>{t("stats.whiskeysFrom", { country: chosenName })}</h3>
        <ul class="whiskey-list">
          {#each topWhiskeys as c (c.whiskey_id)}
            <li>
              <a href="#/whiskey/{c.whiskey_id}">
                <span class="sw" style:background={chartColour(c.type)}></span>
                <span class="wn"><b>{c.distillery}</b> {whiskeyTitle(c)}</span>
                <span class="muted">{regionName(c.region)}</span>
                <b class="num">{c.count}</b>
              </a>
            </li>
          {/each}
        </ul>
      </section>
    {/if}
  </div>
{/if}

<style>
  .empty { text-align: center; padding: 48px 0; }
  .scope { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; min-height: 40px; margin-top: 8px; font-size: 0.9rem; }
  .chosen {
    min-height: 40px; border-radius: 20px; padding: 0 14px; font-weight: 600; font-size: 1rem;
    border-color: var(--whiskey); background: var(--whiskey-soft);
  }
  .kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-bottom: 12px; }
  .kpi {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 12px 14px;
    display: grid; line-height: 1.25; min-width: 0;
  }
  .kpi .n { font-size: 2rem; font-weight: 700; font-variant-numeric: tabular-nums; }
  .kpi small { color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .value { margin-bottom: 12px; }
  .value h3 { margin-bottom: 2px; }
  .amount { margin: 0; font-size: 2rem; font-weight: 700; font-variant-numeric: tabular-nums; }
  .value-notes { display: flex; flex-wrap: wrap; gap: 2px 16px; font-size: 0.9rem; }
  .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-top: 12px; }
  .panel { background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; min-width: 0; }
  .panel.wide { grid-column: 1 / -1; }
  .panel-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 6px; }
  .panel-head h3 { margin: 0; }
  h3 { margin: 0 0 10px; font-size: 1rem; }
  h3 small { font-weight: 400; font-size: 0.85rem; }
  .seg { display: flex; border: 1px solid var(--border); border-radius: 12px; overflow: hidden; }
  .seg button { border: 0; border-radius: 0; min-height: 40px; padding: 0 14px; background: var(--surface); }
  .seg button + button { border-left: 1px solid var(--border); }
  .seg button[aria-pressed="true"] { background: var(--whiskey-soft); font-weight: 600; }
  .stackbar { display: flex; gap: 2px; height: 14px; border-radius: 4px; overflow: hidden; margin-bottom: 10px; }
  .rows, .hbars, .whiskey-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px; }
  .rows li { display: grid; grid-template-columns: auto 1fr auto 3.2em; gap: 8px; align-items: center; min-height: 28px; }
  .rows b, .hbars b, .num { font-variant-numeric: tabular-nums; text-align: right; }
  .rows small { color: var(--muted); text-align: right; }
  .sw { width: 12px; height: 12px; border-radius: 3px; flex: none; display: inline-block; }
  .hbars button, .hbars li.static {
    width: 100%; display: grid; grid-template-columns: 9em minmax(0, 1fr) 2.2em; gap: 8px; align-items: center;
    border: 0; background: none; min-height: 36px; padding: 0 6px; border-radius: 8px; text-align: left; font: inherit; color: inherit;
  }
  .hbars button:hover { background: var(--whiskey-soft); }
  .label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .track { height: 12px; }
  .bar { display: block; height: 100%; min-width: 2px; background: var(--whiskey); border-radius: 0 4px 4px 0; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 0.85rem; color: var(--muted); margin-top: 6px; }
  .legend > span { display: inline-flex; align-items: center; gap: 6px; }
  .whiskey-list a { display: flex; align-items: center; gap: 10px; min-height: 40px; color: inherit; text-decoration: none; }
  .wn { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  @media (max-width: 600px) {
    .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .grid { grid-template-columns: minmax(0, 1fr); }
    .whiskey-list .muted { display: none; }
  }
</style>
