<script module lang="ts">
  import type { Dram, DramNotes } from "./api";

  export const notesOf = ({ water_drops, drunk_abv, rating, nose, palate, finish, note }: Dram): DramNotes => ({
    water_drops, drunk_abv, rating, nose, palate, finish, note,
  });
</script>

<script lang="ts">
  // What a dram tasted like: stars, water, nose, palate, finish and a note. All optional.
  import { t } from "./i18n.svelte";
  import StarRating from "./StarRating.svelte";
  import WaterFields from "./WaterFields.svelte";

  let { notes = $bindable(), ml, abv }: { notes: DramNotes; ml: number; abv: number | null } = $props();

  const TEXTS = ["nose", "palate", "finish", "note"] as const;
</script>

<div class="stars"><StarRating value={notes.rating} size={34} onchange={(value) => (notes.rating = value)} /></div>
<WaterFields bind:drops={notes.water_drops} bind:drunkAbv={notes.drunk_abv} {ml} {abv} />
{#each TEXTS as field (field)}
  <label>{t(`dram.${field}`)}
    <input bind:value={notes[field]} maxlength="1000" placeholder={t(`dram.${field}Hint`)} autocomplete="off" />
  </label>
{/each}

<style>
  .stars { display: flex; justify-content: center; }
</style>
