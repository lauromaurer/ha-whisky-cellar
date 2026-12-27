<script lang="ts">
  // Live temperature of one Cabinet against its target range; the humidity is just for information.
  // Shows nothing when no sensor is linked.
  import type { Climate, ClimateReading } from "./api";
  import { climateState, formatTemperature } from "./cabinet";
  import { i18n, t } from "./i18n.svelte";

  let { climate, low, high }: { climate: Climate | undefined; low: number; high: number } = $props();

  const state = $derived(climateState(climate?.temperature, low, high));
  /** Without a temperature sensor, a silent humidity sensor still has to show. */
  const shown = $derived(state ?? (climate?.humidity && climate.humidity.status !== "ok" ? "unavailable" : null));

  function show(reading: ClimateReading | null | undefined, unit: string): string {
    if (reading?.status !== "ok" || reading.value === null) return "";
    return `${reading.value.toLocaleString(`${i18n.lang}-CH`, { maximumFractionDigits: 1 })} ${reading.unit || unit}`;
  }
  const temperature = $derived(show(climate?.temperature, "°C"));
  const humidity = $derived(show(climate?.humidity, "%"));
</script>

{#if climate && (climate.humidity || climate.temperature)}
  <p class="climate">
    {#if temperature}<strong>{temperature}</strong>{/if}
    {#if shown}
      <span class="state {shown}" title={t("climate.target", { range: formatTemperature(low, high) })}>{t(`climate.${shown}`)}</span>
    {/if}
    {#if humidity}<span class="muted">{t("climate.humidity")} {humidity}</span>{/if}
  </p>
{/if}

<style>
  .climate {
    margin: 0; display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 2px 10px;
    font-size: 0.9rem; font-variant-numeric: tabular-nums;
  }
  .state { padding: 1px 10px; border-radius: 10px; border: 1px solid var(--border); font-size: 0.8rem; }
  .ok { color: var(--ok); border-color: var(--ok); }
  .cold, .warm { color: var(--fail); border-color: var(--fail); font-weight: 600; }
  .unavailable { color: var(--muted); }
</style>
