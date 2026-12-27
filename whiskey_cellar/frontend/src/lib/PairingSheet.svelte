<script lang="ts">
  // "Welcher Whisky?": say or type the mood, occasion or food, name a cigar, choose neat or cocktail,
  // get up to three whiskeys from the cellar with taste, why, how to serve it and a rule of thumb;
  // pour one or see where it stands.
  // The field gets focus at once, so the keyboard (with its dictation microphone) opens.
  // Earlier questions are listed below: tap one to see its answer again (no AI call).
  import { tick, untrack } from "svelte";
  import { api, type BottleResult, type ListedBottle, type PairingAnswer, type PairingEntry, type PairingPick, type Serve } from "./api";
  import { i18n, t } from "./i18n.svelte";
  import { ai } from "./aiStatus.svelte";
  import { cellarChanged } from "./cellarRevision.svelte";
  import { askable, askedText, bottleToPour, hasChip, PAIRING_CHIPS, SERVES, toggleChip } from "./pairing";
  import { pairingSheet } from "./pairingState.svelte";
  import { go } from "./router.svelte";
  import Sheet from "./Sheet.svelte";
  import BottleSilhouette from "./BottleSilhouette.svelte";
  import { formatWhen } from "./dates";
  import LevelBar from "./LevelBar.svelte";
  import PourNotice from "./PourNotice.svelte";
  import PourSheet from "./PourSheet.svelte";
  import { whiskeyTitle } from "./whiskey";
  import { errorText, pairingPlaceText } from "./storage";

  /** `entry`: a saved answer to show at once (e.g. back from the Cellar tab). Read once:
   *  the pop-up is created anew each time it opens. */
  let { entry = null, onclose }: { entry?: number | null; onclose: () => void } = $props();
  const startEntry = untrack(() => entry);

  let question = $state("");
  /** A cigar it should go with, as typed. */
  let cigar = $state("");
  let serve = $state<Serve>("any");
  const canAsk = $derived(askable({ question, cigar, serve }));
  let asking = $state(false);
  let answer = $state<PairingAnswer | null>(null);
  /** The history entry shown; `savedMeta` is set when it is an earlier answer, not a fresh one. */
  let currentId = $state<number | null>(null);
  let savedMeta = $state<{ when: string; user: string } | null>(null);
  let history = $state<PairingEntry[]>([]);
  let networkError = $state(false);

  async function loadHistory(): Promise<void> {
    try {
      history = await api.pairingHistory();
    } catch {
      // The list is a convenience; asking still works without it.
    }
  }

  async function showSaved(id: number): Promise<void> {
    networkError = false;
    pourError = "";
    try {
      const saved = await api.savedPairing(id);
      question = saved.question;
      cigar = saved.cigar;
      serve = saved.serve;
      answer = { status: "ok", picks: saved.picks, detail: "", id: saved.id };
      currentId = saved.id;
      savedMeta = { when: formatWhen(saved.asked_at), user: saved.asked_by };
    } catch {
      answer = null;
      networkError = true;
    }
    await tick();
    answerEl?.scrollIntoView({ block: "start", behavior: "smooth" });
  }

  async function deleteEntry(id: number): Promise<void> {
    history = history.filter((h) => h.id !== id);
    if (currentId === id) currentId = null;
    if (pairingSheet.returnTo === id) pairingSheet.returnTo = null;
    try {
      await api.deletePairing(id);
    } catch {
      await loadHistory(); // show the truth again
    }
  }

  /** The Bottle to pour from, and what was poured, to rate or undo. */
  let pouring = $state<ListedBottle | null>(null);
  let poured = $state<BottleResult | null>(null);
  let finding = $state(false);
  let pourError = $state("");

  async function ask(): Promise<void> {
    if (!canAsk || asking) return;
    asking = true;
    networkError = false;
    pourError = "";
    try {
      answer = await api.pair({ question: question.trim(), cigar: cigar.trim(), serve }, i18n.lang);
      currentId = answer.id;
      savedMeta = null;
      if (answer.id !== null) loadHistory();
    } catch {
      answer = null;
      networkError = true;
    } finally {
      asking = false;
    }
    // The answer starts below the field and chips: bring it into view.
    await tick();
    answerEl?.scrollIntoView({ block: "start", behavior: "smooth" });
  }

  let answerEl = $state<HTMLElement>();

  function keydown(event: KeyboardEvent): void {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      ask();
    }
  }

  /** The suggestion names the Whiskey; its Bottles are asked for now, as they may have changed. */
  async function pour(pick: PairingPick): Promise<void> {
    if (finding) return;
    finding = true;
    pourError = "";
    try {
      const whiskey = await api.getWhiskey(pick.whiskey_id);
      const bottle = bottleToPour(whiskey.bottles, pick.open_bottle?.id);
      if (bottle) pouring = { ...whiskey, ...bottle };
      else pourError = t("pairing.nothingToPour");
    } catch (err) {
      pourError = errorText(err);
    } finally {
      finding = false;
    }
  }

  function onpoured(result: BottleResult): void {
    pouring = null;
    poured = result;
    onchange();
  }

  /** Poured, undone or finished: the suggestions and the page below show it. */
  function onchange(): void {
    cellarChanged();
    refreshPlaces();
  }

  /** Where the suggested whiskeys stand and what is left; the saved answer always has today's state. */
  async function refreshPlaces(): Promise<void> {
    if (currentId === null) return;
    try {
      const { picks } = await api.savedPairing(currentId);
      if (answer) answer.picks = picks;
    } catch {
      // What is shown is from before; everything else still works.
    }
  }

  function showInStorage(pick: PairingPick): void {
    pairingSheet.returnTo = currentId; // the Cellar tab offers "↩ Vorschläge" back to this answer
    onclose();
    go(`/storage/whiskey/${pick.whiskey_id}`);
  }

  /** The bottle to draw: the open one with its level, else a sealed one. */
  function drawn(pick: PairingPick) {
    const { type, look, open_bottle } = pick;
    return { type, look, keep_sealed: false, size_ml: 1, level_ml: 1, state: open_bottle ? ("open" as const) : ("sealed" as const), ...open_bottle };
  }

  /** "Schrank A · Tablar 2 (2) · 1 nicht platziert" */
  function where(pick: PairingPick): string {
    const places = pick.places.map((p) => `${pairingPlaceText(p)} (${p.count})`);
    if (pick.not_placed) places.push(t("storage.highlightNotPlaced", { count: pick.not_placed }));
    return places.join(" · ");
  }

  const asked = (item: PairingEntry) =>
    askedText(item, {
      cigar: (name) => t("pairing.withCigar", { cigar: name }),
      serve: { neat: t("pairing.serve.neat"), cocktail: t("pairing.serve.cocktail") },
    });

  // Start-up (last, so every variable above exists).
  loadHistory();
  if (startEntry !== null) showSaved(startEntry);
