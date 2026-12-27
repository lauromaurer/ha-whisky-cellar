<script lang="ts">
  // One Whiskey in a list of Bottles or tastings: photo, distillery, name and a small line; links to it.
  import type { WhiskeyBrief } from "./api";
  import TypeDot from "./TypeDot.svelte";
  import { whiskeyTitle } from "./whiskey";

  interface Props {
    whiskey: Pick<WhiskeyBrief, "distillery" | "name" | "age_years" | "type" | "label_url"> & { whiskey_id: number };
    /** The small line below, e.g. "Geleert am … von …". */
    note: string;
  }
  let { whiskey, note }: Props = $props();
</script>

<a class="whiskey" href="#/whiskey/{whiskey.whiskey_id}">
  {#if whiskey.label_url}
    <span class="thumb">
      <img src={whiskey.label_url} alt="" loading="lazy" decoding="async" />
      <span class="badge"><TypeDot type={whiskey.type} size={14} /></span>
    </span>
  {:else}
    <span class="thumb none"><TypeDot type={whiskey.type} size={18} /></span>
  {/if}
  <span class="text">
    <strong>{whiskey.distillery}</strong>
    {#if whiskeyTitle(whiskey)}<span>{whiskeyTitle(whiskey)}</span>{/if}
    <small class="muted">{note}</small>
  </span>
</a>

<style>
  .whiskey { display: flex; align-items: center; gap: 14px; color: inherit; text-decoration: none; min-width: 0; }
  .thumb { position: relative; width: 48px; height: 48px; flex: none; display: grid; place-items: center; }
  .thumb img { width: 48px; height: 48px; object-fit: cover; border-radius: 8px; }
  .badge { position: absolute; right: -4px; bottom: -4px; display: flex; border: 2px solid var(--surface); border-radius: 50%; }
  .text { display: grid; flex: 1; min-width: 0; }
  .text > strong, .text > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
