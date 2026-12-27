<script lang="ts">
  import { api, type Capture } from "../lib/api";
  import { stillReading } from "../lib/captures";
  import { ai } from "../lib/aiStatus.svelte";
  import { t } from "../lib/i18n.svelte";
  import { queue } from "../lib/quickQueue.svelte";
  import { errorText } from "../lib/storage";
  import { formatMl, fullWhiskeyTitle } from "../lib/whiskey";

  /** Pending captures from quick capture, waiting to be checked. */
  let captures = $state<Capture[]>([]);
  let loaded = $state(false);
  let failed = $state(false);
  let retrying = $state(false);
  let retryError = $state("");

  async function load(): Promise<void> {
    try {
      captures = await api.listCaptures();
      loaded = true;
      failed = false;
    } catch {
      failed = true; // what is shown stays
    }
  }
  load();

  // While the AI is still reading, check back every few seconds.
  const busy = $derived(captures.some(stillReading));
  const bottles = $derived(captures.reduce((sum, c) => sum + c.count, 0));
  const unread = $derived(captures.filter((c) => !stillReading(c) && c.status !== "ready").length);

  async function retryAll(): Promise<void> {
    retrying = true;
    retryError = "";
    try {
      captures = await api.retryAllCaptures();
    } catch (err) {
      retryError = errorText(err);
    } finally {
      retrying = false;
    }
  }
  $effect(() => {
    if (!busy) return;
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  });
</script>

<section class="card">
  <h2>{t("captures.title")}{#if captures.length}<small class="muted count">{t("list.bottles", { count: bottles })}</small>{/if}</h2>
  {#if !ai.enabled}<p class="muted">{t("aiOff.short")}</p>{/if}
  {#if unread && ai.enabled}
    <button onclick={retryAll} disabled={retrying}>{t("captures.retryAll", { count: unread })}</button>
  {/if}
  {#if retryError}<p class="error" role="alert">{retryError}</p>{/if}
  {#if failed}
    <p class="error" role="alert">
      {t("load.error")} <button class="link" onclick={load}>{t("load.retry")}</button>
    </p>
  {/if}
  {#if queue.unsent.length}
    <a class="unsent" href="#/quick">{t("quick.unsent", { count: queue.unsent.length })} ›</a>
  {/if}
  {#if loaded && !captures.length}
    <p class="muted">{t("captures.empty")}</p>
    {#if ai.enabled}<a class="button" href="#/quick">{t("quick.start")}</a>{/if}
  {:else}
    <ul>
      {#each captures as c (c.id)}
        <li>
          <a href="#/captures/{c.id}">
            <img src={c.label_url} alt="" loading="lazy" />
            <span class="text">
              <strong>{fullWhiskeyTitle(c.fields) || t(`captures.status.${c.status}`)}</strong>
              <small class="muted">
                {t("list.bottles", { count: c.count })} · {formatMl(c.size_ml)}
                {#if c.status === "ready" && c.duplicate} · {t("captures.isDuplicate")}{/if}
              </small>
            </span>
            <span class="state {c.status}">{t(`captures.status.${c.status}`)}</span>
          </a>
        </li>
      {/each}
    </ul>
    {#if ai.enabled}<a class="button" href="#/quick">+ {t("quick.title")}</a>{/if}
  {/if}
</section>

<style>
  .unsent { color: var(--fail); }
  .card { display: grid; gap: 12px; }
  h2 { margin: 0; }
  .count { margin-left: 8px; font-size: 0.9rem; font-weight: 400; }
  ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }
  li a {
    display: flex; align-items: center; gap: 12px; padding: 10px 12px; min-height: 64px;
    border: 1px solid var(--border); border-radius: 12px; color: inherit; text-decoration: none;
  }
  img { width: 48px; height: 60px; object-fit: cover; border-radius: 8px; flex: none; background: var(--bg); }
  .text { display: grid; flex: 1; min-width: 0; }
  .text > * { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .state { font-size: 0.8rem; padding: 2px 10px; border-radius: 10px; border: 1px solid var(--border); white-space: nowrap; }
  .state.ready { background: var(--ok); border-color: var(--ok); color: var(--surface); }
  .state.failed, .state.limit, .state.unavailable { color: var(--fail); border-color: var(--fail); }
</style>
