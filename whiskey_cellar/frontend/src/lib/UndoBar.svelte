<script lang="ts">
  // After "Bottle is empty": says so and takes it back if it was a slip.
  import { api, type BottleResult } from "./api";
  import { t } from "./i18n.svelte";
  import { errorText } from "./storage";
  import { fullWhiskeyTitle } from "./whiskey";

  let { result, onundone, onclose }: { result: BottleResult; onundone: () => void; onclose: () => void } = $props();

  let busy = $state(false);
  let message = $state("");

  async function undo(): Promise<void> {
    if (busy) return;
    busy = true;
    message = "";
    try {
      await api.unfinishBottle(result.bottle.id);
      onundone();
      onclose();
    } catch (err) {
      message = errorText(err);
    } finally {
      busy = false;
    }
  }
</script>

<div class="bar" role="status">
  <span>{t("finished.done", { whiskey: fullWhiskeyTitle(result.whiskey) })}</span>
  <span class="buttons">
    <button onclick={undo} disabled={busy}>↩ {t("finished.undo")}</button>
    <button class="close" onclick={onclose} aria-label={t("storage.close")}>✕</button>
  </span>
  {#if message}<p class="error" role="alert">{message}</p>{/if}
</div>

<style>
  .bar {
    position: sticky; top: 8px; z-index: 5; margin-bottom: 12px; padding: 8px 8px 8px 14px;
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px 12px;
    border-radius: 14px; background: var(--whiskey-soft); border: 1px solid var(--whiskey);
  }
  .bar > span:first-child { flex: 1 1 160px; }
  .buttons { display: flex; gap: 6px; }
  .close { width: 48px; padding: 0; }
  p { flex-basis: 100%; margin: 0; }
</style>
