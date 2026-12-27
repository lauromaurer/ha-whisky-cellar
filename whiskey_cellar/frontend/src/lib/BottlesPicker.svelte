<script module lang="ts">
  import type { BottlesIn } from "./api";

  export const oneBottle = (): BottlesIn => ({ count: 1, size_ml: 700, price: null, keep_sealed: false });
</script>

<script lang="ts">
  import { untrack } from "svelte";
  import { t } from "./i18n.svelte";
  import SizeInput from "./SizeInput.svelte";
  import { parsePrice } from "./whiskeyForm";

  /** How many bottles, their size, and (unless `brief`) what each cost and whether to keep them sealed. */
  let {
    bottles = $bindable(),
    valid = $bindable(true),
    brief = false,
  }: { bottles: BottlesIn; valid?: boolean; brief?: boolean } = $props();

  let price = $state(untrack(() => bottles.price?.toString() ?? ""));

  function typePrice(text: string): void {
    price = text;
    const parsed = parsePrice(text);
    valid = parsed !== undefined;
    bottles.price = parsed ?? null;
  }
  const setCount = (count: number) => (bottles.count = Math.min(100, Math.max(1, Math.round(count) || 1)));
</script>

<div class="row">
  <fieldset>
    <legend>{t("field.count")}</legend>
    <div class="stepper">
      <button type="button" onclick={() => setCount(bottles.count - 1)} aria-label="−1">−</button>
      <input
        type="number" min="1" max="100" inputmode="numeric" aria-label={t("field.count")}
        value={bottles.count} onchange={(e) => (e.currentTarget.value = String(setCount(e.currentTarget.valueAsNumber)))}
      />
      <button type="button" onclick={() => setCount(bottles.count + 1)} aria-label="+1">+</button>
    </div>
  </fieldset>
  <fieldset>
    <legend>{t("field.size")}</legend>
    <SizeInput bind:value={bottles.size_ml} />
  </fieldset>
</div>
{#if !brief}
  <div class="row">
    <label>{t("field.price")}
      <input value={price} oninput={(e) => typePrice(e.currentTarget.value)} inputmode="decimal" autocomplete="off" aria-invalid={!valid} />
      {#if !valid}<small class="error" role="alert">{t("field.priceInvalid")}</small>{/if}
    </label>
    <label class="check"><input type="checkbox" bind:checked={bottles.keep_sealed} />{t("bottle.keepSealed")}</label>
  </div>
{/if}

<style>
  .row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  @media (max-width: 480px) { .row { grid-template-columns: 1fr; } }
  .stepper { display: grid; grid-template-columns: 48px 1fr 48px; gap: 6px; }
  .stepper input { text-align: center; font-variant-numeric: tabular-nums; }
  .stepper button { padding: 0; font-size: 1.4rem; }
  label { align-content: start; }
  .check { display: flex; align-items: center; align-self: end; gap: 10px; min-height: 48px; color: var(--text); }
  .check input { width: 22px; min-height: 22px; height: 22px; flex: none; accent-color: var(--whiskey); }
</style>
