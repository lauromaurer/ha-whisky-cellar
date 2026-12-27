<script lang="ts">
  // The size of a bottle: the usual ones to choose from, any other typed in cl.
  import { untrack } from "svelte";
  import { t } from "./i18n.svelte";
  import { formatMl } from "./whiskey";

  let { value = $bindable() }: { value: number } = $props();

  const USUAL = [700, 750, 1000, 500, 350, 200, 100, 50];
  let other = $state(untrack(() => !USUAL.includes(value)));

  function choose(choice: string): void {
    other = choice === "other";
    if (!other) value = Number(choice);
  }
  function type(cl: number): void {
    if (cl >= 2 && cl <= 500) value = Math.round(cl * 10);
  }
</script>

<div class="size" class:other>
  <select value={other ? "other" : String(value)} onchange={(e) => choose(e.currentTarget.value)} aria-label={t("field.size")}>
    {#each USUAL as ml (ml)}<option value={String(ml)}>{formatMl(ml)}</option>{/each}
    <option value="other">{t("size.other")}</option>
  </select>
  {#if other}
    <input
      type="number" min="2" max="500" step="any" inputmode="decimal" required
      value={value / 10} onchange={(e) => type(e.currentTarget.valueAsNumber)} aria-label={t("size.cl")}
    />
    <span class="muted">cl</span>
  {/if}
</div>

<style>
  .size { display: grid; gap: 6px; align-items: center; }
  .size.other { grid-template-columns: 1fr 5.5em auto; }
  input { padding: 0 8px; text-align: center; }
</style>
