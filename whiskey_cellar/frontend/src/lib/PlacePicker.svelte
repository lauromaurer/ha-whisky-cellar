<script lang="ts">
  // Choose a place for one Bottle: a Cabinet, then a Shelf (full Shelves disabled).
  // The app checks the same rules again.
  import { api, type Bottle, type Place, type Storage } from "./api";
  import { errorText, cabinetLabel, shelfLabel } from "./storage";
  import { t } from "./i18n.svelte";
  import Sheet from "./Sheet.svelte";

  let {
    bottle,
    onplaced,
    onclose,
  }: { bottle: Bottle; onplaced: () => void; onclose: () => void } = $props();

  let storage = $state<Storage | null>(null);
  let cabinetId = $state<number | null>(null);
  let busy = $state(false);
  let message = $state("");

  api.getStorage().then(
    (c) => {
      storage = c;
      cabinetId = bottle.cabinet_id ?? (c.cabinets.length === 1 ? c.cabinets[0].id : null);
    },
    () => (message = t("load.error")),
  );

  const cabinet = $derived(storage?.cabinets.find((r) => r.id === cabinetId));

  function taken(bottles: { id: number }[]): number {
    return bottles.filter((b) => b.id !== bottle.id).length;
  }

  async function place(where: Place): Promise<void> {
    if (busy) return;
    busy = true;
    message = "";
    try {
      await api.placeBottle(bottle.id, where);
      onplaced();
    } catch (err) {
      message = errorText(err);
    } finally {
      busy = false;
    }
  }
</script>

<Sheet title={t("place.title")} {onclose}>
  {#if message}<p class="error" role="alert">{message}</p>{/if}
  {#if storage}
    {#if !storage.cabinets.length}
      <p class="muted">{t("place.nothing")}</p>
    {/if}
    {#if storage.cabinets.length}
      <div class="choices" role="group" aria-label={t("setup.cabinets")}>
        {#each storage.cabinets as r (r.id)}
          <button aria-pressed={r.id === cabinetId} onclick={() => (cabinetId = r.id)}>{cabinetLabel(r.name)}</button>
        {/each}
      </div>
    {/if}
    {#if cabinet}
      <div class="shelves" role="group" aria-label={cabinetLabel(cabinet.name)}>
        {#each cabinet.shelves as shelf (shelf.id)}
          {@const n = taken(shelf.bottles)}
          <button class:here={bottle.shelf_id === shelf.id} disabled={busy || n >= shelf.capacity} onclick={() => place({ shelf_id: shelf.id })}>
            <strong>{shelfLabel(shelf)}</strong>
            <small>{n >= shelf.capacity ? t("storage.full") : t("storage.fill", { count: n, capacity: shelf.capacity })}</small>
          </button>
        {/each}
      </div>
    {/if}
    {#if bottle.shelf_id !== null}
      <button class="quiet" onclick={() => place({ shelf_id: null })} disabled={busy}>{t("place.remove")}</button>
    {/if}
  {/if}
</Sheet>

<style>
  .choices { display: flex; flex-wrap: wrap; gap: 8px; }
  .choices button[aria-pressed="true"] { background: var(--whiskey); border-color: var(--whiskey); color: var(--whiskey-contrast); font-weight: 600; }
  .shelves { display: grid; grid-template-columns: repeat(auto-fill, minmax(110px, 1fr)); gap: 8px; }
  .shelves button { flex-direction: column; padding: 6px 8px; line-height: 1.2; overflow-wrap: anywhere; }
  .shelves small { color: var(--muted); }
  .here { border-color: var(--whiskey); border-width: 2px; }
  .quiet { background: transparent; }
</style>
