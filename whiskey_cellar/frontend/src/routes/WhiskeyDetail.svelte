<script lang="ts">
  import { api, ApiError, type Bottle, type BottleResult, type Dram, type FillResult, type WhiskeyDetail } from "../lib/api";
  import { Action } from "../lib/action.svelte";
  import { ai } from "../lib/aiStatus.svelte";
  import BottleRow from "../lib/BottleRow.svelte";
  import BottleStage from "../lib/BottleStage.svelte";
  import BottlesPicker, { oneBottle } from "../lib/BottlesPicker.svelte";
  import { cellar } from "../lib/cellarRevision.svelte";
  import { formatMonths, formatWhen } from "../lib/dates";
  import DramForm from "../lib/DramForm.svelte";
  import { i18n, t } from "../lib/i18n.svelte";
  import LabelPhoto from "../lib/LabelPhoto.svelte";
  import LookEditor from "../lib/LookEditor.svelte";
  import PlacePicker from "../lib/PlacePicker.svelte";
  import PourNotice from "../lib/PourNotice.svelte";
  import ProfileCard from "../lib/ProfileCard.svelte";
  import { go } from "../lib/router.svelte";
  import StarRating from "../lib/StarRating.svelte";
  import TypeDot from "../lib/TypeDot.svelte";
  import { formatAbv, formatAge, formatMl, originOf, whiskeyTitle } from "../lib/whiskey";
  import { canFill } from "../lib/whiskeyForm";

  let { id }: { id: number } = $props();

  let whiskey = $state<WhiskeyDetail | null>(null);
  let status = $state<"loading" | "ready" | "missing" | "failed">("loading");
  const action = new Action();

  /** Counts what was shown, so a slow background answer never replaces something newer. */
  let shown = 0;
  function show(fresh: WhiskeyDetail): void {
    shown += 1;
    whiskey = fresh;
  }
  const reload = async () => show(await api.getWhiskey(id));

  // At the start, and again when something was changed from outside this page.
  $effect(() => {
    void cellar.revision;
    const before = shown;
    api.getWhiskey(id).then(
      (fresh) => {
        if (before === shown) show(fresh);
        status = "ready";
      },
      (err) => {
        if (err instanceof ApiError && err.status === 404) status = "missing";
        else if (!whiskey) status = "failed";
      },
    );
  });

  // While the AI writes the profile or builds the 3D bottle, check back every few seconds.
  const POLL_MS = 3000;
  const MAX_POLLS = 70; // a bit longer than the backend's 3-minute AI timeout
  const working = $derived(whiskey?.profile_status === "pending" || whiskey?.look_status === "pending");
  $effect(() => {
    if (!working) return;
    let polls = 0;
    const timer = setInterval(async () => {
      if (++polls >= MAX_POLLS) clearInterval(timer);
      const before = shown;
      const fresh = await api.getWhiskey(id).catch(() => null);
      if (fresh && before === shown) show(fresh);
    }, POLL_MS);
    return () => clearInterval(timer);
  });

  // Bottles
  let poured = $state.raw<BottleResult | null>(null);
  /** The bottle just finished, for undo. */
  let emptied = $state<number | null>(null);
  let placing = $state<Bottle | null>(null);

  function changed(result: BottleResult): void {
    show(result.whiskey);
    emptied = result.bottle.state === "finished" ? result.bottle.id : null;
  }
  const undoFinish = () => action.run(async () => emptied !== null && changed(await api.unfinishBottle(emptied)), reload);

  let adding = $state(false);
  let newBottles = $state(oneBottle());
  let newValid = $state(true);
  const addBottles = () =>
    action.run(async () => {
      show(await api.addBottles(id, newBottles));
      adding = false;
      newBottles = oneBottle();
    });

  // Photos and the 3D bottle
  let editingLook = $state(false);
  const hasPhoto = $derived(!!whiskey?.label_url);

  const buildLook = () => action.run(async () => show(await api.requestLook(id)));
  function photoChanged(updated: WhiskeyDetail): void {
    show(updated);
    fillResult = null;
    if (ai.enabled && updated.label_url) buildLook();
  }

  let reading = $state(false);
  let fillResult = $state<FillResult | null>(null);
  async function fillFromLabel(): Promise<void> {
    reading = true;
    await action.run(async () => {
      fillResult = await api.fillFromLabel(id, i18n.lang);
      show(fillResult.whiskey);
    });
    reading = false;
  }
  const fillMessage = $derived.by(() => {
    if (!fillResult) return "";
    if (fillResult.status !== "ok") return t(`capture.ai.${fillResult.status}`);
    const n = fillResult.filled.length;
    return n ? t("fill.done", { count: n }) : t("fill.nothing");
  });

  // Tastings
  let editingDram = $state<Dram | null>(null);
  const FIRST = 5;
  let allDrams = $state(false);
  const drams = $derived(whiskey ? (allDrams ? whiskey.drams : whiskey.drams.slice(0, FIRST)) : []);
  const rated = $derived(whiskey?.drams.filter((d) => d.rating !== null).length ?? 0);
  const water = (dram: Dram) =>
    [
      dram.amount_ml ? formatMl(dram.amount_ml) : "",
      dram.water_drops ? t("dram.drops", { count: dram.water_drops }) : "",
      dram.drunk_abv !== null ? formatAbv(dram.drunk_abv) : "",
    ].filter(Boolean).join(" · ");
  const TASTES = ["nose", "palate", "finish"] as const;

  const facts = $derived.by((): [string, string][] => {
    if (!whiskey) return [];
    const w = whiskey;
    const yes = (value: boolean | null) => (value === null ? "" : t(value ? "answer.yes" : "answer.no"));
    const all: [string, string][] = [
      ["field.type", t(`type.${w.type}`)],
      ["field.bottler", w.bottler],
      ["detail.origin", originOf(w)],
      ["detail.age", formatAge(w.age_years, i18n.lang)],
      ["detail.abv", formatAbv(w.abv)],
      ["field.casks", w.casks],
      ["field.smokiness", w.smokiness === null ? "" : t(`smokiness.${w.smokiness}`)],
      ["field.distilled", w.distilled_year?.toString() ?? ""],
      ["field.bottled", w.bottled_year?.toString() ?? ""],
      ["field.batch", w.batch],
      ["field.cask_strength", yes(w.cask_strength)],
      ["field.non_chill_filtered", yes(w.non_chill_filtered)],
      ["field.natural_colour", yes(w.natural_colour)],
    ];
    return all.filter(([, value]) => value);
  });

  let confirming = $state(false);
  const remove = () =>
    action.run(async () => {
      await api.deleteWhiskey(id);
      go("/");
    });
