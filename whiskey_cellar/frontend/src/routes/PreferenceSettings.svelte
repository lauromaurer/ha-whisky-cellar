<script lang="ts">
  // Preferences of the household: the usual pour, and how many water drops make 1 ml. For everyone.
  import { api } from "../lib/api";
  import { Action } from "../lib/action.svelte";
  import { calibrate, CALIBRATION_ML, MAX_DROPS_PER_ML, MIN_DROPS_PER_ML } from "../lib/drops";
  import { t } from "../lib/i18n.svelte";
  import { preferences, setPreferences } from "../lib/preferences.svelte";
  import { formatMl } from "../lib/whiskey";

  const USUAL_POURS = [20, 30, 40, 50];

  let pour = $state<number | null>(null);
  let dropsPerMl = $state<number | null>(null);
  let failed = $state(false);
  let saved = $state(false);
  const action = new Action();

  async function load(): Promise<void> {
    failed = false;
    try {
      setPreferences(await api.getPreferences());
      ({ pour_ml: pour, drops_per_ml: dropsPerMl } = preferences);
    } catch {
      failed = true;
    }
  }
  load();

  function takeCount(event: Event): void {
    dropsPerMl = calibrate((event.currentTarget as HTMLInputElement).valueAsNumber) ?? dropsPerMl;
  }

  function save(event: SubmitEvent): void {
    event.preventDefault();
    if (pour === null || dropsPerMl === null) return;
    const change = { pour_ml: pour, drops_per_ml: dropsPerMl };
    saved = false;
    action.run(async () => {
      setPreferences(await api.savePreferences(change));
      saved = true;
    });
  }
</script>

<section class="card">
  {#if failed}
    <p class="error" role="alert">{t("load.error")} <button class="link" onclick={load}>{t("load.retry")}</button></p>
  {:else if pour !== null || dropsPerMl !== null}
    <form onsubmit={save} oninput={() => (saved = false)}>
      <h3>{t("preferences.pour")}</h3>
      <p class="muted">{t("preferences.pourHint")}</p>
      <div class="chips" role="group" aria-label={t("preferences.pour")}>
        {#each USUAL_POURS as ml (ml)}
          <button type="button" aria-pressed={pour === ml} onclick={() => ((pour = ml), (saved = false))}>{formatMl(ml)}</button>
        {/each}
      </div>
      <label>{t("preferences.pourMl")}<input type="number" inputmode="numeric" bind:value={pour} min="5" max="200" step="1" required /></label>

      <h3>{t("preferences.drops")}</h3>
      <p class="muted">{t("preferences.dropsHint")}</p>
      <label>{t("preferences.dropsPerMl")}
        <input type="number" inputmode="decimal" bind:value={dropsPerMl} min={MIN_DROPS_PER_ML} max={MAX_DROPS_PER_ML} step="0.1" required />
      </label>
      <div class="calibrate">
        <strong>{t("preferences.calibrate")}</strong>
        <p class="muted">{t("preferences.calibrateHint", { ml: CALIBRATION_ML })}</p>
        <label>{t("preferences.counted", { ml: CALIBRATION_ML })}
          <input type="number" inputmode="numeric" oninput={takeCount} min={MIN_DROPS_PER_ML * CALIBRATION_ML} max={MAX_DROPS_PER_ML * CALIBRATION_ML} />
        </label>
      </div>

      {#if action.message}<p class="error" role="alert">{action.message}</p>{/if}
      <button class="primary" disabled={action.busy}>{action.busy ? t("form.saving") : t("form.save")}</button>
      {#if saved}<p class="ok" role="status">✓ {t("settings.saved")}</p>{/if}
    </form>
  {/if}
</section>

<style>
  form { display: grid; gap: 12px; }
  h3 { margin: 0; font-size: 1.1rem; }
  h3:not(:first-child) { margin-top: 12px; padding-top: 18px; border-top: 1px solid var(--border); }
  p { margin: 0; font-size: 0.95rem; }
  .chips { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
  .chips button { padding: 0 4px; }
  .chips button[aria-pressed="true"] { border-color: var(--whiskey); background: var(--whiskey-soft); font-weight: 600; }
  .calibrate { display: grid; gap: 8px; padding: 14px; border-radius: 12px; background: var(--whiskey-soft); }
  .ok { color: var(--ok); }
</style>
