<script lang="ts">
  import { api, type Whisky, type WhiskyType } from "../lib/api";
  import { cellar } from "../lib/cellarRevision.svelte";
  import { t } from "../lib/i18n.svelte";
  import { inState, matchesPlace, matchesSmoke, placesOf, type SmokeFilter, type StateFilter } from "../lib/listFilter";
  import ListToolbar from "../lib/ListToolbar.svelte";
  import { finishSoon } from "../lib/openAdvice";
  import { go } from "../lib/router.svelte";
  import { formatAbv, formatMl, originOf, whiskyTitle } from "../lib/whisky";
  import WhiskyCards from "../lib/WhiskyCards.svelte";
  import WhiskyPicture from "../lib/WhiskyPicture.svelte";
  import WhiskyTable from "../lib/WhiskyTable.svelte";
  import { listView } from "../lib/whiskyView.svelte";

  let whiskies = $state.raw<Whisky[]>([]);
  let toReview = $state(0);
  // Bottles (not entries) waiting in quick capture.
  api.listCaptures().then((c) => (toReview = c.reduce((sum, x) => sum + x.count, 0)), () => (toReview = 0));
  let q = $state("");
  let type = $state<WhiskyType | null>(null);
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
  async function load(query: string, filter: WhiskyType | null): Promise<void> {
    const request = ++latest;
    try {
      const found = await api.listWhiskies(query, filter);
      if (request !== latest) return;
      whiskies = found;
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

  const places = $derived(placesOf(whiskies, place));
  const shown = $derived(whiskies.filter((w) => inState(w, bottleState, today) && matchesSmoke(w, smoke) && matchesPlace(w, place)));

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
  <p class="muted summary">{t("list.summary", { whiskies: shown.length, bottles })}</p>
  {#if listView.current === "3d"}
    <!-- Loaded only when shown: the 3D part is large. -->
    {#await import("../lib/BottleFlow.svelte")}
      <p class="muted empty">{t("list.loading3d")}</p>
    {:then { default: BottleFlow }}
      <BottleFlow whiskies={shown} onselect={(id) => go(`/whisky/${id}`)} />
    {:catch}
      <WhiskyCards whiskies={shown} />
    {/await}
  {:else if listView.current === "cards"}
    <WhiskyCards whiskies={shown} />
  {:else if listView.current === "table"}
    <WhiskyTable whiskies={shown} />
  {:else}
    <ul class="whiskies">
      {#each shown as whisky (whisky.id)}
        <li>
          <a href="#/whisky/{whisky.id}">
            <span class="thumb"><WhiskyPicture {whisky} /></span>
            <span class="text">
              <strong>{whisky.distillery}</strong>
              <span>{whiskyTitle(whisky)}</span>
              <small class="muted">{[formatAbv(whisky.abv), originOf(whisky)].filter(Boolean).join(" · ")}</small>
            </span>
            <span class="count">
              {t("list.bottles", { count: whisky.bottle_count })}
              {#if whisky.open_bottle}
                <small class:soon={finishSoon(whisky, today)}>{t("list.open", { level: formatMl(whisky.open_bottle.level_ml) })}</small>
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
    background: var(--whisky-soft); border: 1px solid var(--whisky); color: inherit;
    text-decoration: none; font-weight: 600;
  }
  .summary { font-size: 0.9rem; margin: 0 0 8px; }
  .whiskies { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }
  .whiskies a {
    display: flex; align-items: center; gap: 14px;
    padding: 12px 16px; min-height: 64px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    color: inherit; text-decoration: none;
  }
  .whiskies a:active { background: var(--whisky-soft); }
  .thumb { width: 48px; height: 60px; flex: none; border-radius: 8px; }
  .thumb :global(.picture) { border-radius: inherit; }
  .text { display: grid; flex: 1; min-width: 0; }
  .text > * { overflow-wrap: anywhere; }
  .count { display: grid; justify-items: end; font-variant-numeric: tabular-nums; color: var(--muted); white-space: nowrap; }
  .soon { color: var(--whisky); font-weight: 600; }
  .empty { text-align: center; padding: 48px 0; display: grid; gap: 16px; justify-items: center; }
</style>
