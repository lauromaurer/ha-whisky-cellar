<script lang="ts">
  // Whiskeys tab, cards view: a grid with a large photo per whiskey.
  import type { Whiskey } from "./api";
  import { finishSoon } from "./openAdvice";
  import { formatAbv, formatMl, originOf, whiskeyTitle } from "./whiskey";
  import { t } from "./i18n.svelte";
  import WhiskeyPicture from "./WhiskeyPicture.svelte";

  let { whiskeys }: { whiskeys: Whiskey[] } = $props();

  const today = new Date();
</script>

<ul class="cards">
  {#each whiskeys as whiskey (whiskey.id)}
    <li>
      <a href="#/whiskey/{whiskey.id}">
        <span class="photo"><WhiskeyPicture {whiskey} dot={16} /></span>
        <span class="text">
          <strong>{whiskey.distillery}</strong>
          <span>{whiskeyTitle(whiskey)}</span>
          <small class="muted">{[formatAbv(whiskey.abv), originOf(whiskey)].filter(Boolean).join(" · ")}</small>
          <small class="muted">{t("list.bottles", { count: whiskey.bottle_count })}</small>
          {#if whiskey.open_bottle}
            <small class:soon={finishSoon(whiskey, today)}>{t("list.open", { level: formatMl(whiskey.open_bottle.level_ml) })}</small>
          {/if}
        </span>
      </a>
    </li>
  {/each}
</ul>

<style>
  .cards {
    list-style: none; padding: 0; margin: 0;
    display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  }
  a {
    display: grid; grid-template-rows: auto 1fr; height: 100%; overflow: hidden; color: inherit; text-decoration: none;
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
  }
  a:active { background: var(--whiskey-soft); }
  .photo { aspect-ratio: 3 / 4; min-width: 0; background: var(--whiskey-soft); }
  .photo :global(.badge) { right: 8px; bottom: 8px; }
  .text { display: grid; gap: 2px; align-content: start; padding: 10px 12px 12px; min-width: 0; }
  .text > * { overflow-wrap: anywhere; }
  .soon { color: var(--whiskey); font-weight: 600; }
</style>