</script>

{#if status === "missing"}
  <p class="muted">{t("detail.notFound")}</p>
{:else if status === "failed"}
  <p class="error" role="alert">{t("load.error")}</p>
{:else if whiskey}
  <article class="card">
    <header>
      <TypeDot type={whiskey.type} size={28} />
      <div>
        <h2>{whiskey.distillery}</h2>
        <p class="sub">{whiskeyTitle(whiskey)}</p>
      </div>
      {#if whiskey.rating_avg !== null}<StarRating value={Math.round(whiskey.rating_avg)} readonly size={18} />{/if}
    </header>

    <BottleStage {whiskey} onresult={changed} onpoured={(result) => (changed(result), (poured = result))} onstale={() => void reload().catch(() => {})} />

    {#if emptied !== null}
      <p class="notice" role="status">
        {t("bottle.finished")} <button class="link" onclick={undoFinish} disabled={action.busy}>{t("notice.undo")}</button>
      </p>
    {/if}
    {#if action.message}<p class="error" role="alert">{action.message}</p>{/if}

    <div class="look">
      {#if whiskey.look_status === "pending"}
        <p class="muted" aria-live="polite">{t("look.building")}</p>
      {:else}
        {#if whiskey.look_status && whiskey.look_status !== "ok"}<p class="muted">{t(`look.status.${whiskey.look_status}`)}</p>{/if}
        <button onclick={() => (editingLook = true)}>{t("look.adjust")}</button>
        {#if ai.enabled && hasPhoto}<button onclick={buildLook} disabled={action.busy}>✨ {t("look.build")}</button>{/if}
      {/if}
    </div>

    <dl class="facts">
      {#each facts as [label, value] (label)}<dt>{t(label)}</dt><dd>{value}</dd>{/each}
      {#if whiskey.notes}<dt>{t("field.notes")}</dt><dd class="notes">{whiskey.notes}</dd>{/if}
    </dl>

    <ProfileCard {whiskey} onchange={show} />

    {#if whiskey.open_months !== null}
      <section>
        <h3>{t("open.keeps")}</h3>
        <p>{t("open.advice", { time: formatMonths(whiskey.open_months) })}</p>
        <small class="muted">{t("open.hint")}</small>
      </section>
    {/if}

    <section>
      <h3>{t("detail.bottles")}</h3>
      {#if whiskey.bottles.length}
        <ul class="bottles">
          {#each whiskey.bottles as bottle (bottle.id)}
            <BottleRow {bottle} {whiskey} onresult={changed} onplace={() => (placing = bottle)} ondeleted={() => void reload()} />
          {/each}
        </ul>
      {:else}
        <p class="muted">{t("detail.noneInStorage")}</p>
      {/if}
      {#if adding}
        <form class="adding" onsubmit={(e) => (e.preventDefault(), addBottles())}>
          <BottlesPicker bind:bottles={newBottles} bind:valid={newValid} />
          <div class="two">
            <button type="button" onclick={() => (adding = false)}>{t("form.cancel")}</button>
            <button class="primary" disabled={action.busy || !newValid}>{t("bottles.add", { count: newBottles.count })}</button>
          </div>
        </form>
      {:else}
        <button class="dashed" onclick={() => ((newValid = true), (adding = true))}>+ {t("detail.addBottles")}</button>
      {/if}
    </section>

    <section>
      <h3>
        {t("nav.tastings")}
        {#if whiskey.rating_avg !== null}
          <span class="muted">{t("rating.average", { avg: whiskey.rating_avg.toLocaleString(`${i18n.lang}-CH`), count: rated })}</span>
        {/if}
      </h3>
      {#if drams.length}
        <ul class="drams">
          {#each drams as dram (dram.id)}
            <li>
              <button class="dram" onclick={() => (editingDram = dram)}>
                <span class="top">
                  {#if dram.rating !== null}<StarRating value={dram.rating} readonly size={16} />{/if}
                  <small class="muted">{[dram.by_user, formatWhen(dram.at)].filter(Boolean).join(" · ")}</small>
                </span>
                {#if water(dram)}<span>{water(dram)}</span>{/if}
                {#each TASTES as taste (taste)}
                  {#if dram[taste]}<span><span class="muted">{t(`dram.${taste}`)}:</span> {dram[taste]}</span>{/if}
                {/each}
                {#if dram.note}<em>«{dram.note}»</em>{/if}
              </button>
            </li>
          {/each}
        </ul>
        {#if drams.length < whiskey.drams.length}
          <button class="dashed" onclick={() => (allDrams = true)}>{t("detail.showAll", { count: whiskey.drams.length })}</button>
        {/if}
      {:else}
        <p class="muted">{t("detail.noTastings")}</p>
      {/if}
    </section>

    <section>
      <h3>{t("detail.photos")}</h3>
      <div class="photos">
        <div><LabelPhoto {whiskey} onchange={photoChanged} /></div>
        <div><LabelPhoto {whiskey} side="back" onchange={photoChanged} /></div>
      </div>
      <small class="muted">{t("label.hint")}</small>
      {#if (whiskey.label_url || whiskey.back_label_url) && canFill(whiskey) && ai.enabled}
        <button onclick={fillFromLabel} disabled={reading || action.busy}>✨ {reading ? t("capture.reading") : t("fill.button")}</button>
      {/if}
      {#if fillMessage}<p class="muted" role="status">{fillMessage}</p>{/if}
    </section>

    <section>
      <a class="button primary" href="#/whiskey/{whiskey.id}/edit">{t("detail.edit")}</a>
      {#if confirming}
        <p class="error">{t("detail.deleteConfirm", { count: whiskey.bottle_count })}</p>
        <div class="two">
          <button onclick={() => (confirming = false)}>{t("form.cancel")}</button>
          <button class="danger" onclick={remove} disabled={action.busy}>{t("detail.deleteYes")}</button>
        </div>
      {:else}
        <button class="quiet-danger" onclick={() => (confirming = true)}>{t("detail.delete")}</button>
      {/if}
    </section>
  </article>

  {#if poured}<PourNotice result={poured} onclose={() => (poured = null)} onchange={changed} />{/if}
  {#if placing}
    <PlacePicker bottle={placing} onplaced={() => ((placing = null), void reload())} onclose={() => (placing = null)} />
  {/if}
  {#if editingDram}
    <DramForm dram={editingDram} abv={whiskey.abv} onsaved={() => void reload()} ondeleted={changed} onclose={() => (editingDram = null)} />
  {/if}
  {#if editingLook}
    <LookEditor {whiskey} onsaved={show} onclose={() => (editingLook = false)} />
  {/if}
{/if}

<style>
  article { display: grid; grid-template-columns: minmax(0, 1fr); gap: 18px; }
  header { display: flex; gap: 14px; align-items: center; }
  header > div { flex: 1; min-width: 0; }
  h2 { margin: 0; font-size: 1.5rem; overflow-wrap: anywhere; }
  h3 { margin: 0; font-size: 1.1rem; display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; }
  h3 .muted { font-weight: 400; font-size: 0.9rem; }
  p { margin: 0; }
  .sub { color: var(--muted); font-size: 1.1rem; overflow-wrap: anywhere; }
  section { display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; padding-top: 16px; border-top: 1px solid var(--border); }
  article > :global(.profile) { margin: 0; }
  .look { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .look p { flex-basis: 100%; }
  .look button { flex: 1 1 auto; min-height: 44px; }
  .notice { padding: 10px 14px; border-radius: 12px; background: var(--whiskey-soft); }
  .facts { display: grid; grid-template-columns: fit-content(45%) 1fr; gap: 10px 18px; margin: 0; }
  dt { color: var(--muted); }
  dd { margin: 0; overflow-wrap: anywhere; }
  .notes { white-space: pre-wrap; }
  .bottles, .drams { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }
  .dashed { border-style: dashed; }
  .adding { display: grid; gap: 12px; padding: 12px; border-radius: 12px; background: var(--bg); }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .dram { display: grid; justify-items: start; justify-content: stretch; gap: 2px; width: 100%; padding: 10px 14px; text-align: left; background: var(--bg); }
  .top { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
  .photos { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
</style>
