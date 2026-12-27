<script lang="ts">
  // A whiskey in the lists: its photo with the type as a dot, or without a photo a drawn bottle in the
  // colour of its type. Fills the box it is put in.
  import type { Whiskey } from "./api";
  import BottleSilhouette from "./BottleSilhouette.svelte";
  import TypeDot from "./TypeDot.svelte";

  let { whiskey, dot = 14 }: { whiskey: Whiskey; dot?: number } = $props();

  const drawn = $derived({
    type: whiskey.type,
    look: whiskey.look,
    size_ml: whiskey.open_bottle?.size_ml ?? 1,
    level_ml: whiskey.open_bottle?.level_ml ?? 1,
    state: whiskey.open_bottle ? ("open" as const) : ("sealed" as const),
    keep_sealed: false,
  });
</script>

<span class="picture">
  {#if whiskey.label_url}
    <img src={whiskey.label_url} alt="" loading="lazy" decoding="async" />
    <span class="badge"><TypeDot type={whiskey.type} size={dot} /></span>
  {:else}
    <span class="drawn"><BottleSilhouette bottle={drawn} /></span>
  {/if}
</span>

<style>
  .picture { position: relative; display: block; width: 100%; height: 100%; }
  img { display: block; width: 100%; height: 100%; object-fit: cover; border-radius: inherit; }
  .badge { position: absolute; right: -4px; bottom: -4px; display: flex; border: 2px solid var(--surface); border-radius: 50%; }
  .drawn { position: absolute; inset: 6%; display: grid; }
  .drawn :global(svg) { width: 100%; height: 100%; min-height: 0; }
</style>
