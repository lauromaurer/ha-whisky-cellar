<script lang="ts">
  // The heart of the whiskey's page: its bottle in 3D with the level to drag, and the Pour button.
  import { Action } from "./action.svelte";
  import { api, type Bottle, type BottleResult, type WhiskeyDetail } from "./api";
  import Bottle3D from "./Bottle3D.svelte";
  import { lookOf } from "./bottleShape";
  import { t } from "./i18n.svelte";
  import OpenBadge from "./OpenBadge.svelte";
  import PourAmount from "./PourAmount.svelte";
  import PourSheet from "./PourSheet.svelte";
  import { preferences } from "./preferences.svelte";
  import { formatMl, whiskeyTitle } from "./whiskey";

  interface Props {
    whiskey: WhiskeyDetail;
    onresult: (result: BottleResult) => void;
    onpoured: (result: BottleResult) => void;
    /** Something was refused: the page may be out of date. */
    onstale: () => void;
  }
  let { whiskey, onresult, onpoured, onstale }: Props = $props();

  /** The bottle picked by hand; without one the first: open ones come first. */
  let picked = $state<number | null>(null);
  const bottle = $derived<Bottle | undefined>(whiskey.bottles.find((b) => b.id === picked) ?? whiskey.bottles[0]);
  /** Open bottles one by one, sealed ones of a size once: they all look the same. */
  const choices = $derived(
    whiskey.bottles.filter(
      (b, i, all) =>
        b.state === "open" || b.id === bottle?.id ||
        !all.some((o, j) => o.state === "sealed" && o.size_ml === b.size_ml && o.keep_sealed === b.keep_sealed && (o.id === bottle?.id || j < i)),
    ),
  );

  /** The usual pour until another amount is chosen here. */
  let chosen = $state<number | null>(null);
  const amount = $derived(chosen ?? preferences.pour_ml);
  let withWater = $state(false);
  const action = new Action();

  const taken = $derived(bottle ? Math.min(amount, bottle.level_ml) : 0);

  const run = (work: (id: number) => Promise<BottleResult>, done: (result: BottleResult) => void) =>
    action.run(async () => {
      if (!bottle) return;
      const id = bottle.id;
      const result = await work(id);
      picked = id; // stay with this bottle, also when the order changes
      done(result);
    }, async () => onstale());

  /** The level to save next; moving it again while one is being saved only replaces it. */
  let wanted: { id: number; level: number } | null = null;
  let saving = $state<Promise<void> | null>(null);

  /** Dragged by hand; to the nearest 5 ml (1 ml in a small bottle), as nobody sees it more exactly. */
  function setLevel(fraction: number): Promise<void> {
    if (!bottle) return Promise.resolve();
    const { id, size_ml } = bottle;
    const step = size_ml >= 500 ? 5 : 1;
    wanted = { id, level: Math.min(size_ml, Math.round((fraction * size_ml) / step) * step) };
    saving ??= run(saveLevel, onresult).finally(() => (wanted = saving = null));
    return saving;
  }
  async function saveLevel(): Promise<BottleResult> {
    let result: BottleResult;
    do {
      const { id, level } = wanted!;
      wanted = null;
      result = await api.setLevel(id, level);
    } while (wanted);
    return result;
  }

  const label = (b: Bottle) =>
    b.state === "open" ? t("bottle.openShort", { level: formatMl(b.level_ml) }) : `${t(b.keep_sealed ? "bottle.keepSealed" : "bottle.sealed")} · ${formatMl(b.size_ml)}`;
</script>

<section class="stage" aria-label={t("bottle.title")}>
  <div class="view">
    <Bottle3D
      look={lookOf(whiskey)}
      frontUrl={whiskey.label_url}
      backUrl={whiskey.back_label_url}
      text={{ top: whiskey.distillery, main: whiskeyTitle(whiskey) }}
      fraction={bottle ? bottle.level_ml / bottle.size_ml : 1}
      editable={bottle?.state === "open" && (!action.busy || saving !== null)}
      onlevel={setLevel}
      step={bottle ? Math.max(0.01, 1 / bottle.size_ml) : 0.01}
      height={380}
    />
  </div>

  <div class="controls">
    {#if choices.length > 1}
      <div class="choices" role="group" aria-label={t("bottle.choose")}>
        {#each choices as b (b.id)}
          <button aria-pressed={b.id === bottle?.id} onclick={() => (picked = b.id)}>{label(b)}</button>
        {/each}
      </div>
    {/if}

    {#if !bottle}
      <p class="muted">{t("detail.noneInStorage")}</p>
    {:else}
      <p class="level">
        <strong>{formatMl(bottle.level_ml)}</strong>
        <span class="muted">
          {bottle.state === "open" ? t("bottle.ofSize", { size: formatMl(bottle.size_ml) }) : t("bottle.sealed")}
        </span>
        <OpenBadge open_months={whiskey.open_months} {bottle} />
      </p>
      {#if bottle.state === "open"}<small class="muted">{t("bottle.dragHint")}</small>{/if}

      {#if bottle.keep_sealed}
        <p class="muted">{t("pour.keepSealed")}</p>
      {:else if bottle.state === "open" && bottle.level_ml === 0}
        <button class="primary pour" onclick={() => run(api.finishBottle, onresult)} disabled={action.busy}>{t("bottle.finish")}</button>
      {:else}
        <PourAmount bind:amount={() => amount, (ml) => (chosen = ml)} />
        <button class="primary pour" onclick={() => run((id) => api.pour(id, amount), onpoured)} disabled={action.busy}>
          {t("pour.button", { amount: formatMl(taken) })}
        </button>
        <div class="more">
          <button onclick={() => (withWater = true)}>{t("pour.withWater")}</button>
          {#if bottle.state === "sealed"}
            <button onclick={() => run(api.openBottle, onresult)} disabled={action.busy}>{t("bottle.open")}</button>
          {/if}
        </div>
        {#if bottle.state === "sealed"}<small class="muted">{t("pour.opens")}</small>{/if}
      {/if}
    {/if}
    {#if action.message}<p class="error" role="alert">{action.message}</p>{/if}
  </div>
</section>

{#if withWater && bottle}
  <PourSheet
    {bottle}
    {whiskey}
    {amount}
    onclose={() => (withWater = false)}
    onpoured={(result) => ((withWater = false), (picked = result.bottle.id), onpoured(result))}
  />
{/if}

<style>
  .stage { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .view { min-width: 0; }
  .controls { display: grid; gap: 12px; align-content: center; min-width: 0; }
  @media (min-width: 640px) { .stage { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; } }
  p { margin: 0; }
  .choices { display: flex; flex-wrap: wrap; gap: 8px; }
  .choices button { min-height: 40px; border-radius: 20px; padding: 0 14px; font-size: 0.95rem; }
  .choices button[aria-pressed="true"] { border-color: var(--whiskey); background: var(--whiskey-soft); font-weight: 600; }
  .level { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; }
  .level strong { font-size: 1.6rem; font-variant-numeric: tabular-nums; }
  .pour { min-height: 60px; font-size: 1.15rem; }
  .more { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 8px; }
  .more button { padding: 0 10px; }
</style>
