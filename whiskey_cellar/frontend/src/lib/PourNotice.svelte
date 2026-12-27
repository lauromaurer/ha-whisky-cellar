<script lang="ts">
  // After pouring: note how it tastes if you like, or undo. Closing keeps the dram and saves what was entered.
  import { untrack } from "svelte";
  import { Action } from "./action.svelte";
  import { api, type BottleResult } from "./api";
  import DramFields, { notesOf } from "./DramFields.svelte";
  import { t } from "./i18n.svelte";
  import Sheet from "./Sheet.svelte";
  import { formatMl, fullWhiskeyTitle, parseUtc } from "./whiskey";

  interface Props {
    result: BottleResult;
    onclose: () => void;
    onchange?: (result: BottleResult) => void;
  }
  let { result, onclose, onchange }: Props = $props();

  // What was poured stays the subject of this sheet, even when the parent moves on.
  const { bottle, dram, whiskey } = untrack(() => $state.snapshot(result) as BottleResult);
  let notes = $state(dram && notesOf(dram));
  let saved = JSON.stringify(dram && notesOf(dram));
  const action = new Action();

  let saveFailed = $state(false);
  /** The answer to undoing the dram; from then on there are no notes to save. */
  let undone = $state.raw<BottleResult | null>(null);

  /** Save the notes if there is something new; the answer carries the new average. */
  async function save(): Promise<void> {
    if (undone || !dram || !notes || JSON.stringify(notes) === saved) return;
    saveFailed = true; // until the answer is there
    const changed = await api.updateDram(dram.id, notes);
    saved = JSON.stringify(notes);
    saveFailed = false;
    onchange?.({ bottle, dram: changed, whiskey: await api.getWhiskey(bottle.whiskey_id) });
  }

  const done = () =>
    action.run(async () => {
      await save();
      onclose();
    });

  /** ✕, Esc and a tap beside the sheet save too, but always close once saving has failed. */
  const close = () => (undone || (saveFailed && !action.busy) ? onclose() : done());

  const finish = () =>
    action.run(async () => {
      await save();
      onchange?.(await api.finishBottle(bottle.id));
      onclose();
    });

  /** Did this dram open the bottle? Then undo closes it again. */
  const openedNow = (): boolean =>
    !!dram && bottle.opened_at !== null && Math.abs(parseUtc(dram.at).getTime() - parseUtc(bottle.opened_at).getTime()) <= 2000;

  const undo = () =>
    action.run(async () => {
      if (!dram) return;
      if (!undone) {
        undone = await api.deleteDram(dram.id, true);
        onchange?.(undone);
      }
      // If this fails, "undo" tries only this again.
      if (openedNow() && undone.bottle.level_ml === undone.bottle.size_ml) onchange?.(await api.resealBottle(bottle.id));
      onclose();
    });
</script>

<Sheet title={dram?.amount_ml ? t("pour.poured", { amount: formatMl(dram.amount_ml) }) : t("dram.title")} onclose={close}>
  <p role="status">
    <strong>{fullWhiskeyTitle(whiskey)}</strong>
    <span class="muted">{t("pour.left", { level: formatMl(bottle.level_ml), size: formatMl(bottle.size_ml) })}</span>
  </p>
  {#if notes && dram && !undone}
    <p class="muted">{t("pour.howWasIt")}</p>
    <DramFields bind:notes ml={dram.amount_ml} abv={whiskey.abv} />
  {/if}
  {#if action.message}<p class="error" role="alert">{action.message}</p>{/if}
  {#if bottle.level_ml === 0 && !undone}<button onclick={finish} disabled={action.busy}>{t("bottle.finish")}</button>{/if}
  <div class="buttons">
    {#if dram}<button onclick={undo} disabled={action.busy}>{t("notice.undo")}</button>{/if}
    <button class="primary" onclick={done} disabled={action.busy}>{t("notice.done")}</button>
  </div>
</Sheet>

<style>
  p { margin: 0; }
  p span { display: block; }
  .buttons { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 10px; margin-top: 6px; }
</style>