</script>

<Sheet title={t("pairing.title")} {onclose}>
  {#if !ai.enabled}
    <div class="ai-off" role="status">
      <strong>{t("aiOff.title")}</strong>
      <p>{t("aiOff.text")}</p>
    </div>
  {:else}
  <p class="intro">{t("pairing.intro")}</p>
  <form class="ask" onsubmit={(e) => { e.preventDefault(); ask(); }}>
    <!-- Only for a new question, not when showing an earlier answer. -->
    <!-- svelte-ignore a11y_autofocus -->
    <textarea
      rows="2"
      bind:value={question}
      onkeydown={keydown}
      placeholder={t("pairing.placeholder")}
      aria-label={t("pairing.title")}
      autofocus={startEntry === null}
    ></textarea>
    <div class="chips" role="group" aria-label={t("pairing.chips")}>
      {#each PAIRING_CHIPS as chip (chip)}
        {@const word = t(`pairing.chip.${chip}`)}
        <button
          type="button"
          class="chip"
          aria-pressed={hasChip(question, word)}
          onclick={() => (question = toggleChip(question, word))}
        >{word}</button>
      {/each}
    </div>
    <label>{t("pairing.cigar")}
      <input bind:value={cigar} maxlength="200" placeholder={t("pairing.cigarPlaceholder")} />
    </label>
    <div class="serve" role="group" aria-label={t("pairing.serve")}>
      {#each SERVES as x (x)}
        <button type="button" aria-pressed={serve === x} onclick={() => (serve = x)}>{t(`pairing.serve.${x}`)}</button>
      {/each}
    </div>
    <button class="primary submit" type="submit" disabled={!canAsk || asking}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7-4.7-1.8 4.7-1.8Z M18.5 14.5l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8Z" /></svg>
      {asking ? t("pairing.asking") : answer ? t("pairing.askAgain") : t("pairing.ask")}
    </button>
  </form>
  {/if}

  <div class="answer" aria-live="polite" bind:this={answerEl}>
    {#if asking}
      <p class="muted status"><span class="spinner" aria-hidden="true"></span>{t("pairing.thinking")}</p>
    {:else if networkError}
      <p class="error" role="alert">{t("pairing.networkError")}</p>
    {:else if answer && answer.status !== "ok"}
      <p class={answer.status === "empty" ? "muted status" : "error"} role="alert">{t(`pairing.status.${answer.status}`)}</p>
    {:else if answer && answer.picks.length === 0}
      <p class="muted status">{t("pairing.none")}</p>
    {:else if answer}
      {#if pourError}<p class="error" role="alert">{pourError}</p>{/if}
      {#if savedMeta}
        <p class="muted meta">{savedMeta.user ? t("pairing.askedBy", savedMeta) : t("pairing.askedAt", savedMeta)}</p>
      {/if}
      <ol class="picks">
        {#each answer.picks as pick (pick.whiskey_id)}
          <li class="pick">
            <div class="whiskey">
              <span class="drawing"><BottleSilhouette bottle={drawn(pick)} /></span>
              <span class="title">
                <strong>{pick.distillery}</strong>
                {#if whiskeyTitle(pick)}<span>{whiskeyTitle(pick)}</span>{/if}
                {#if pick.open_bottle}<LevelBar bottle={{ ...pick.open_bottle, type: pick.type }} />{/if}
                <small class="muted">{pick.bottle_count === 0 ? t("pairing.notInStorage") : where(pick)}</small>
              </span>
            </div>
            <dl>
              {#if pick.taste}<dt>{t("pairing.taste")}</dt><dd>{pick.taste}</dd>{/if}
              {#if pick.why}<dt>{t("pairing.why")}</dt><dd>{pick.why}</dd>{/if}
              {#if pick.serving}<dt>{t("pairing.serving")}</dt><dd>{pick.serving}</dd>{/if}
            </dl>
            {#if pick.rule}<p class="rule"><span aria-hidden="true">💡</span> <span><b>{t("pairing.rule")}:</b> {pick.rule}</span></p>{/if}
            <div class="actions">
              <button class="primary" onclick={() => pour(pick)} disabled={pick.bottle_count === 0}>{t("storage.pour")}</button>
              <button onclick={() => showInStorage(pick)} disabled={!pick.places.length}>{t("pairing.showInStorage")}</button>
            </div>
          </li>
        {/each}
      </ol>
    {/if}
  </div>

  {#if history.length}
    <section class="history" aria-label={t("pairing.history")}>
      <h4>{t("pairing.history")}</h4>
      <ul>
        {#each history as item (item.id)}
          <li class:current={item.id === currentId}>
            <button class="entry" onclick={() => showSaved(item.id)}>
              <span class="q">{asked(item)}</span>
              <small class="muted">{formatWhen(item.asked_at)}{item.asked_by ? ` · ${item.asked_by}` : ""}</small>
            </button>
            <button class="delete" onclick={() => deleteEntry(item.id)} aria-label={t("pairing.delete")} title={t("pairing.delete")}>✕</button>
          </li>
        {/each}
      </ul>
    </section>
  {/if}
</Sheet>

{#if pouring}<PourSheet bottle={pouring} whiskey={pouring} onclose={() => (pouring = null)} {onpoured} />{/if}
{#if poured}<PourNotice result={poured} onclose={() => (poured = null)} {onchange} />{/if}

<style>
  .ai-off { display: grid; gap: 6px; padding: 14px; border-radius: 12px; background: var(--whiskey-soft); margin-bottom: 14px; }
  .ai-off p { margin: 0; }
  .intro { margin: -4px 0 14px; color: var(--muted); font-size: 0.95rem; line-height: 1.45; }
  .ask { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
  textarea { width: 100%; resize: vertical; min-height: 3.2em; font: inherit; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .chip { min-height: 40px; border-radius: 20px; padding: 0 14px; }
  .chip[aria-pressed="true"] { border-color: var(--whiskey); background: var(--whiskey-soft); font-weight: 600; }
  .serve { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border: 1px solid var(--border); border-radius: 12px; overflow: hidden; }
  .serve button { min-height: 44px; border: 0; border-radius: 0; padding: 0 6px; }
  .serve button + button { border-left: 1px solid var(--border); }
  .serve button[aria-pressed="true"] { background: var(--whiskey-soft); font-weight: 600; }
  .submit { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 48px; }
  .submit svg { width: 20px; height: 20px; fill: currentColor; }
  .answer { margin-top: 14px; }
  .answer:empty { display: none; }
  .status { display: flex; align-items: center; justify-content: center; gap: 10px; text-align: center; padding: 8px 0; }
  .spinner {
    width: 18px; height: 18px; border-radius: 50%; border: 2px solid var(--border); border-top-color: var(--whiskey);
    animation: spin 0.9s linear infinite; flex: none;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .spinner { animation-duration: 3s; } }
  .picks { list-style: none; margin: 0; padding: 0; display: grid; gap: 12px; }
  .pick { display: grid; gap: 10px; padding: 14px; border: 1px solid var(--border); border-radius: 14px; background: var(--bg); }
  .whiskey { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .drawing { flex: none; width: 40px; height: 80px; }
  .title { display: grid; flex: 1; min-width: 0; }
  .title > strong, .title > span, .title > small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  dl { margin: 0; display: grid; grid-template-columns: auto 1fr; gap: 4px 10px; }
  dt { color: var(--muted); font-size: 0.85rem; padding-top: 2px; }
  dd { margin: 0; }
  .rule { margin: 0; display: flex; gap: 6px; padding: 8px 10px; border-radius: 10px; background: var(--whiskey-soft); font-size: 0.95rem; }
  .actions { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .actions button { min-height: 44px; padding: 0 8px; line-height: 1.2; }
  .meta { margin: 0 0 8px; font-size: 0.85rem; }
  .history { margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--border); }
  .history h4 { margin: 0 0 8px; font-size: 0.95rem; color: var(--muted); }
  .history ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px; }
  .history li { display: flex; align-items: center; gap: 6px; border-radius: 10px; }
  .history li.current { background: var(--whiskey-soft); }
  .entry {
    flex: 1; min-width: 0; display: grid; justify-content: stretch; justify-items: start; text-align: left; gap: 1px;
    border: 0; background: none; padding: 8px 10px; min-height: 48px; font: inherit; color: inherit;
  }
  .entry .q { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .entry small { font-size: 0.8rem; }
  .delete { flex: none; width: 44px; min-height: 44px; padding: 0; border: 0; background: none; color: var(--muted); }
  @media (max-width: 420px) { dl { grid-template-columns: 1fr; } dt { padding-top: 0; } }
</style>
