<script lang="ts">
  import { api, type Whiskey, type WhiskeyType } from "../lib/api";
  import { cellar } from "../lib/cellarRevision.svelte";
  import { t } from "../lib/i18n.svelte";
  import { inState, matchesPlace, matchesSmoke, placesOf, type SmokeFilter, type StateFilter } from "../lib/listFilter";
  import ListToolbar from "../lib/ListToolbar.svelte";
  import { finishSoon } from "../lib/openAdvice";
  import { go } from "../lib/router.svelte";
  import { formatAbv, formatMl, originOf, whiskeyTitle } from "../lib/whiskey";
  import WhiskeyCards from "../lib/WhiskeyCards.svelte";
  import WhiskeyPicture from "../lib/WhiskeyPicture.svelte";
  import WhiskeyTable from "../lib/WhiskeyTable.svelte";
  import { listView } from "../lib/whiskeyView.svelte";

  let whiskeys = $state.raw<Whiskey[]>([]);
  let toReview = $state(0);
  // Bottles (not entries) waiting in quick capture.
  api.listCaptures().then((c) => (toReview = c.reduce((sum, x) => sum + x.count, 0)), () => (toReview = 0));
  let q = $state("");
  let type = $state<WhiskeyType | null>(null);
  let loaded = $state(false);
  let failed = $state(false);

  // Reload whenever search or type change, or bottles from outside this page; a short delay avoids one request per keystroke.
  $effect(() => {
    void cellar.revision;
    const query = q;
    const filter = type;
    const timer = setTimeout(() => load(query, filter), query ? 200 : 0);
    return () => clearTimeout(timer);
  });

  let latest = 0; // only the newest request counts
  async function load(query: string, filter: WhiskeyType | null): Promise<void> {
    const request = ++latest;
    try {
      const found = await api.listWhiskeys(query, filter);
      if (request !== latest) return;
      whiskeys = found;
      failed = false;
    } catch {
      if (request !== latest) return;
      failed = true;
    }
    loaded = true;
  }

  // The other filters work in the browser, on what the server sent.
  let bottleState = $state<StateFilter | null>(null);
  let smoke = $state<SmokeFilter | null>(null);
  /** "" = everywhere, "Schottland" = a country, "Schottland\tIslay" = a region in it. */
  let place = $state("");
  const today = new Date();

  const places = $derived(placesOf(whiskeys, place));
  const shown = $derived(whiskeys.filter((w) => inState(w, bottleState, today) && matchesSmoke(w, smoke) && matchesPlace(w, place)));

  const bottles = $derived(shown.reduce((sum, w) => sum + w.bottle_count, 0));
  const filtering = $derived(q !== "" || type !== null || bottleState !== null || smoke !== null || place !== "");
</script>

{#if toReview}
  <a class="review" href="#/captures">📷 {t("captures.banner", { count: toReview })} ›</a>
{/if}

<ListToolbar bind:q bind:type bind:state={bottleState} bind:smoke bind:place {places} />

{#if failed}
  <p class="error" role="alert">
    {t("load.error")} <button class="link" onclick={() => load(q, type)}>{t("load.retry")}</button>
  </p>
{:else if loaded && shown.length === 0}
  <div class="empty">
    <p class="muted">{filtering ? t("list.emptyFiltered") : t("list.empty")}</p>
    {#if !filtering}<a class="button primary" href="#/add">{t("list.addFirst")}</a>{/if}
  </div>
{:else if shown.length}
  <p class="muted summary">{t("list.summary", { whiskeys: shown.length, bottles })}</p>
  {#if listView.current === "3d"}
    <!-- Loaded only when shown: the 3D part is large. -->
    {#await import("../lib/BottleFlow.svelte")}
      <p class="muted empty">{t("list.loading3d")}</p>
    {:then { default: BottleFlow }}
      <BottleFlow whiskeys={shown} onselect={(id) => go(`/whiskey/${id}`)} />
    {:catch}
      <WhiskeyCards whiskeys={shown} />
    {/await}
  {:else if listView.current === "cards"}
    <WhiskeyCards whiskeys={shown} />
  {:else if listView.current === "table"}
    <WhiskeyTable whiskeys={shown} />
  {:else}
    <ul class="whiskeys">
      {#each shown as whiskey (whiskey.id)}
        <li>
          <a href="#/whiskey/{whiskey.id}">
            <span class="thumb"><WhiskeyPicture {whiskey} /></span>
            <span class="text">
              <strong>{whiskey.distillery}</strong>
              <span>{whiskeyTitle(whiskey)}</span>
              <small class="muted">{[formatAbv(whiskey.abv), originOf(whiskey)].filter(Boolean).join(" · ")}</small>
            </span>
            <span class="count">
              {t("list.bottles", { count: whiskey.bottle_count })}
              {#if whiskey.open_bottle}
                <small class:soon={finishSoon(whiskey, today)}>{t("list.open", { level: formatMl(whiskey.open_bottle.level_ml) })}</small>
              {/if}
            </span>
          </a>
        </li>
      {/each}
    </ul>
  {/if}
{/if}

<style>
  .review {
    display: block; margin-bottom: 14px; padding: 14px 16px; border-radius: 14px;
    background: var(--whiskey-soft); border: 1px solid var(--whiskey); color: inherit;
    text-decoration: none; font-weight: 600;
  }
  .summary { font-size: 0.9rem; margin: 0 0 8px; }
  .whiskeys { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }
  .whiskeys a {
    display: flex; align-items: center; gap: 14px;
    padding: 12px 16px; min-height: 64px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    color: inherit; text-decoration: none;
  }
  .whiskeys a:active { background: var(--whiskey-soft); }
  .thumb { width: 48px; height: 60px; flex: none; border-radius: 8px; }
  .thumb :global(.picture) { border-radius: inherit; }
  .text { display: grid; flex: 1; min-width: 0; }
  .text > * { overflow-wrap: anywhere; }
  .count { display: grid; justify-items: end; font-variant-numeric: tabular-nums; color: var(--muted); white-space: nowrap; }
  .soon { color: var(--whiskey); font-weight: 600; }
  .empty { text-align: center; padding: 48px 0; display: grid; gap: 16px; justify-items: center; }
</style>
