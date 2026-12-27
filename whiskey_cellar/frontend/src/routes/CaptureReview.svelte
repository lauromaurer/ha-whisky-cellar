<script lang="ts">
  import { onDestroy } from "svelte";
  import { api, ApiError, type Capture, type Duplicate } from "../lib/api";
  import { ai } from "../lib/aiStatus.svelte";
  import BottlesPicker, { oneBottle } from "../lib/BottlesPicker.svelte";
  import { stillReading } from "../lib/captures";
  import { watchDuplicate } from "../lib/duplicateCheck.svelte";
  import DuplicateNotice from "../lib/DuplicateNotice.svelte";
  import { t } from "../lib/i18n.svelte";
  import ProfileView from "../lib/ProfileView.svelte";
  import { go } from "../lib/router.svelte";
  import { errorText } from "../lib/storage";
  import WhiskeyFieldsEditor from "../lib/WhiskeyFieldsEditor.svelte";
  import { emptyForm, mergeReading, toFields } from "../lib/whiskeyForm";

  /** Check one pending capture: correct what the AI read, then save or add to its duplicate. */
  let { id }: { id: number } = $props();

  let capture = $state<Capture | null>(null);
  let form = $state(emptyForm());
  let bottles = $state(oneBottle());
  let bottlesValid = $state(true);
  let busy = $state(false);
  let failed = $state(false);
  let loadFailed = $state(false);
  let retrying = $state(false);
  let retryError = $state("");
  let confirmingDiscard = $state(false);

  let duplicate = $state<Duplicate | null>(null);
  // Both are filled once, the form as soon as the AI has read the photos: never over the user's edits.
  let counted = false;
  let filled = false;

  function show(c: Capture): void {
    capture = c;
    if (!counted) {
      bottles = { ...oneBottle(), count: c.count, size_ml: c.size_ml };
      counted = true;
    }
    if (!filled && c.status === "ready") {
      form = mergeReading(form, c.fields);
      filled = true;
    }
  }
  watchDuplicate(() => form, (d) => (duplicate = d));

  let mounted = true;
  onDestroy(() => (mounted = false));

  async function load(): Promise<void> {
    loadFailed = false;
    try {
      show(await api.getCapture(id));
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) leave("/captures");
      else loadFailed = true;
    }
  }
  $effect(() => void load());

  /** Go on, unless the user has already left this page. */
  function leave(path: string): void {
    if (mounted) go(path);
  }

  // While the AI is still reading this whiskey, check back every few seconds.
  const waiting = $derived(capture !== null && stillReading(capture));
  $effect(() => {
    if (!waiting) return;
    const timer = setInterval(() => api.getCapture(id).then(show, () => {}), 3000);
    return () => clearInterval(timer);
  });

  /** After saving, go straight to the next capture that is ready, else back to the list. */
  async function toNext(): Promise<void> {
    const rest = await api.listCaptures().catch(() => []); // it is saved: the list shows the rest
    const next = rest.find((c) => c.status === "ready");
    leave(next ? `/captures/${next.id}` : "/captures");
  }

  async function finish(action: () => Promise<unknown>): Promise<void> {
    busy = true;
    failed = false;
    try {
      await action();
    } catch {
      failed = true;
      busy = false;
      return;
    }
    await toNext();
    busy = false;
  }

  function save(event: SubmitEvent): void {
    event.preventDefault();
    finish(async () => {
      const saved = await api.saveCapture(id, toFields(form), bottles);
      // The AI builds its 3D bottle in the background; without it the usual shape is shown.
      if (saved.label_url && ai.enabled) api.requestLook(saved.id).catch(() => {});
    });
  }

  const addToDuplicate = () =>
    duplicate && finish(() => api.addCaptureTo(id, duplicate!.id, bottles));
  const discard = () => finish(() => api.deleteCapture(id));
  async function retry(): Promise<void> {
    retrying = true;
    retryError = "";
    try {
      show(await api.retryCapture(id));
    } catch (err) {
      retryError = errorText(err);
    } finally {
      retrying = false;
    }
  }
</script>

{#if capture}
  <form class="card" onsubmit={save}>
    <h2>{t("captures.review")}</h2>

    <div class="photos">
      <img class="preview" src={capture.label_url} alt="" />
      {#if capture.back_label_url}<img class="preview" src={capture.back_label_url} alt="" />{/if}
    </div>

    {#if waiting}
      <p class="notice" aria-live="polite">{t("captures.status.reading")} …</p>
    {:else if capture.status !== "ready"}
      <p class="notice warn" role="status">{t(`capture.ai.${capture.status}`)}</p>
      <button type="button" onclick={retry} disabled={retrying}>{t("captures.retry")}</button>
      {#if retryError}<p class="error" role="alert">{retryError}</p>{/if}
    {/if}

    {#if duplicate}
      <DuplicateNotice {duplicate} count={bottles.count} busy={busy || !bottlesValid} onadd={addToDuplicate} />
    {/if}

    <WhiskeyFieldsEditor bind:form />
    <BottlesPicker bind:bottles bind:valid={bottlesValid} />

    {#if capture.profile}
      <section class="profile">
        <h3>{t("profile.title")}</h3>
        <ProfileView profile={capture.profile.profile} open_months={capture.profile.open_months} />
      </section>
    {/if}

    <label>{t("field.notes")}
      <textarea bind:value={form.notes} rows="2" maxlength="2000"></textarea>
    </label>

    {#if failed}<p class="error" role="alert">{t("form.error")}</p>{/if}

    <div class="actions">
      {#if confirmingDiscard}
        <button type="button" onclick={() => (confirmingDiscard = false)}>{t("form.cancel")}</button>
        <button type="button" class="danger" onclick={discard} disabled={busy}>{t("captures.discardYes")}</button>
      {:else}
        <button type="button" class="quiet-danger" onclick={() => (confirmingDiscard = true)}>{t("captures.discard")}</button>
        <button class="primary" type="submit" disabled={busy || waiting || !bottlesValid}>{busy ? t("form.saving") : t("form.save")}</button>
      {/if}
    </div>
  </form>
{:else if loadFailed}
  <p class="error" role="alert">
    {t("load.error")} <button class="link" onclick={load}>{t("load.retry")}</button>
  </p>
{/if}

<style>
  form { display: grid; gap: 14px; }
  h2 { margin: 0; }
  .photos { display: flex; gap: 8px; }
  .preview { flex: 1; min-width: 0; width: 100%; max-height: 240px; object-fit: contain; border-radius: 12px; background: var(--bg); }
  .notice { margin: 0; padding: 10px 14px; border-radius: 12px; background: var(--whiskey-soft); }
  .notice.warn { background: transparent; border: 1px solid var(--fail); color: var(--fail); }
  .profile { display: grid; gap: 10px; padding: 14px; border-radius: 12px; background: var(--bg); }
  .profile h3 { margin: 0; font-size: 1.05rem; }
  .actions { display: grid; grid-template-columns: 1fr 2fr; gap: 10px; margin-top: 6px; }
</style>
