<script lang="ts">
  // Open tab: the open Bottles with what is left and how long they stay good, the most urgent
  // first; pour from one, or mark it as empty.
  import { untrack } from "svelte";
  import { api, type BottleResult, type ListedBottle } from "../lib/api";
  import { cellar } from "../lib/cellarRevision.svelte";
  import { Action } from "../lib/action.svelte";
  import BottleSilhouette from "../lib/BottleSilhouette.svelte";
  import { formatDay } from "../lib/dates";
  import { t } from "../lib/i18n.svelte";
  import LevelBar from "../lib/LevelBar.svelte";
  import { openState } from "../lib/openAdvice";
  import OpenBadge from "../lib/OpenBadge.svelte";
  import PourNotice from "../lib/PourNotice.svelte";
  import PourSheet from "../lib/PourSheet.svelte";
  import { placeText } from "../lib/storage";
  import { ageOf, sortOpen } from "../lib/tastings";
  import UndoBar from "../lib/UndoBar.svelte";
  import { whiskeyTitle } from "../lib/whiskey";

  let bottles = $state<ListedBottle[] | null>(null);
  let failed = $state(false);
  const action = new Action();
  let pouring = $state<ListedBottle | null>(null);
  let poured = $state<BottleResult | null>(null);
  let finished = $state<BottleResult | null>(null);

  async function load(): Promise<void> {
    try {
      bottles = await api.listOpen();
      failed = false;
    } catch {
      failed = true;
    }
  }
  // At the start, and again after a pour from the "Welcher Whisky?" sheet over this page.
  $effect(() => {
    void cellar.revision;
    untrack(load);
  });

  const today = new Date();
  const sorted = $derived(sortOpen(bottles ?? [], today));
  const urgent = $derived(sorted.filter((b) => ["soon", "past"].includes(openState(b.open_months, b, today) ?? "")).length);

  function since(bottle: ListedBottle): string {
    const age = ageOf(bottle.opened_at ?? "", today);
    return t(`open.since.${age.unit}`, { count: age.count });
  }

  function onpoured(result: BottleResult): void {
    pouring = null;
    poured = result;
    load();
  }

  function finish(bottle: ListedBottle): Promise<void> {
    return action.run(async () => {
      finished = await api.finishBottle(bottle.id);
      await load();
    }, load);
  }
</script>

{#if finished}<UndoBar result={finished} onundone={load} onclose={() => (finished = null)} />{/if}
{#if action.message}<p class="error" role="alert">{action.message}</p>{/if}
{#if failed}
  <p class="error" role="alert">{t("load.error")} <button class="link" onclick={load}>{t("load.retry")}</button></p>
{:else if bottles && !bottles.length}
  <p class="muted empty">{t("open.empty")}</p>
{:else if bottles}
  <p class="muted summary">
    {t("open.count", { count: bottles.length })}{#if urgent}{" "}· {t("open.urgent", { count: urgent })}{/if}
  </p>
  <ul>
    {#each sorted as bottle (bottle.id)}
      <li>
        <a class="whiskey" href="#/whiskey/{bottle.whiskey_id}">
          <span class="drawing"><BottleSilhouette {bottle} /></span>
          <span class="text">
            <strong>{bottle.distillery}</strong>
            {#if whiskeyTitle(bottle)}<span>{whiskeyTitle(bottle)}</span>{/if}
            <LevelBar {bottle} />
            <small class="muted" title={formatDay(bottle.opened_at ?? "")}>{since(bottle)} · {placeText(bottle)}</small>
            <span class="badge"><OpenBadge open_months={bottle.open_months} {bottle} /></span>
          </span>
        </a>
        <div class="actions">
          <button class="primary" onclick={() => (pouring = bottle)} disabled={action.busy || bottle.level_ml === 0}>{t("storage.pour")}</button>
          <button onclick={() => finish(bottle)} disabled={action.busy}>{t("storage.finish")}</button>
        </div>
      </li>
    {/each}
  </ul>
{/if}

{#if pouring}<PourSheet bottle={pouring} whiskey={pouring} onclose={() => (pouring = null)} {onpoured} />{/if}
{#if poured}<PourNotice result={poured} onclose={() => (poured = null)} onchange={load} />{/if}

<style>
  .empty { text-align: center; padding: 48px 0; }
  .summary { font-size: 0.9rem; margin: 0 0 8px; }
  ul { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; }
  li {
    display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; padding: 14px 16px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
  }
  .whiskey { display: flex; align-items: center; gap: 14px; min-width: 0; color: inherit; text-decoration: none; }
  .drawing { flex: none; width: 48px; height: 104px; }
  .text { display: grid; gap: 2px; flex: 1; min-width: 0; }
  .text > strong, .text > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .badge:empty { display: none; }
  .actions { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .actions button { padding: 0 8px; line-height: 1.2; }
  /* iPad: the buttons beside the bottle, not below it. */
  @media (min-width: 640px) {
    li { grid-template-columns: minmax(0, 1fr) auto; align-items: center; }
    .actions { grid-template-columns: 1fr; }
    .actions button { padding: 0 18px; }
  }
</style>
