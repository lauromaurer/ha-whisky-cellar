<script lang="ts">
  import { api, type LabelSide, type WhiskeyDetail } from "./api";
  import { t } from "./i18n.svelte";
  import { toLabelJpeg } from "./image";
  import { fullWhiskeyTitle } from "./whiskey";

  /** Shows the photo of the bottle's front or back and lets the user add or replace it. */
  let {
    whiskey,
    side = "front",
    onchange,
  }: { whiskey: WhiskeyDetail; side?: LabelSide; onchange: (whiskey: WhiskeyDetail) => void } = $props();

  const url = $derived(side === "front" ? whiskey.label_url : whiskey.back_label_url);

  let input: HTMLInputElement;
  let uploading = $state(false);
  let failed = $state(false);

  async function upload(): Promise<void> {
    const file = input.files?.[0];
    input.value = ""; // allow picking the same file again
    if (!file) return;
    uploading = true;
    failed = false;
    try {
      onchange(await api.uploadLabel(whiskey.id, await toLabelJpeg(file), side));
    } catch {
      failed = true;
    } finally {
      uploading = false;
    }
  }
</script>

<!-- No `capture` attribute: iOS then offers both camera and photo library. -->
<input bind:this={input} type="file" accept="image/*" hidden onchange={upload} />

{#if url}
  <figure>
    <img src={url} alt={t(side === "front" ? "label.alt" : "label.altBack", { whiskey: fullWhiskeyTitle(whiskey) })} />
    <button class="replace" onclick={() => input.click()} disabled={uploading}>
      {uploading ? t("label.uploading") : t("label.replace")}
    </button>
  </figure>
{:else}
  <button class="add" onclick={() => input.click()} disabled={uploading}>
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M4 8h3l2-3h6l2 3h3v11H4z" /><circle cx="12" cy="13" r="3.5" />
    </svg>
    {uploading ? t("label.uploading") : t(side === "front" ? "label.add" : "label.addBack")}
  </button>
{/if}
{#if failed}<p class="error" role="alert">{t("label.error")}</p>{/if}

<style>
  figure { margin: 0; position: relative; }
  img { display: block; width: 100%; height: 260px; object-fit: contain; background: var(--bg); border-radius: 12px; }
  .replace {
    position: absolute; right: 8px; bottom: 8px; min-height: 40px; padding: 0 12px; font-size: 0.9rem;
    background: color-mix(in srgb, var(--surface) 88%, transparent);
  }
  .add { width: 100%; min-height: 96px; gap: 10px; border-style: dashed; color: var(--muted); background: var(--bg); }
  .add svg { width: 28px; height: 28px; flex: none; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linejoin: round; }
  .error { margin: 0; }
</style>
