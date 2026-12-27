<script lang="ts">
  // Tastings tab: the journal of all Drams, newest first, to read, filter and correct; its second
  // part lists the finished Bottles, to put one back.
  import { untrack } from "svelte";
  import { api, type ListedBottle, type ListedDram, type WhiskeyType } from "../lib/api";
  import { cellar } from "../lib/cellarRevision.svelte";
  import { Action } from "../lib/action.svelte";
  import BottleLine from "../lib/BottleLine.svelte";
  import { formatDay, formatWhen } from "../lib/dates";
  import DramForm from "../lib/DramForm.svelte";
  import { i18n, t } from "../lib/i18n.svelte";
  import StarRating from "../lib/StarRating.svelte";
  import { filterDrams, monthOf, peopleOf, STARS_FILTERS, type StarsFilter } from "../lib/tastings";
  import { WHISKEY_TYPES } from "../lib/types";
  import { formatAbv, formatMl } from "../lib/whiskey";

  let part = $state<"drams" | "finished">("drams");
  let drams = $state<ListedDram[] | null>(null);
  let finished = $state<ListedBottle[] | null>(null);
  let failed = $state(false);
  let editing = $state<ListedDram | null>(null);
  const action = new Action();

  async function load(): Promise<void> {
    failed = false;
    try {
      [drams, finished] = await Promise.all([api.listDrams(), api.listFinished()]);
    } catch {
      failed = true;
    }
  }
  // At the start, and again after a pour from the "Welcher Whisky?" sheet over this page.
  $effect(() => {
    void cellar.revision;
    untrack(load);
  });

  let stars = $state<StarsFilter>(null);
  let person = $state<string | null>(null);
  let type = $state<WhiskeyType | null>(null);

  const people = $derived(peopleOf(drams ?? []));
  const types = $derived(WHISKEY_TYPES.filter((x) => drams?.some((d) => d.type === x)));
  const shown = $derived(filterDrams(drams ?? [], { stars, person, type }));

  /** The journal's months, each with its tastings. */
  const months = $derived.by(() => {
    const groups: { month: string; drams: ListedDram[] }[] = [];
    for (const dram of shown) {
      const month = monthOf(dram.at);
      if (groups.at(-1)?.month !== month) groups.push({ month, drams: [] });
      groups.at(-1)?.drams.push(dram);
    }
    return groups;
  });

  function monthName(month: string): string {
    const [year, m] = month.split("-").map(Number);
    return new Date(year, m - 1, 1).toLocaleDateString(`${i18n.lang}-CH`, { month: "long", year: "numeric" });
  }

  const when = (dram: ListedDram) => [formatWhen(dram.at), dram.by_user].filter(Boolean).join(" · ");

  /** "4 cl · 6 Tropfen Wasser · 43.2 %" */
  function served(dram: ListedDram): string {
    return [
      dram.amount_ml ? formatMl(dram.amount_ml) : t("tastings.notesOnly"),
      dram.water_drops ? t("tastings.water", { count: dram.water_drops }) : "",
      formatAbv(dram.drunk_abv ?? dram.abv),
    ].filter(Boolean).join(" · ");
  }

  const emptied = (b: ListedBottle) =>
    t(b.finished_by ? "finished.when" : "finished.whenNoUser", { when: formatDay(b.finished_at ?? ""), user: b.finished_by });

  function undo(bottle: ListedBottle): Promise<void> {
    return action.run(async () => {
      await api.unfinishBottle(bottle.id);
      finished = finished?.filter((b) => b.id !== bottle.id) ?? null;
    }, load);
  }
</script>

<div class="parts" role="group" aria-label={t("nav.tastings")}>
  <button aria-pressed={part === "drams"} onclick={() => (part = "drams")}>{t("tastings.journal")}</button>
  <button aria-pressed={part === "finished"} onclick={() => (part = "finished")}>{t("tastings.finished")}</button>
</div>

