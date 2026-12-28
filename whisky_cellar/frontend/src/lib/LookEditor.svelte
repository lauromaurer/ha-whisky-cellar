<script lang="ts">
  import { ai } from "./aiStatus.svelte";
  import { api, ApiError, type BottleLook, type Crop, type WhiskyDetail } from "./api";
  import Bottle3D from "./Bottle3D.svelte";
  import { DEFAULT_LOOKS, lookOf, tidyLook } from "./bottleShape";
  import CropPicker from "./CropPicker.svelte";
  import { t } from "./i18n.svelte";
  import { toMeasuringJpeg } from "./image";
  import PhotosAround from "./PhotosAround.svelte";
  import Sheet from "./Sheet.svelte";
  import { whiskyTitle } from "./whisky";

  /** Change how a whisky's bottle looks: by hand, or let the AI build it from the photos. */
  let { whisky, onsaved, onclose }: { whisky: WhiskyDetail; onsaved: (whisky: WhiskyDetail) => void; onclose: () => void } = $props();

  const POLL_MS = 3000;
  const MAX_POLLS = 160; // two AI calls of up to 3 minutes, and measuring photos on a small computer

  type Shape = Pick<BottleLook, "section" | "body_width" | "shoulder_height" | "neck_height" | "neck_width" | "shoulder_round">;
  const shape = (section: Shape["section"], body_width: number, shoulder_height: number, neck_height: number, neck_width: number, shoulder_round: number): Shape =>
    ({ section, body_width, shoulder_height, neck_height, neck_width, shoulder_round });
  const SHAPES: Record<string, Shape> = {
    classic: shape("round", 0.29, 0.62, 0.74, 0.105, 0.85),
    slim: shape("round", 0.23, 0.66, 0.78, 0.09, 0.7),
    stout: shape("round", 0.42, 0.45, 0.66, 0.12, 0.95),
    sloping: shape("round", 0.31, 0.45, 0.78, 0.1, 0.2),
    square: shape("square", 0.27, 0.66, 0.76, 0.105, 0.6),
    decanter: shape("square", 0.4, 0.5, 0.64, 0.13, 0.8),
  };
  const SLIDERS = [
    ["body_width", 0.2, 0.7], ["shoulder_height", 0.35, 0.85], ["neck_height", 0.38, 0.92], ["neck_width", 0.08, 0.3], ["shoulder_round", 0, 1],
  ] as const;
  const LABEL_SLIDERS = [["label_bottom", 0.03, 0.8], ["label_top", 0.08, 0.9], ["label_wrap", 0.2, 1]] as const;
  const GLASSES: BottleLook["glass"][] = ["clear", "green", "brown", "blue", "black"];
  const CAPS: BottleLook["cap"][] = ["cork", "screw", "wax"];
  const LIQUIDS = ["#e6bb5a", "#d6962f", "#c8791e", "#b8601f", "#97421a", "#6e2a12"];
  const FIRST_CROP: Crop = { left: 0.2, top: 0.25, right: 0.8, bottom: 0.75 };
  const start = () => lookOf(whisky);

  let look = $state(start());
  let building = $state(isPending());
  let saving = $state(false);
  let message = $state("");
  let link = $state("");
  let way = $state<"around" | "">("");
  let around = $state(false);

  function isPending(): boolean {
    return whisky.look_status === "pending";
  }

  const sides = $derived([
    { crop: "front_crop", url: whisky.label_url, label: "look.frontPhoto" },
    { crop: "back_crop", url: whisky.back_label_url, label: "look.backPhoto" },
  ] as const);
  const colour = (value: string): boolean => /^#[0-9a-f]{6}$/i.test(value);

  function change(part: Partial<BottleLook>): void {
    look = tidyLook({ ...look, ...part });
  }

  /** Start one of the ways to a new bottle; the answer comes in the background. */
  async function begin(work: () => Promise<WhiskyDetail>, how: "around" | "" = ""): Promise<void> {
    message = "";
    way = how;
    building = true;
    try {
      onsaved(await work());
      link = "";
    } catch (error) {
      building = false;
      const reason = error instanceof ApiError ? error.detail : "";
      message = t(reason === "no_product_picture" || reason === "no_photo" ? `look.error.${reason}` : "look.status.failed");
    }
  }
  const build = () => begin(() => api.requestLook(whisky.id));
  const useLink = () => begin(() => api.useProductLink(whisky.id, link.trim()));
  function useFile(event: Event & { currentTarget: HTMLInputElement }): void {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = "";
    if (file) void begin(() => api.useProductPicture(whisky.id, file));
  }
  /** Photos already uploaded; sent again as they are after the daily limit or a lost connection. */
  let sent = new Map<File, string>();
  const useAround = (photos: File[]) =>
    begin(async () => {
      for (const photo of photos) if (!sent.has(photo)) sent.set(photo, await api.uploadDraft(await toMeasuringJpeg(photo)));
      return api.usePhotosAround(whisky.id, photos.map((photo) => sent.get(photo)!));
    }, "around");
  const host = (url: string): string => {
    try {
      return new URL(url).hostname.replace(/^www\./, "");
    } catch {
      return "";
    }
  };
  /** Only web addresses become links. */
  const page = $derived(look.model && /^https?:\/\//.test(look.model.source) ? look.model.source : "");

  // While the AI builds the bottle, look every few seconds whether it is done.
  $effect(() => {
    if (!building) return;
    let polls = 0;
    const timer = setInterval(async () => {
      polls += 1;
      try {
        const fresh = await api.getWhisky(whisky.id);
        if (fresh.look_status === "pending" && polls < MAX_POLLS) return;
        building = false;
        if (fresh.look_status !== "limit") sent = new Map(); // the backend has thrown them away
        if (fresh.look_status === "ok") {
          look = lookOf(fresh);
          if (!look.model) message = t("around.better");
          else around = false;
        } else if (fresh.look_status === "failed" && way === "around") message = t("around.failed");
        else message = t(`look.status.${fresh.look_status === "limit" || fresh.look_status === "unavailable" ? fresh.look_status : "failed"}`);
        onsaved(fresh);
      } catch {
        if (polls >= MAX_POLLS) {
          building = false;
          message = t("look.status.failed");
        }
      }
    }, POLL_MS);
    return () => clearInterval(timer);
  });

  async function save(): Promise<void> {
    saving = true;
    message = "";
    const standard = JSON.stringify(tidyLook(look)) === JSON.stringify(DEFAULT_LOOKS[whisky.type]);
    try {
      onsaved(await api.saveLook(whisky.id, standard ? null : $state.snapshot(look)));
      onclose();
    } catch {
      message = t("look.saveFailed");
    } finally {
      saving = false;
    }
  }
</script>

{#snippet slider([field, min, max]: readonly [(typeof SLIDERS | typeof LABEL_SLIDERS)[number][0], number, number])}
  <label>
    {t(`look.${field}`)}
    <input type="range" {min} {max} step="0.005" value={look[field]} oninput={(event) => change({ [field]: event.currentTarget.valueAsNumber })} />
  </label>
{/snippet}

{#snippet picker(field: "liquid" | "cap_colour" | "label_colour")}
  <label class="colour">
    {t(`look.${field}`)}
    <input type="color" value={look[field]} oninput={(event) => { if (colour(event.currentTarget.value)) change({ [field]: event.currentTarget.value }); }} />
  </label>
{/snippet}

<Sheet title={t("look.title")} {onclose}>
  <div class="preview">
    <Bottle3D
      {look} frontUrl={whisky.label_url} backUrl={whisky.back_label_url} fraction={0.65} height={200}
      text={{ top: whisky.distillery, main: whiskyTitle(whisky) || whisky.distillery }}
    />
  </div>

  {#if message}<p class="error" role="alert">{message}</p>{/if}
  {#if ai.enabled}
    <button onclick={build} disabled={building || saving}>{building ? t("look.building") : t("look.build")}</button>
  {/if}

  <fieldset disabled={building || saving}>
    <legend>{t("look.product")}</legend>
    <p class="muted">{t("look.productHint")}</p>
    <form class="address" onsubmit={(event) => (event.preventDefault(), useLink())}>
      <input type="url" bind:value={link} placeholder="https://…" aria-label={t("look.productLink")} />
      <button type="submit" disabled={!link.trim()}>{t("look.useLink")}</button>
    </form>
    <label class="file">
      {t("look.productFile")}
      <input type="file" accept="image/png,image/jpeg,image/webp" onchange={useFile} />
    </label>
    {#if look.model}
      {#if page}<p class="muted">{t("look.source")} <a href={page} target="_blank" rel="noopener noreferrer">{host(page)}</a></p>{/if}
      <button type="button" onclick={() => change({ model: null })}>{t(look.model.around ? "around.without" : "look.withoutProduct")}</button>
    {/if}
  </fieldset>

  {#if ai.enabled}
    <fieldset disabled={building || saving}>
      <legend>{t("around.title")}</legend>
      {#if around}
        <PhotosAround disabled={building || saving} onready={useAround} />
      {:else}
        <p class="muted">{t("around.hint")}</p>
        <button type="button" onclick={() => (around = true)}>{t("around.start")}</button>
      {/if}
    </fieldset>
  {/if}

  {#if !look.model}
  <fieldset disabled={building}>
    <legend>{t("look.shape")}</legend>
    <div class="chips">
      {#each Object.entries(SHAPES) as [name, preset] (name)}
        <button type="button" onclick={() => change(preset)}>{t(`look.shape.${name}`)}</button>
      {/each}
    </div>
    <div class="sliders">{#each SLIDERS as range (range[0])}{@render slider(range)}{/each}</div>
  </fieldset>

  {/if}

  <fieldset disabled={building}>
    <legend>{t("look.glass")}</legend>
    <div class="chips">
      {#each GLASSES as glass (glass)}
        <button type="button" aria-pressed={look.glass === glass} onclick={() => change({ glass })}>{t(`look.glass.${glass}`)}</button>
      {/each}
    </div>
  </fieldset>

  {#if !look.model || look.model.around}
  <fieldset disabled={building}>
    <legend>{t("look.liquid")}</legend>
    <div class="chips">
      {#each LIQUIDS as liquid (liquid)}
        <button
          type="button" class="swatch" style:--swatch={liquid} aria-pressed={look.liquid === liquid} aria-label="{t('look.liquid')} {liquid}"
          onclick={() => change({ liquid })}
        ></button>
      {/each}
      <input type="color" value={look.liquid} aria-label={t("look.liquid")} oninput={(event) => change({ liquid: event.currentTarget.value })} />
    </div>
  </fieldset>
  {/if}

  {#if !look.model}
  <fieldset disabled={building}>
    <legend>{t("look.cap")}</legend>
    <div class="chips">
      {#each CAPS as cap (cap)}
        <button type="button" aria-pressed={look.cap === cap} onclick={() => change({ cap })}>{t(`look.cap.${cap}`)}</button>
      {/each}
    </div>
    {@render picker("cap_colour")}
  </fieldset>
  {/if}

  {#if !look.model?.around}
  <fieldset disabled={building}>
    <legend>{t("look.label")}</legend>
    {#if !look.model}
      <div class="sliders">{#each LABEL_SLIDERS as range (range[0])}{@render slider(range)}{/each}</div>
      {@render picker("label_colour")}
    {/if}
    {#each sides as { crop, url, label } (crop)}
      {#if url && !(look.model && crop === "front_crop")}
        <label class="check">
          <input type="checkbox" checked={look[crop] !== null} onchange={(event) => change({ [crop]: event.currentTarget.checked ? FIRST_CROP : null })} />
          {t(label)}
        </label>
        {#if look[crop]}<CropPicker {url} crop={look[crop]} onchange={(next) => change({ [crop]: next })} />{/if}
      {/if}
    {/each}
  </fieldset>
  {/if}

  <div class="actions">
    <button onclick={() => (look = tidyLook(DEFAULT_LOOKS[whisky.type]))} disabled={building || saving}>{t("look.standard")}</button>
    <button class="primary" onclick={save} disabled={building || saving}>{t("form.save")}</button>
  </div>
</Sheet>

<style>
  /* The bottle stays in view while the controls scroll. */
  .preview { position: sticky; top: 0; z-index: 1; background: var(--bg); border: 1px solid var(--border); border-radius: 14px; }
  fieldset { display: grid; gap: 10px; border-top: 1px solid var(--border); padding-top: 12px; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .chips button { padding: 0 14px; }
  .chips button[aria-pressed="true"] { border-color: var(--whisky); background: var(--whisky-soft); font-weight: 600; }
  .swatch { width: 48px; }
  .chips .swatch, .chips .swatch[aria-pressed="true"] { background: var(--swatch); }
  .swatch[aria-pressed="true"] { outline: 3px solid var(--whisky); outline-offset: 2px; }
  .sliders { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 4px 16px; }
  input[type="range"] { accent-color: var(--whisky); padding: 0; border: 0; background: none; min-height: 40px; }
  input[type="color"] { width: 64px; padding: 4px; }
  .colour, .check { display: flex; align-items: center; justify-content: space-between; min-height: 48px; }
  .check { justify-content: flex-start; gap: 10px; }
  .check input { width: 22px; min-height: 22px; accent-color: var(--whisky); }
  .address { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px; }
  .file { display: grid; gap: 6px; }
  .file input { padding: 10px; }
  p.muted { margin: 0; }
  .actions { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; position: sticky; bottom: 0; background: var(--surface); padding-top: 10px; }
  .error { margin: 0; }
</style>
