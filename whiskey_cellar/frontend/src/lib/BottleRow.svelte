<script lang="ts">
  // One bottle on the whiskey's page: state, place, what it cost, and everything that can be changed about it.
  import { Action } from "./action.svelte";
  import { api, type Bottle, type BottleChange, type BottleResult, type WhiskeyDetail } from "./api";
  import { formatDay } from "./dates";
  import { t } from "./i18n.svelte";
  import OpenBadge from "./OpenBadge.svelte";
  import SizeInput from "./SizeInput.svelte";
  import { placeText } from "./storage";
  import { formatMl } from "./whiskey";
  import { parsePrice } from "./whiskeyForm";

  interface Props {
    bottle: Bottle;
    whiskey: WhiskeyDetail;
    onresult: (result: BottleResult) => void;
    /** Choose its place. */
    onplace: () => void;
    ondeleted: () => void;
  }
  let { bottle, whiskey, onresult, onplace, ondeleted }: Props = $props();

  const action = new Action();
  let change = $state<BottleChange | null>(null);
  let price = $state("");
  let deleting = $state(false);
  const priceValid = $derived(parsePrice(price) !== undefined);

  function edit(): void {
    const { size_ml, price: paid, bottle_number, keep_sealed } = bottle;
    change = { size_ml, price: paid, bottle_number, keep_sealed };
    price = paid?.toString() ?? "";
    deleting = false;
  }

  const run = (work: () => Promise<BottleResult>) =>
    action.run(async () => {
      onresult(await work());
      change = null;
    });
  const save = () => change && run(() => api.updateBottle(bottle.id, { ...change!, price: parsePrice(price) ?? null }));
  const remove = () =>
    action.run(async () => {
      await api.deleteBottle(bottle.id);
      ondeleted();
    });

  /** Opened by mistake: still full and nothing tasted from it. */
  const canReseal = $derived(
    bottle.state === "open" && bottle.level_ml === bottle.size_ml && !whiskey.drams.some((d) => d.bottle_id === bottle.id),
  );
  const facts = $derived(
    [
      bottle.price === null ? "" : `CHF ${bottle.price.toFixed(2)}`,
      bottle.bottle_number && t("bottle.number", { number: bottle.bottle_number }),
      bottle.added_by ? t("detail.added", { date: formatDay(bottle.added_at), user: bottle.added_by }) : t("detail.addedNoUser", { date: formatDay(bottle.added_at) }),
      bottle.opened_at && t("bottle.openedOn", { date: formatDay(bottle.opened_at) }),
    ].filter(Boolean).join(" · "),
  );
</script>

<li>
  <div class="line">
    <strong>
      {bottle.state === "open"
        ? t("bottle.openLevel", { level: formatMl(bottle.level_ml), size: formatMl(bottle.size_ml) })
        : t("bottle.sealedSize", { size: formatMl(bottle.size_ml) })}
    </strong>
    {#if bottle.keep_sealed}<span class="mark">{t("bottle.keepSealed")}</span>{/if}
    <OpenBadge open_months={whiskey.open_months} {bottle} />
  </div>
  <span class:muted={bottle.shelf_id === null}>{placeText(bottle)}</span>
  <small class="muted">{facts}</small>

  {#if change}
    <form onsubmit={(e) => (e.preventDefault(), save())}>
      <div class="row">
        <fieldset><legend>{t("field.size")}</legend><SizeInput bind:value={change.size_ml} /></fieldset>
        <label>{t("field.price")}<input bind:value={price} inputmode="decimal" autocomplete="off" aria-invalid={!priceValid} /></label>
      </div>
      {#if !priceValid}<small class="error" role="alert">{t("field.priceInvalid")}</small>{/if}
      <label>{t("field.bottleNumber")}<input bind:value={change.bottle_number} maxlength="60" placeholder="123 / 600" autocomplete="off" /></label>
      {#if bottle.state === "sealed"}
        <label class="check"><input type="checkbox" bind:checked={change.keep_sealed} />{t("bottle.keepSealed")}</label>
      {/if}
      <div class="row">
        <button type="button" onclick={() => (change = null)}>{t("form.cancel")}</button>
        <button class="primary" disabled={action.busy || !priceValid}>{t("form.save")}</button>
      </div>
      {#if deleting}
        <p>{t("bottle.deleteConfirm")}</p>
        <div class="row">
          <button type="button" onclick={() => (deleting = false)}>{t("form.cancel")}</button>
          <button type="button" class="danger" onclick={remove} disabled={action.busy}>{t("detail.deleteYes")}</button>
        </div>
      {:else}
        <button type="button" class="quiet-danger" onclick={() => (deleting = true)}>{t("bottle.delete")}</button>
      {/if}
    </form>
  {:else}
    <div class="buttons">
      <button onclick={onplace}>{bottle.shelf_id === null ? t("storage.place") : t("storage.move")}</button>
      <button onclick={edit}>{t("detail.edit")}</button>
      {#if canReseal}<button onclick={() => run(() => api.resealBottle(bottle.id))} disabled={action.busy}>{t("bottle.reseal")}</button>{/if}
      {#if bottle.state === "open"}<button onclick={() => run(() => api.finishBottle(bottle.id))} disabled={action.busy}>{t("bottle.finish")}</button>{/if}
    </div>
  {/if}
  {#if action.message}<p class="error" role="alert">{action.message}</p>{/if}
</li>

<style>
  li { display: grid; gap: 4px; padding: 12px; border-radius: 12px; background: var(--bg); }
  .line { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
  .mark { font-size: 0.8rem; padding: 1px 10px; border-radius: 10px; border: 1px solid var(--whiskey); color: var(--whiskey); }
  .buttons { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 6px; }
  .buttons button { flex: 1 1 auto; min-height: 44px; padding: 0 14px; }
  form { display: grid; gap: 12px; margin-top: 8px; }
  form input:not([type="checkbox"]) { background: var(--surface); }
  .row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .check { display: flex; align-items: center; gap: 10px; min-height: 48px; color: var(--text); }
  .check input { width: 22px; min-height: 22px; height: 22px; flex: none; accent-color: var(--whiskey); }
  p { margin: 0; }
</style>
