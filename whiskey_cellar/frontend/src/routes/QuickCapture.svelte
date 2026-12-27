<script lang="ts">
  import { onDestroy } from "svelte";
  import { api, type Capture } from "../lib/api";
  import BottlesPicker, { oneBottle } from "../lib/BottlesPicker.svelte";
  import { stillReading } from "../lib/captures";
  import { ai } from "../lib/aiStatus.svelte";
  import { t } from "../lib/i18n.svelte";
  import { toLabelJpeg } from "../lib/image";
  import { queue, send, sendAgain, uploads, type Photo } from "../lib/quickQueue.svelte";
  import { go } from "../lib/router.svelte";

  /**
   * Quick capture at the cabinet: photos, quantity, next whiskey. The AI reads in the
   * background. "Next whiskey" opens the camera within the same tap (iOS only allows
   * that during a tap) and sends the previous one in the background.
   */

  let camera: HTMLInputElement;
  let backCamera: HTMLInputElement;
  let front = $state<Photo | null>(null);
  let back = $state<Photo | null>(null);
  let bottles = $state(oneBottle());
  let finishing = $state(false);
  let mounted = true;
  onDestroy(() => (mounted = false));
  let pending = $state<Capture[]>([]);

  const reading = $derived(pending.filter(stillReading).length);

  async function refreshPending(): Promise<void> {
    try {
      pending = await api.listCaptures();
    } catch {
      // the counter is only informative
    }
  }
  $effect(() => {
    void queue.sent; // at the start and after each upload
    refreshPending();
  });
  $effect(() => {
    const timer = setInterval(refreshPending, 4000);
    return () => clearInterval(timer);
  });

  function take(input: HTMLInputElement): Photo | null {
    const file = input.files?.[0];
    input.value = "";
    if (!file) return null;
    return { url: URL.createObjectURL(file), jpeg: toLabelJpeg(file) };
  }

  /** Take the current entry off the screen and send it in the background. */
  function handOver(): void {
    if (!front) return;
    send({ front, back, bottles });
    front = null;
    back = null;
    bottles = oneBottle();
  }

  function next(): void {
    handOver();
    camera.click(); // synchronously, still inside the tap
  }

  /** Go on to checking once everything is sent; whatever could not be sent keeps the user here. */
  async function done(): Promise<void> {
    handOver();
    finishing = true;
    await uploads.finished();
    finishing = false;
    if (mounted && !queue.unsent.length && !front) go("/captures");
  }
</script>

<input bind:this={camera} type="file" accept="image/*" capture="environment" hidden onchange={() => (front = take(camera))} />
<input bind:this={backCamera} type="file" accept="image/*" capture="environment" hidden onchange={() => (back = take(backCamera))} />

{#if !ai.enabled}
<section class="card quick">
  <h2>{t("aiOff.title")}</h2>
  <p>{t("aiOff.text")}</p>
  <a class="button" href="#/add">{t("capture.withoutPhoto")}</a>
</section>
{:else}
<section class="card quick">
  <h2>{t("quick.title")}</h2>
  <p class="muted status" aria-live="polite">{t("quick.counter", { captured: queue.sent, reading })}</p>

  {#if queue.unsent.length}
    <div class="unsent" role="alert">
      <p>{t("quick.unsent", { count: queue.unsent.length })}</p>
      <button onclick={sendAgain}>{t("quick.sendAgain")}</button>
    </div>
  {/if}

  {#if finishing}
    <p class="muted" role="status">{t("quick.sending")}</p>
  {:else if !front}
    <button class="primary shoot" onclick={() => camera.click()}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8h3l2-3h6l2 3h3v11H4z" /><circle cx="12" cy="13" r="3.5" /></svg>
      {t("capture.photo")}
    </button>
    <p class="muted">{t("quick.hint")}</p>
    {#if pending.length}
      <a class="button" href="#/captures">{t("quick.toReview", { count: pending.length })}</a>
    {/if}
  {:else}
    <div class="photos">
      <img class="preview" src={front.url} alt="" />
      {#if back}<img class="preview back" src={back.url} alt="" />{/if}
    </div>
    {#if !back}
      <button class="back-photo" onclick={() => backCamera.click()}>+ {t("capture.backLabel")}</button>
    {/if}

    <BottlesPicker bind:bottles brief />

    <button class="primary big" onclick={next}>{t("form.next")}</button>
    <button onclick={done}>{t("quick.done")}</button>
  {/if}
</section>
{/if}

<style>
  .quick { display: grid; gap: 14px; }
  h2 { margin: 0; }
  .status { margin: -8px 0 0; font-variant-numeric: tabular-nums; }
  .shoot { min-height: 140px; font-size: 1.25rem; gap: 12px; }
  .shoot svg { width: 40px; height: 40px; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linejoin: round; }
  .photos { display: flex; gap: 8px; }
  .preview { flex: 1; min-width: 0; max-height: 240px; object-fit: contain; border-radius: 12px; background: var(--bg); }
  .preview.back { flex: 0 0 35%; }
  .back-photo { border-style: dashed; }
  .big { min-height: 64px; font-size: 1.15rem; }
  .unsent { display: grid; gap: 8px; padding: 12px; border: 1px solid var(--fail); border-radius: 12px; color: var(--fail); }
  .unsent p { margin: 0; }
</style>
