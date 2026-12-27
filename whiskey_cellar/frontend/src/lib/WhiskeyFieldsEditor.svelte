<script lang="ts">
  import { t } from "./i18n.svelte";
  import TypeDot from "./TypeDot.svelte";
  import { WHISKEY_TYPES } from "./types";
  import type { WhiskeyFormValues } from "./whiskeyForm";

  /** The whiskey's own fields, shared by every whiskey form. */
  let { form = $bindable() }: { form: WhiskeyFormValues } = $props();

  const YEAR = "(18|19|20|21)[0-9][0-9]";
  const TRAITS = ["cask_strength", "non_chill_filtered", "natural_colour"] as const;
  let more = $state(false);
</script>

<label>{t("field.distillery")} *
  <input bind:value={form.distillery} required maxlength="200" autocomplete="off" />
</label>
<label>{t("field.name")}<input bind:value={form.name} maxlength="200" placeholder={t("field.nameHint")} autocomplete="off" /></label>

<fieldset>
  <legend>{t("field.type")}</legend>
  <div class="types">
    {#each WHISKEY_TYPES as type (type)}
      <button type="button" aria-pressed={form.type === type} onclick={() => (form.type = type)}>
        <TypeDot {type} size={14} />{t(`type.${type}`)}
      </button>
    {/each}
  </div>
</fieldset>

<div class="row">
  <label>{t("field.age")}
    <input bind:value={form.age_years} inputmode="numeric" pattern="[1-9][0-9]?|100" title="1–100" autocomplete="off" />
  </label>
  <label>{t("field.abv")}
    <input
      bind:value={form.abv} inputmode="decimal" pattern="([2-8][0-9]|9[0-4])([.,][0-9]{'{1,2}'})?|95" title="20–95" autocomplete="off"
    />
  </label>
</div>
<div class="row">
  <label>{t("field.country")}<input bind:value={form.country} maxlength="200" autocomplete="off" /></label>
  <label>{t("field.region")}<input bind:value={form.region} maxlength="200" autocomplete="off" /></label>
</div>
<label>{t("field.casks")}<input bind:value={form.casks} maxlength="200" placeholder={t("field.casksHint")} autocomplete="off" /></label>

<fieldset>
  <legend>{t("field.smokiness")}</legend>
  <div class="smoke">
    {#each [0, 1, 2, 3, 4, 5] as step (step)}
      <button
        type="button"
        aria-pressed={form.smokiness === step}
        aria-label={t(`smokiness.${step}`)}
        onclick={() => (form.smokiness = form.smokiness === step ? null : step)}
      >{step}</button>
    {/each}
  </div>
  <small class="muted">{form.smokiness === null ? t("smokiness.unknown") : t(`smokiness.${form.smokiness}`)}</small>
</fieldset>

<!-- A refused value in here must be seen: open the block before the browser points at it. -->
<details bind:open={more} oninvalidcapture={() => (more = true)}>
  <summary>{t("field.more")}</summary>
  <div class="more">
    <label>{t("field.bottler")}<input bind:value={form.bottler} maxlength="200" placeholder={t("field.bottlerHint")} autocomplete="off" /></label>
    <div class="row three">
      <label>{t("field.distilled")}
        <input bind:value={form.distilled_year} inputmode="numeric" pattern={YEAR} title="1998" autocomplete="off" />
      </label>
      <label>{t("field.bottled")}
        <input bind:value={form.bottled_year} inputmode="numeric" pattern={YEAR} title="2014" autocomplete="off" />
      </label>
      <label>{t("field.batch")}<input bind:value={form.batch} maxlength="200" autocomplete="off" /></label>
    </div>
    {#each TRAITS as trait (trait)}
      <fieldset>
        <legend>{t(`field.${trait}`)}</legend>
        <div class="answers">
          {#each [true, false, null] as answer (answer)}
            <button type="button" aria-pressed={form[trait] === answer} onclick={() => (form[trait] = answer)}>
              {t(answer === null ? "answer.unknown" : answer ? "answer.yes" : "answer.no")}
            </button>
          {/each}
        </div>
      </fieldset>
    {/each}
  </div>
</details>

<style>
  .row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; align-items: end; }
  .three { grid-template-columns: repeat(3, 1fr); }
  @media (max-width: 480px) {
    .three { grid-template-columns: 1fr 1fr; }
    .three label:last-child { grid-column: 1 / -1; }
  }
  label { min-width: 0; }
  .types { display: grid; grid-template-columns: repeat(auto-fill, minmax(128px, 1fr)); gap: 8px; }
  .types button { gap: 8px; padding: 0 10px; }
  .smoke { display: grid; grid-template-columns: repeat(6, 1fr); gap: 6px; margin-bottom: 4px; }
  .smoke button { padding: 0; font-variant-numeric: tabular-nums; }
  button[aria-pressed="true"] { border-color: var(--whiskey); background: var(--whiskey-soft); font-weight: 600; }
  summary { min-height: 48px; display: flex; align-items: center; cursor: pointer; color: var(--whiskey); }
  summary::before { content: "›"; margin-right: 8px; transition: rotate 0.15s; }
  details[open] summary::before { rotate: 90deg; }
  .more { display: grid; gap: 14px; }
  .answers { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
  .answers button { min-height: 44px; padding: 0 6px; }
</style>