{#if action.message}<p class="error" role="alert">{action.message}</p>{/if}
{#if failed}
  <p class="error" role="alert">{t("load.error")} <button class="link" onclick={load}>{t("load.retry")}</button></p>
{:else if part === "drams" && drams}
  {#if !drams.length}
    <p class="muted empty">{t("tastings.empty")}</p>
  {:else}
    <div class="filters">
      <div class="chips" role="group" aria-label={t("rating.label")}>
        <button class="chip" aria-pressed={stars === null} onclick={() => (stars = null)}>{t("rating.filterAll")}</button>
        {#each STARS_FILTERS as f (f)}
          <button class="chip" aria-pressed={stars === f} onclick={() => (stars = stars === f ? null : f)}>
            {f === "none" ? t("rating.unrated") : f === 5 ? "★★★★★" : t("rating.atLeast", { stars: "★".repeat(f) })}
          </button>
        {/each}
      </div>
      {#if people.length > 1 || types.length > 1}
        <div class="selects">
          {#if people.length > 1}
            <select class:active={person !== null} bind:value={person} aria-label={t("tastings.person")}>
              <option value={null}>{t("tastings.everyone")}</option>
              {#each people as name (name)}<option value={name}>{name}</option>{/each}
            </select>
          {/if}
          {#if types.length > 1}
            <select class:active={type !== null} bind:value={type} aria-label={t("table.type")}>
              <option value={null}>{t("tastings.allTypes")}</option>
              {#each types as x (x)}<option value={x}>{t(`type.${x}`)}</option>{/each}
            </select>
          {/if}
        </div>
      {/if}
    </div>
    <p class="muted summary">{t("tastings.count", { count: shown.length })}</p>
    {#each months as group (group.month)}
      <h3>{monthName(group.month)}</h3>
      <ul>
        {#each group.drams as dram (dram.id)}
          <li>
            <BottleLine whiskey={dram} note={when(dram)} />
            <div class="facts">
              <StarRating value={dram.rating} readonly size={20} />
              <span>{served(dram)}</span>
            </div>
            {#if dram.nose || dram.palate || dram.finish || dram.note}
              <dl>
                {#each ["nose", "palate", "finish"] as const as part (part)}
                  {#if dram[part]}<dt>{t(`tastings.${part}`)}</dt><dd>{dram[part]}</dd>{/if}
                {/each}
                {#if dram.note}<dd class="note">«{dram.note}»</dd>{/if}
              </dl>
            {/if}
            <button class="edit" onclick={() => (editing = dram)}>{t("tastings.edit")}</button>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="muted empty">{t("tastings.none")}</p>
    {/each}
  {/if}
{:else if part === "finished" && finished}
  {#if finished.length}
    <p class="muted summary">{t("list.bottleCount", { count: finished.length })}</p>
    <ul>
      {#each finished as bottle (bottle.id)}
        <li class="finished">
          <BottleLine whiskey={bottle} note={`${formatMl(bottle.size_ml)} · ${emptied(bottle)}`} />
          <button class="undo" onclick={() => undo(bottle)} disabled={action.busy} title={t("finished.undoHint")}>↩ {t("finished.undo")}</button>
        </li>
      {/each}
    </ul>
  {:else}
    <p class="muted empty">{t("finished.empty")}</p>
  {/if}
{/if}

{#if editing}
  <DramForm dram={editing} abv={editing.abv} onsaved={() => ((editing = null), load())} ondeleted={() => ((editing = null), load())} onclose={() => (editing = null)} />
{/if}

<style>
  .parts { display: flex; margin-bottom: 14px; border: 1px solid var(--border); border-radius: 12px; overflow: hidden; }
  .parts button { flex: 1; border: 0; border-radius: 0; min-height: 44px; padding: 0 8px; }
  .parts button + button { border-left: 1px solid var(--border); }
  .parts button[aria-pressed="true"] { background: var(--whiskey-soft); font-weight: 600; }
  .empty { text-align: center; padding: 48px 0; }
  .summary { font-size: 0.9rem; margin: 0 0 8px; }
  .filters { display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; margin-bottom: 12px; }
  .chips { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 2px; scrollbar-width: none; }
  .chip { flex: none; min-height: 40px; border-radius: 20px; padding: 0 14px; white-space: nowrap; }
  .chip[aria-pressed="true"], select.active { border-color: var(--whiskey); background: var(--whiskey-soft); font-weight: 600; }
  .selects { display: flex; gap: 8px; }
  select {
    flex: 1 1 0; min-width: 0; min-height: 44px; padding: 0 12px; border-radius: 12px; border: 1px solid var(--border);
    background: var(--surface); color: var(--text); font: inherit; font-size: max(1rem, 16px);
  }
  h3 { margin: 18px 0 8px; font-size: 1rem; color: var(--muted); }
  ul { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; }
  li {
    display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; padding: 14px 16px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
  }
  .facts { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 14px; font-variant-numeric: tabular-nums; }
  dl { margin: 0; display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 2px 12px; }
  dt { color: var(--muted); font-size: 0.9rem; }
  dd { margin: 0; overflow-wrap: anywhere; }
  .note { grid-column: 1 / -1; font-style: italic; }
  .edit { justify-self: end; min-height: 40px; padding: 0 14px; font-size: 0.9rem; }
  .finished { grid-template-columns: minmax(0, 1fr) auto; align-items: center; }
  .undo { min-height: 44px; padding: 0 12px; font-size: 0.9rem; }
</style>
