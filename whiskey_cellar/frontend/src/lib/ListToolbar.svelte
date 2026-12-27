<script lang="ts">
  // The Whiskeys tab's search, view switch and filters: type, open or sealed, smokiness, country/region.
  import type { WhiskeyType } from "./api";
  import { t } from "./i18n.svelte";
  import { SMOKE_FILTERS, STATE_FILTERS, type Place, type SmokeFilter, type StateFilter } from "./listFilter";
  import TypeDot from "./TypeDot.svelte";
  import { WHISKEY_TYPES } from "./types";
  import { listView, setListView, WHISKEY_VIEWS } from "./whiskeyView.svelte";

  interface Props {
    q: string;
    type: WhiskeyType | null;
    state: StateFilter | null;
    smoke: SmokeFilter | null;
    place: Place;
    places: { country: string; regions: string[] }[];
  }
  let {
    q = $bindable(), type = $bindable(), state = $bindable(), smoke = $bindable(), place = $bindable(), places,
  }: Props = $props();
</script>

<div class="toolbar">
  <div class="search-row">
    <input type="search" placeholder={t("list.search")} bind:value={q} aria-label={t("list.search")} />
    <div class="views" role="group" aria-label={t("view.label")}>
      {#each WHISKEY_VIEWS as view (view)}
        <button
          aria-pressed={listView.current === view}
          onclick={() => setListView(view)}
          title={t(`view.${view}`)}
          aria-label={t(`view.${view}`)}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            {#if view === "3d"}
              <path d="M12 3.5 19.5 7.7v8.6L12 20.5 4.5 16.3V7.7Z M4.5 7.7 12 12l7.5-4.3 M12 12v8.5" />
            {:else if view === "list"}
              <path d="M4 6h16M4 12h16M4 18h16" />
            {:else if view === "cards"}
              <rect x="4" y="4" width="7" height="7" rx="1.5" /><rect x="13" y="4" width="7" height="7" rx="1.5" />
              <rect x="4" y="13" width="7" height="7" rx="1.5" /><rect x="13" y="13" width="7" height="7" rx="1.5" />
            {:else}
              <rect x="4" y="5" width="16" height="14" rx="1.5" /><path d="M4 10h16M4 14.5h16M10 10v9" />
            {/if}
          </svg>
        </button>
      {/each}
    </div>
  </div>
  <div class="chips" role="group">
    <button class="chip" aria-pressed={type === null} onclick={() => (type = null)}>{t("list.all")}</button>
    {#each WHISKEY_TYPES as s (s)}
      <button class="chip" aria-pressed={type === s} onclick={() => (type = type === s ? null : s)}>
        <TypeDot type={s} size={12} />{t(`type.${s}`)}
      </button>
    {/each}
  </div>
  <div class="chips">
    {#each STATE_FILTERS as f (f)}
      <button class="chip" aria-pressed={state === f} onclick={() => (state = state === f ? null : f)}>{t(`list.state.${f}`)}</button>
    {/each}
    <select class:active={smoke !== null} bind:value={smoke} aria-label={t("field.smokiness")}>
      <option value={null}>{t("smoke.all")}</option>
      {#each SMOKE_FILTERS as f (f)}<option value={f}>{t(`smoke.${f}`)}</option>{/each}
    </select>
    {#if places.length}
      <select class:active={place !== ""} bind:value={place} aria-label={t("place.label")}>
        <option value="">{t("place.all")}</option>
        {#each places as p (p.country)}
          <optgroup label={p.country}>
            <option value={p.country}>{t("place.wholeCountry", { country: p.country })}</option>
            {#each p.regions as region (region)}
              <option value={`${p.country}\t${region}`}>{region}</option>
            {/each}
          </optgroup>
        {/each}
      </select>
    {/if}
  </div>
</div>

<style>
  .toolbar { display: grid; gap: 12px; margin-bottom: 16px; }
  .search-row { display: flex; gap: 10px; align-items: center; }
  .search-row input { flex: 1; min-width: 0; }
  .views { display: flex; flex: none; border: 1px solid var(--border); border-radius: 12px; overflow: hidden; }
  .views button {
    border: none; border-radius: 0; min-width: 42px; min-height: 46px; padding: 0 9px;
    display: grid; place-items: center; background: var(--surface);
  }
  .views button + button { border-left: 1px solid var(--border); }
  .views button[aria-pressed="true"] { background: var(--whiskey-soft); }
  .views svg { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
  .chips { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 2px; scrollbar-width: none; }
  @media (min-width: 640px) { .chips { flex-wrap: wrap; } }
  .chip {
    display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; min-height: 40px; border-radius: 20px; padding: 0 14px;
  }
  .chip[aria-pressed="true"] { border-color: var(--whiskey); background: var(--whiskey-soft); font-weight: 600; }
  select { flex: none; width: auto; min-height: 40px; border-radius: 20px; padding: 0 14px; }
  select.active { border-color: var(--whiskey); background: var(--whiskey-soft); font-weight: 600; }
</style>
