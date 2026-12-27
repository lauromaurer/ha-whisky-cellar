<script lang="ts">
  import type { Profile } from "./api";
  import { formatMonths } from "./dates";
  import { i18n, t } from "./i18n.svelte";

  /** Shows a Profile; during capture also how long the open bottle stays good (the whiskey's page has its own block). */
  let { profile, open_months = null }: { profile: Profile; open_months?: number | null } = $props();

  const lang = $derived(i18n.lang);
  const scales = $derived(
    ([
      ["body", profile.body],
      ["sweetness", profile.sweetness],
      ["spice", profile.spice],
      ["fruit", profile.fruit],
    ] as const).filter(([, value]) => value !== null),
  );
</script>

{#if profile.summary[lang]}<p class="summary">{profile.summary[lang]}</p>{/if}

{#if profile.serving[lang]}<p class="fact">{t("profile.serving")}: {profile.serving[lang]}</p>{/if}

{#if open_months !== null}<p class="fact">{t("open.keeps")}: {formatMonths(open_months)}</p>{/if}

{#if profile.price_chf}
  <p class="fact">
    {t("profile.price")}: {profile.price_chf.low === profile.price_chf.high
      ? `CHF ${profile.price_chf.low}`
      : `CHF ${profile.price_chf.low}–${profile.price_chf.high}`}
    <small class="muted">({t("profile.estimate")})</small>
  </p>
{/if}

{#if scales.length}
  <dl class="scales">
    {#each scales as [name, value] (name)}
      <dt>{t(`profile.${name}`)}</dt>
      <dd aria-label="{value} / 5">
        {#each [1, 2, 3, 4, 5] as step (step)}<span class="pip" class:on={step <= (value ?? 0)}></span>{/each}
      </dd>
    {/each}
  </dl>
{/if}

{#if profile.aromas[lang].length}
  <h4>{t("profile.aromas")}</h4>
  <ul class="tags">{#each profile.aromas[lang] as aroma (aroma)}<li>{aroma}</li>{/each}</ul>
{/if}
{#if profile.pairings[lang].length}
  <h4>{t("profile.pairings")}</h4>
  <ul class="tags">{#each profile.pairings[lang] as pairing (pairing)}<li>{pairing}</li>{/each}</ul>
{/if}

<style>
  h4 { margin: 4px 0 0; font-size: 0.9rem; color: var(--muted); font-weight: 600; }
  .summary { margin: 0; font-style: italic; }
  .fact { margin: 0; }
  .scales { display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; margin: 0; align-items: center; }
  .scales dt { color: var(--muted); }
  .scales dd { margin: 0; display: flex; gap: 6px; }
  .pip { width: 14px; height: 14px; border-radius: 50%; border: 1.5px solid var(--whiskey); }
  .pip.on { background: var(--whiskey); }
  .tags { list-style: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 6px; }
  .tags li { padding: 4px 12px; border-radius: 14px; background: var(--whiskey-soft); font-size: 0.9rem; }
</style>
