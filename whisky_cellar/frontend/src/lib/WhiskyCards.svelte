<script lang="ts">
  // Whiskies tab, cards view: a grid with a large photo per whisky.
  import type { Whisky } from "./api";
  import { finishSoon } from "./openAdvice";
  import { formatAbv, formatMl, originOf, whiskyTitle } from "./whisky";
  import { t } from "./i18n.svelte";
  import WhiskyPicture from "./WhiskyPicture.svelte";

  let { whiskies }: { whiskies: Whisky[] } = $props();

  const today = new Date();
</script>

<ul class="cards">
  {#each whiskies as whisky (whisky.id)}
    <li>
      <a href="#/whisky/{whisky.id}">
        <span class="photo"><WhiskyPicture {whisky} dot={16} /></span>
        <span class="text">
          <strong>{whisky.distillery}</strong>
          <span>{whiskyTitle(whisky)}</span>
          <small class="muted">{[formatAbv(whisky.abv), originOf(whisky)].filter(Boolean).join(" · ")}</small>
          <small class="muted">{t("list.bottles", { count: whisky.bottle_count })}</small>
          {#if whisky.open_bottle}
            <small class:soon={finishSoon(whisky, today)}>{t("list.open", { level: formatMl(whisky.open_bottle.level_ml) })}</small>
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
  a:active { background: var(--whisky-soft); }
  .photo { aspect-ratio: 3 / 4; min-width: 0; background: var(--whisky-soft); }
  .photo :global(.badge) { right: 8px; bottom: 8px; }
  .text { display: grid; gap: 2px; align-content: start; padding: 10px 12px 12px; min-width: 0; }
  .text > * { overflow-wrap: anywhere; }
  .soon { color: var(--whisky); font-weight: 600; }
</style>
