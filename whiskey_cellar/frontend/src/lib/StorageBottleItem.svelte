<script lang="ts">
  // One Bottle in a storage card: drawn with its level, its name, and whether it is sealed or open.
  import type { Snippet } from "svelte";
  import type { ListedBottle } from "./api";
  import BottleSilhouette from "./BottleSilhouette.svelte";
  import { t } from "./i18n.svelte";
  import LevelBar from "./LevelBar.svelte";
  import OpenBadge from "./OpenBadge.svelte";
  import { formatMl, whiskeyTitle } from "./whiskey";

  let { bottle, actions }: { bottle: ListedBottle; actions?: Snippet } = $props();
</script>

<div class="item">
  <div class="whiskey">
    <span class="drawing"><BottleSilhouette {bottle} /></span>
    <span class="text">
      <strong>{bottle.distillery}</strong>
      {#if whiskeyTitle(bottle)}<span>{whiskeyTitle(bottle)}</span>{/if}
      {#if bottle.state === "open"}
        <LevelBar {bottle} />
        <span class="badge"><OpenBadge open_months={bottle.open_months} {bottle} /></span>
      {:else}
        <small class="muted">{[formatMl(bottle.size_ml), t(bottle.keep_sealed ? "storage.keepSealed" : "storage.sealed"), bottle.bottle_number].filter(Boolean).join(" · ")}</small>
      {/if}
    </span>
  </div>
  {#if actions}<div class="actions">{@render actions()}</div>{/if}
</div>

<style>
  .item {
    display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; padding: 12px;
    background: var(--bg); border: 1px solid var(--border); border-radius: 14px;
  }
  .whiskey { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .drawing { flex: none; width: 40px; height: 76px; }
  .text { display: grid; gap: 2px; flex: 1; min-width: 0; }
  .text > strong, .text > span, .text > small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .badge:empty { display: none; }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; }
  .actions :global(> *) { flex: 1 1 auto; padding: 0 10px; font-size: 0.95rem; white-space: nowrap; }
</style>
