<script lang="ts">
  // How much to pour: − / + in steps of 5 ml, or one of the usual amounts.
  import { t } from "./i18n.svelte";
  import { formatMl } from "./whiskey";

  let { amount = $bindable(), min = 5 }: { amount: number; /** 0 allows to only note a tasting. */ min?: number } = $props();

  const STEP = 5;
  const MAX = 500;
  const QUICK = [20, 40, 60];
</script>

<div class="amount">
  <div class="stepper" role="group" aria-label={t("pour.amount")}>
    <button type="button" onclick={() => (amount = Math.max(min, amount - STEP))} disabled={amount <= min} aria-label={t("pour.less")}>−</button>
    <output aria-live="polite">{formatMl(amount)}</output>
    <button type="button" onclick={() => (amount = Math.min(MAX, amount + STEP))} disabled={amount >= MAX} aria-label={t("pour.more")}>+</button>
  </div>
  <div class="quick">
    {#each QUICK as ml (ml)}
      <button type="button" aria-pressed={amount === ml} onclick={() => (amount = ml)}>{formatMl(ml)}</button>
    {/each}
  </div>
</div>

<style>
  .amount { display: grid; gap: 8px; }
  .stepper { display: grid; grid-template-columns: 56px 1fr 56px; align-items: center; }
  .stepper button { padding: 0; min-height: 56px; font-size: 1.5rem; }
  output { text-align: center; font-size: 1.6rem; font-weight: 700; font-variant-numeric: tabular-nums; }
  .quick { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .quick button { padding: 0; }
  .quick button[aria-pressed="true"] { border-color: var(--whiskey); background: var(--whiskey-soft); font-weight: 600; }
</style>
