<script lang="ts">
  // Photos all around the bottle for its 3D model: shows how far to turn it before each photo.
  import { t } from "./i18n.svelte";

  let { disabled, onready }: { disabled: boolean; onready: (photos: File[]) => void } = $props();

  const ENOUGH = 8;
  const MOST = 12;

  let photos = $state.raw<{ file: File; url: string }[]>([]);
  let camera: HTMLInputElement;
  let gallery: HTMLInputElement;

  const next = $derived(photos.length + 1);
  const spots = Array.from({ length: ENOUGH }, (_, i) => i);
  const turn = $derived(((photos.length % ENOUGH) * 360) / ENOUGH);

  function add(input: HTMLInputElement): void {
    // From the gallery they come in any order; the names and times of a phone tell the right one.
    const files = [...(input.files ?? [])].sort((a, b) => a.lastModified - b.lastModified || a.name.localeCompare(b.name, undefined, { numeric: true }));
    input.value = "";
    photos = [...photos, ...files.slice(0, MOST - photos.length).map((file) => ({ file, url: URL.createObjectURL(file) }))];
  }
  function remove(at: number): void {
    URL.revokeObjectURL(photos[at].url);
    photos = photos.filter((_, i) => i !== at);
  }
  $effect(() => () => photos.forEach(({ url }) => URL.revokeObjectURL(url)));
</script>

<ol class="how">
  {#each [1, 2, 3, 4] as step (step)}<li>{t(`around.step${step}`)}</li>{/each}
</ol>

<div class="now">
  <!-- The bottle from above: the notch is its front label, the camera is below. -->
  <svg viewBox="-60 -60 120 120" aria-hidden="true">
    {#each spots as i (i)}
      <circle cx={48 * Math.sin((i * 2 * Math.PI) / ENOUGH)} cy={48 * Math.cos((i * 2 * Math.PI) / ENOUGH)} r="5" class:done={i < photos.length} class:here={i === photos.length} />
    {/each}
    <g class="bottle" style:transform="rotate({-turn}deg)">
      <circle r="30" class="glass" />
      <path d="M-20 22.4A30 30 0 0 0 20 22.4" class="label" />
      <circle r="10" class="neck" />
    </g>
  </svg>
  <p aria-live="polite">
    {#if photos.length === 0}{t("around.first")}
    {:else if photos.length < ENOUGH}{t("around.next", { n: next, count: ENOUGH })}
    {:else}{t("around.enough", { count: photos.length })}{/if}
  </p>
</div>

<div class="buttons">
  <button type="button" class:primary={photos.length < ENOUGH} onclick={() => camera.click()} disabled={disabled || photos.length >= MOST}>{t("around.take")}</button>
  <button type="button" onclick={() => gallery.click()} disabled={disabled || photos.length >= MOST}>{t("around.choose")}</button>
</div>
<input bind:this={camera} type="file" accept="image/*" capture="environment" hidden onchange={() => add(camera)} />
<input bind:this={gallery} type="file" accept="image/*" multiple hidden onchange={() => add(gallery)} />

{#if photos.length}
  <ul class="taken">
    {#each photos as { url }, i (url)}
      <li>
        <img src={url} alt={t("around.photo", { n: i + 1 })} />
        <button type="button" onclick={() => remove(i)} {disabled} aria-label={t("around.remove", { n: i + 1 })}>✕</button>
      </li>
    {/each}
  </ul>
  <button type="button" class:primary={photos.length >= ENOUGH} disabled={disabled || photos.length < ENOUGH} onclick={() => onready(photos.map(({ file }) => file))}>
    {t("around.build")}
  </button>
{/if}

<style>
  .how { margin: 0; padding-left: 1.3em; display: grid; gap: 4px; color: var(--muted); }
  .now { display: grid; grid-template-columns: 110px minmax(0, 1fr); gap: 14px; align-items: center; }
  .now p { margin: 0; font-weight: 600; }
  svg { width: 110px; height: 110px; }
  svg circle { fill: var(--border); }
  svg .done { fill: var(--whisky); }
  svg .here { fill: none; stroke: var(--whisky); stroke-width: 3; }
  .bottle { transition: transform 0.6s ease; }
  svg .glass { fill: var(--whisky-soft); stroke: var(--whisky); stroke-width: 1.5; }
  svg .neck { fill: var(--whisky); opacity: 0.5; }
  .label { fill: none; stroke: var(--whisky); stroke-width: 6; }
  .buttons { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .taken { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(64px, 1fr)); gap: 8px; }
  .taken li { position: relative; }
  img { display: block; width: 100%; aspect-ratio: 3 / 4; object-fit: cover; border-radius: 8px; }
  .taken button { position: absolute; top: 0; right: 0; min-height: 36px; width: 36px; padding: 0; border: 0; background: rgb(0 0 0 / 0.55); color: #fff; border-radius: 0 8px 0 8px; }
  @media (prefers-reduced-motion: reduce) { .bottle { transition: none; } }
</style>
