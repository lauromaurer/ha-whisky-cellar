<script lang="ts">
  // Change a dram's stars, water and notes later, or delete it.
  import { untrack } from "svelte";
  import { Action } from "./action.svelte";
  import { api, type BottleResult, type Dram } from "./api";
  import { formatWhen } from "./dates";
  import DramFields, { notesOf } from "./DramFields.svelte";
  import { t } from "./i18n.svelte";
  import Sheet from "./Sheet.svelte";
  import { formatMl } from "./whiskey";

  interface Props {
    dram: Dram;
    /** The whiskey's alcohol, for the water calculator. */
    abv: number | null;
    onsaved: (dram: Dram) => void;
    onclose: () => void;
    /** Without it the dram cannot be deleted here. */
    ondeleted?: (result: BottleResult) => void;
  }
  let { dram, abv, onsaved, onclose, ondeleted }: Props = $props();

  let notes = $state(untrack(() => notesOf(dram)));
  let deleting = $state(false);
  const action = new Action();

  const save = () =>
    action.run(async () => {
      onsaved(await api.updateDram(dram.id, notes));
      onclose();
    });
  const remove = (refund: boolean) =>
    action.run(async () => {
      ondeleted?.(await api.deleteDram(dram.id, refund));
      onclose();
    });
</script>

<Sheet title={t("dram.title")} {onclose}>
  <p class="muted">{[formatWhen(dram.at), dram.by_user, dram.amount_ml ? formatMl(dram.amount_ml) : ""].filter(Boolean).join(" · ")}</p>
  <DramFields bind:notes ml={dram.amount_ml} {abv} />
  {#if action.message}<p class="error" role="alert">{action.message}</p>{/if}
  {#if deleting}
    <p>{t("dram.deleteConfirm")}</p>
    {#if dram.amount_ml}<button onclick={() => remove(true)} disabled={action.busy}>{t("dram.deleteRefund", { amount: formatMl(dram.amount_ml) })}</button>{/if}
    <button class="danger" onclick={() => remove(false)} disabled={action.busy}>{t("dram.deleteYes")}</button>
    <button onclick={() => (deleting = false)}>{t("form.cancel")}</button>
  {:else}
    <button class="primary" onclick={save} disabled={action.busy}>{t("form.save")}</button>
    {#if ondeleted}<button class="quiet-danger" onclick={() => (deleting = true)}>{t("dram.delete")}</button>{/if}
  {/if}
</Sheet>

<style>
  p { margin: 0; }
</style>
