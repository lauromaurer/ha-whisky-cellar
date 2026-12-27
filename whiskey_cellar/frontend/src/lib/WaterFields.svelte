<script lang="ts">
  // Water in the dram, as a small calculator: type the drops and see the alcohol, or type the
  // alcohol you want and see how many drops it takes.
  import { untrack } from "svelte";
  import { dilutedAbv, dropsFor } from "./dilution";
  import { i18n, t } from "./i18n.svelte";
  import { preferences } from "./preferences.svelte";
  import { formatAbv } from "./whiskey";

  interface Props {
    drops: number | null;
    drunkAbv: number | null;
    /** What is in the glass, and its alcohol from the bottle; without both nothing can be calculated. */
    ml: number;
    abv: number | null;
  }
  let { drops = $bindable(), drunkAbv = $bindable(), ml, abv }: Props = $props();

  const MAX_DROPS = 1000;
  /** What was typed last; the other one follows it. */
  let typed: "drops" | "abv" | null = null;
  const known = $derived(ml > 0 && abv !== null);

  function follow(): void {
    if (!known || abv === null) return;
    if (typed === "drops") drunkAbv = drops === null ? null : dilutedAbv(ml, abv, drops, preferences.drops_per_ml);
    if (typed === "abv") drops = drunkAbv === null ? null : Math.min(MAX_DROPS, dropsFor(ml, abv, drunkAbv, preferences.drops_per_ml));
  }
  // Another amount in the glass: calculate again from what was typed.
  $effect(() => {
    void ml;
    untrack(follow);
  });

  function typeDrops(value: number): void {
    typed = "drops";
    drops = Number.isNaN(value) ? null : Math.min(MAX_DROPS, Math.max(0, Math.round(value)));
    follow();
  }
  function typeAbv(value: number): void {
    typed = "abv";
    drunkAbv = value >= 1 && value <= 95 ? value : null;
    follow();
  }

  const water = $derived(((drops ?? 0) / preferences.drops_per_ml).toLocaleString(`${i18n.lang}-CH`, { maximumFractionDigits: 1 }));
</script>

<fieldset>
  <legend>{t("water.title")}</legend>
  <div class="row">
    <label>{t("water.drops")}
      <input type="number" min="0" max={MAX_DROPS} step="1" inputmode="numeric" value={drops ?? ""} oninput={(e) => typeDrops(e.currentTarget.valueAsNumber)} />
    </label>
    <span class="arrows" aria-hidden="true">⇄</span>
    <label>{t("water.abv")}
      <input
        type="number" min="1" max="95" step="any" inputmode="decimal" placeholder={abv?.toString() ?? ""}
        value={drunkAbv ?? ""} oninput={(e) => typeAbv(e.currentTarget.valueAsNumber)}
      />
    </label>
  </div>
  <small class="muted" aria-live="polite">
    {#if !known}{t("water.unknown")}
    {:else if drops}{t("water.result", { from: formatAbv(abv), to: formatAbv(drunkAbv), ml: water })}
    {:else}{t("water.hint")}{/if}
  </small>
</fieldset>

<style>
  .row { display: grid; grid-template-columns: 1fr auto 1fr; gap: 10px; align-items: end; margin-bottom: 4px; }
  .arrows { line-height: 48px; color: var(--muted); }
  label { min-width: 0; }
  input { font-variant-numeric: tabular-nums; }
</style>
