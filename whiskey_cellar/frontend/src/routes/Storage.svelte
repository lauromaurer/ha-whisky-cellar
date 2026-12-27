<script lang="ts">
  // The Cellar tab: every Cabinet with its climate and its Shelves from the top, the Bottles
  // standing side by side in the colour of their type, open ones with their level.
  // Tap a Bottle to pour, move or look it up; tap a Shelf for all its Bottles or to put one there.
  import { untrack } from "svelte";
  import {
    api, type BottleResult, type CabinetView, type Climate, type ListedBottle, type ShelfView, type Storage,
  } from "../lib/api";
  import { cellar } from "../lib/cellarRevision.svelte";
  import { Action } from "../lib/action.svelte";
  import BottleSilhouette from "../lib/BottleSilhouette.svelte";
  import { formatTemperature, matches, refuses, slotsShown } from "../lib/cabinet";
  import ClimateBadge from "../lib/ClimateBadge.svelte";
  import { t } from "../lib/i18n.svelte";
  import { openPairing, pairingSheet } from "../lib/pairingState.svelte";
  import PourNotice from "../lib/PourNotice.svelte";
  import PourSheet from "../lib/PourSheet.svelte";
  import Sheet from "../lib/Sheet.svelte";
  import { cabinetLabel, placeText, shelfLabel } from "../lib/storage";
  import StorageBottleItem from "../lib/StorageBottleItem.svelte";
  import UndoBar from "../lib/UndoBar.svelte";
  import { formatMl, fullWhiskeyTitle } from "../lib/whiskey";

  /** `highlight`: a Whiskey whose Bottles stand out, all others dimmed (from a suggestion). */
  let { isAdmin = false, highlight = null }: { isAdmin?: boolean; highlight?: number | null } = $props();

  /** Bottles side by side before a second row starts: still wide enough to tap on a phone. */
  const PER_ROW = 10;

  type Open =
    | { kind: "bottle"; bottleId: number }
    | { kind: "shelf"; shelfId: number }
    | { kind: "pick"; shelfId: number }
    | { kind: "notPlaced" };

  let storage = $state<Storage | null>(null);
  let failed = $state(false);
  let open = $state<Open | null>(null);
  /** The Bottle being moved: the next tap on a Shelf puts it there. */
  let moving = $state<ListedBottle | null>(null);
  let pouring = $state<ListedBottle | null>(null);
  /** What was just poured, to rate or undo; and the Bottle just finished, to undo. */
  let poured = $state<BottleResult | null>(null);
  let finished = $state<BottleResult | null>(null);
  let climates = $state<Climate[]>([]);
  const action = new Action();
  let query = $state("");

  async function load(): Promise<void> {
    try {
      storage = await api.getStorage();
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

  /** Live climate now and every minute while the page is visible; not at all without a sensor. */
  const hasSensor = $derived(!!storage?.cabinets.some((c) => c.humidity_entity || c.temperature_entity));
  $effect(() => {
    if (!hasSensor) return;
    const refresh = async () => {
      if (document.hidden) return;
      try {
        climates = await api.getClimate();
      } catch {
        // No connection: old values must not look live.
        climates = climates.map((c) => ({
          ...c,
          humidity: c.humidity && { ...c.humidity, value: null, status: "unavailable" },
          temperature: c.temperature && { ...c.temperature, value: null, status: "unavailable" },
        }));
      }
    };
    refresh();
    const timer = setInterval(refresh, 60_000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  });

  const everyBottle = $derived(
    storage ? [...storage.cabinets.flatMap((c) => c.shelves.flatMap((shelf) => shelf.bottles)), ...storage.not_placed] : [],
  );

  /** The highlighted Whiskey's name and how many of its Bottles have no place. */
  const highlighted = $derived.by(() => {
    const bottles = highlight === null ? [] : everyBottle.filter((b) => b.whiskey_id === highlight);
    return bottles.length
      ? { name: fullWhiskeyTitle(bottles[0]), notPlaced: bottles.filter((b) => b.shelf_id === null).length }
      : null;
  });

  // Bring the first highlighted Shelf into view once the storage is drawn.
  let cabinetsEl = $state<HTMLElement>();
  $effect(() => {
    if (!highlighted || !cabinetsEl) return;
    requestAnimationFrame(() => cabinetsEl?.querySelector(".shelf.hl")?.scrollIntoView({ block: "center", behavior: "smooth" }));
  });

  const openBottle = $derived.by(() => {
    const o = open;
    return o?.kind === "bottle" ? everyBottle.find((b) => b.id === o.bottleId) : undefined;
  });
  /** The Shelf whose Bottles are listed, or that a Bottle is picked for. */
  const openShelf = $derived.by(() => {
    const o = open;
    if (o?.kind !== "shelf" && o?.kind !== "pick") return undefined;
    for (const cabinet of storage?.cabinets ?? []) {
      const shelf = cabinet.shelves.find((x) => x.id === o.shelfId);
      if (shelf) return { shelf, title: shelfTitle(cabinet, shelf) };
    }
    return undefined;
  });
  const notPlaced = $derived(storage?.not_placed.filter((b) => matches(b, query)) ?? []);

  function shelfTitle(cabinet: CabinetView, shelf: ShelfView): string {
    return `${cabinetLabel(cabinet.name)} · ${shelfLabel(shelf)}`;
  }

  /** What the drawing shows, in words. */
  function bottleTitle(bottle: ListedBottle): string {
    const state =
      bottle.state === "open"
        ? t("open.level", { level: formatMl(bottle.level_ml), size: formatMl(bottle.size_ml) })
        : t(bottle.keep_sealed ? "storage.keepSealed" : "storage.sealed");
    return `${fullWhiskeyTitle(bottle)}: ${state}`;
  }

  function close(): void {
    open = null;
    action.message = "";
    query = "";
  }

  /** After a refusal the storage is loaded again: someone else may have changed it. */
  function act(work: () => Promise<void>): Promise<void> {
    return action.run(work, load);
  }

  function placeBottle(bottle: ListedBottle, shelfId: number | null): Promise<void> {
    return act(async () => {
      storage = await api.placeBottle(bottle.id, { shelf_id: shelfId });
      moving = null;
      close();
    });
  }

  function finish(bottle: ListedBottle): Promise<void> {
    return act(async () => {
      finished = await api.finishBottle(bottle.id);
      close();
      await load();
    });
  }

  function startPour(bottle: ListedBottle): void {
    close();
    pouring = bottle;
  }

  function onpoured(result: BottleResult): void {
    pouring = null;
    poured = result;
    load();
  }

  function startMove(bottle: ListedBottle): void {
    moving = bottle;
    close();
  }

  function tapShelf(shelf: ShelfView): void {
    action.message = "";
    if (moving) placeBottle(moving, shelf.id);
    else open = { kind: shelf.bottles.length ? "shelf" : "pick", shelfId: shelf.id };
  }
</script>

{#snippet bottleActions(bottle: ListedBottle)}
  {#if !bottle.keep_sealed}<button class="primary" onclick={() => startPour(bottle)} disabled={action.busy}>{t("storage.pour")}</button>{/if}
  <button onclick={() => startMove(bottle)} disabled={action.busy}>{t(bottle.shelf_id === null ? "storage.place" : "storage.move")}</button>
  {#if bottle.state === "open"}<button onclick={() => finish(bottle)} disabled={action.busy}>{t("storage.finish")}</button>{/if}
  <a class="button" href="#/whiskey/{bottle.whiskey_id}">{t("storage.details")}</a>
{/snippet}

{#snippet item(bottle: ListedBottle)}
  <StorageBottleItem {bottle}>
    {#snippet actions()}{@render bottleActions(bottle)}{/snippet}
  </StorageBottleItem>
{/snippet}

{#snippet refusal()}
  {#if action.message}<p class="error" role="alert">{action.message}</p>{/if}
{/snippet}

{#if failed}
  <p class="error" role="alert">{t("load.error")} <button class="link" onclick={load}>{t("load.retry")}</button></p>
{:else if storage}
  <div class="toolbar">
    {#if storage.not_placed.length}
      <button onclick={() => (open = { kind: "notPlaced" })}>
        <span class="count">{storage.not_placed.length}</span>
        {t("storage.notPlaced")}
      </button>
    {/if}
    {#if isAdmin}<a class="button" href="#/storage/setup">⚙ {t("storage.setup")}</a>{/if}
  </div>

  {#if moving}
    <div class="moving" role="status">
      <span>{t("storage.moving", { whiskey: fullWhiskeyTitle(moving) })}</span>
      <button onclick={() => (moving = null)}>{t("form.cancel")}</button>
    </div>
  {/if}
  {#if finished}<UndoBar result={finished} onundone={load} onclose={() => (finished = null)} />{/if}
  {#if !open}{@render refusal()}{/if}
  {#if highlighted}
    <div class="highlight" role="status">
      <span>{t("storage.highlight", { whiskey: highlighted.name })}{#if highlighted.notPlaced}{" "}· {t("storage.highlightNotPlaced", { count: highlighted.notPlaced })}{/if}</span>
      <span class="highlight-actions">
        {#if pairingSheet.returnTo !== null}
          <button class="back-to-pairing" onclick={() => openPairing(pairingSheet.returnTo)}>↩ {t("storage.backToPairing")}</button>
        {/if}
        <a class="button" href="#/storage" aria-label={t("storage.highlightClear")} title={t("storage.highlightClear")}>✕</a>
      </span>
    </div>
  {/if}

  {#if !storage.cabinets.length}<p class="muted empty">{t("storage.empty")}</p>{/if}

  <div class="cabinets" bind:this={cabinetsEl}>
    {#each storage.cabinets as cabinet (cabinet.id)}
      <section class="cabinet" aria-label={cabinetLabel(cabinet.name)}>
        <h2>{cabinetLabel(cabinet.name)}</h2>
        <ClimateBadge
          climate={climates.find((c) => c.cabinet_id === cabinet.id)}
          low={cabinet.target_temp_low}
          high={cabinet.target_temp_high}
        />
        {#if cabinet.temperature_entity}
          <p class="target muted">{t("climate.target", { range: formatTemperature(cabinet.target_temp_low, cabinet.target_temp_high) })}</p>
        {/if}
        <div class="frame">
          {#each cabinet.shelves as shelf (shelf.id)}
            {@const fill = t("storage.fill", { count: shelf.bottles.length, capacity: shelf.capacity })}
            {@const blocked = action.busy || (moving !== null && refuses(shelf, moving.id))}
            <div
              class="shelf"
              class:hl={highlight !== null && shelf.bottles.some((b) => b.whiskey_id === highlight)}
              class:target-shelf={moving && !blocked}
              class:blocked={moving && blocked}
            >
              <!-- Covers the whole shelf below the bottles, so tapping between them works too. -->
              <button
                class="shelf-button"
                disabled={blocked}
                onclick={() => tapShelf(shelf)}
                aria-label={`${shelfTitle(cabinet, shelf)}: ${shelf.bottles.length ? fill : t("storage.putHere")}`}
              >
                <span class="shelf-name">{shelfLabel(shelf)}</span><span class="fill">{fill}</span>
              </button>
              <div class="places" class:passive={moving} style:--per-row={Math.min(PER_ROW, shelf.capacity)}>
                {#each shelf.bottles as bottle (bottle.id)}
                  <button
                    class="bottle"
                    class:hl={highlight !== null && bottle.whiskey_id === highlight}
                    class:dim={highlight !== null && bottle.whiskey_id !== highlight}
                    class:moved={moving?.id === bottle.id}
                    disabled={moving !== null}
                    onclick={() => (open = { kind: "bottle", bottleId: bottle.id })}
                    aria-label={bottleTitle(bottle)}
                    title={bottleTitle(bottle)}
                  ><BottleSilhouette {bottle} /></button>
                {/each}
                {#each { length: slotsShown(shelf.bottles.length, shelf.capacity, PER_ROW) - shelf.bottles.length }, i (i)}
                  <span class="vacant"></span>
                {/each}
              </div>
            </div>
          {/each}
        </div>
      </section>
    {/each}
  </div>
{/if}

{#if open?.kind === "bottle" && openBottle}
  <Sheet title={placeText(openBottle)} onclose={close}>
    {@render refusal()}
    {@render item(openBottle)}
    {#if openBottle.shelf_id !== null}
      {@const bottle = openBottle}
      <button class="quiet" onclick={() => placeBottle(bottle, null)} disabled={action.busy}>{t("place.remove")}</button>
    {/if}
  </Sheet>
{:else if open?.kind === "shelf" && openShelf}
  {@const shelf = openShelf.shelf}
  <Sheet title={openShelf.title} onclose={close}>
    {@render refusal()}
    {#each shelf.bottles as bottle (bottle.id)}{@render item(bottle)}{/each}
    {#if shelf.bottles.length < shelf.capacity}
      <button class="dashed" onclick={() => (open = { kind: "pick", shelfId: shelf.id })}>+ {t("storage.putHere")}</button>
    {/if}
  </Sheet>
{:else if open?.kind === "pick" && openShelf}
  {@const shelfId = openShelf.shelf.id}
  <Sheet title={`${openShelf.title}: ${t("storage.putHere")}`} onclose={close}>
    {@render refusal()}
    {#if storage?.not_placed.length}
      <input type="search" bind:value={query} placeholder={t("storage.search")} aria-label={t("storage.search")} />
    {/if}
    {#each notPlaced as bottle (bottle.id)}
      <StorageBottleItem {bottle}>
        {#snippet actions()}
          <button class="primary" onclick={() => placeBottle(bottle, shelfId)} disabled={action.busy}>{t("storage.place")}</button>
        {/snippet}
      </StorageBottleItem>
    {:else}
      <p class="muted">{storage?.not_placed.length ? t("storage.noMatch") : t("storage.allPlaced")}</p>
    {/each}
  </Sheet>
{:else if open?.kind === "notPlaced"}
  <Sheet title={t("storage.notPlacedTitle")} onclose={close}>
    {@render refusal()}
    <input type="search" bind:value={query} placeholder={t("storage.search")} aria-label={t("storage.search")} />
    {#each notPlaced as bottle (bottle.id)}{@render item(bottle)}{:else}<p class="muted">{t("storage.noMatch")}</p>{/each}
  </Sheet>
{/if}

{#if pouring}<PourSheet bottle={pouring} whiskey={pouring} onclose={() => (pouring = null)} {onpoured} />{/if}
{#if poured}<PourNotice result={poured} onclose={() => (poured = null)} onchange={load} />{/if}

<style>
  .highlight {
    display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 12px;
    padding: 6px 6px 6px 14px; border-radius: 14px; border: 1px solid var(--whiskey); background: var(--whiskey-soft); font-weight: 600;
  }
  .highlight .button { min-height: 40px; width: 40px; padding: 0; display: grid; place-items: center; }
  .highlight-actions { display: flex; gap: 6px; flex: none; }
  .back-to-pairing { min-height: 40px; padding: 0 12px; white-space: nowrap; }
  .toolbar { display: flex; flex-wrap: wrap; gap: 8px; justify-content: space-between; margin-bottom: 12px; }
  .toolbar .count {
    min-width: 24px; height: 24px; padding: 0 7px; margin-right: 8px; border-radius: 12px;
    display: inline-grid; place-items: center; background: var(--whiskey); color: var(--whiskey-contrast);
    font-size: 0.85rem; font-variant-numeric: tabular-nums;
  }
  .moving {
    position: sticky; top: 8px; z-index: 5; margin-bottom: 12px;
    display: flex; gap: 12px; align-items: center; justify-content: space-between;
    padding: 8px 8px 8px 14px; border-radius: 14px; background: var(--whiskey-soft); border: 1px solid var(--whiskey);
  }
  .empty { text-align: center; padding: 48px 0; }

  /* iPad landscape: two Cabinets side by side; phone: one below the other. */
  .cabinets { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(320px, 100%), 1fr)); gap: 16px; align-items: start; }
  .cabinet { min-width: 0; }
  .cabinet h2 { margin: 0 0 2px; font-size: 1.05rem; text-align: center; overflow-wrap: anywhere; }
  .target { font-size: 0.8rem; text-align: center; }
  /* The cabinet itself: wooden sides and boards. */
  .frame { margin-top: 8px; border: 6px solid var(--wood); border-bottom-width: 2px; border-radius: 10px; background: var(--surface); }
  .shelf { position: relative; border-bottom: 6px solid var(--wood); padding: 0 8px; }
  .shelf-button {
    width: 100%; min-height: 40px; padding: 0 2px; border: 0; border-radius: 0; background: none;
    justify-content: space-between; gap: 10px; font-size: 0.85rem;
  }
  .shelf-button::after { content: ""; position: absolute; inset: 0; }
  .shelf-button:focus-visible { outline: none; }
  .shelf-button:focus-visible::after { outline: 3px solid var(--whiskey); outline-offset: -3px; }
  .shelf-name { color: var(--muted); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .fill { flex: none; font-variant-numeric: tabular-nums; font-weight: 600; }
  .shelf.hl .shelf-name { color: var(--whiskey); font-weight: 700; }
  .target-shelf { background: var(--whiskey-soft); }
  .blocked { opacity: 0.45; }
  .places { display: grid; grid-template-columns: repeat(var(--per-row), minmax(0, 46px)); gap: 6px 2px; justify-content: center; }
  .bottle {
    position: relative; z-index: 1; min-height: 0; height: 88px; padding: 0 1px; border: 0; border-radius: 6px 6px 0 0; background: none;
  }
  .bottle:disabled { opacity: 1; }
  .bottle.dim { opacity: 0.25; }
  .bottle.hl { background: var(--whiskey-soft); box-shadow: inset 0 0 0 2px var(--whiskey); }
  .bottle.moved { opacity: 0.4; }
  /* While a bottle is on the move, every tap on the shelf puts it there. */
  .passive { pointer-events: none; }
  .vacant { align-self: end; height: 88px; display: grid; align-items: end; pointer-events: none; }
  .vacant::after { content: ""; height: 7px; margin: 0 15% 2px; border-radius: 50%; border: 1.5px dashed color-mix(in srgb, var(--muted) 50%, var(--surface)); }
  .dashed { border-style: dashed; }
  .quiet { background: transparent; }
</style>
