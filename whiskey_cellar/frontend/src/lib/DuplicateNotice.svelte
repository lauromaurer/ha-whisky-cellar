<script lang="ts">
  import type { Duplicate } from "./api";
  import { fullWhiskeyTitle } from "./whiskey";
  import { t } from "./i18n.svelte";

  /** "This whiskey is already in the cellar": one tap adds the new bottles to it. */
  let {
    duplicate,
    count,
    busy = false,
    onadd,
  }: { duplicate: Duplicate; count: number; busy?: boolean; onadd: () => void } =
    $props();

  const details = $derived(
    [duplicate.bottler, duplicate.batch, duplicate.distilled_year, t("list.bottles", { count: duplicate.bottle_count })].filter(Boolean).join(" · "),
  );
</script>

<div class="duplicate" role="status">
  <p>
    <strong>{t("duplicate.exists")}</strong>
    <a href="#/whiskey/{duplicate.id}">{fullWhiskeyTitle(duplicate)}</a>
    ({details})
  </p>
  <button type="button" class="primary" onclick={onadd} disabled={busy}>
    + {t("bottles.add", { count })}
  </button>
  <small class="muted">{t("duplicate.orNew")}</small>
</div>

<style>
  .duplicate {
    display: grid; gap: 8px; padding: 12px 14px; border-radius: 12px;
    border: 1px solid var(--whiskey); background: var(--whiskey-soft);
  }
  p { margin: 0; }
  a { color: inherit; }
</style>
