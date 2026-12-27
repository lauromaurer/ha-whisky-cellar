<script lang="ts">
  // How long an open bottle stays good: good until …, finish soon or past its best.
  // Shows nothing without advice or for a bottle that is not open.
  import type { Bottle } from "./api";
  import { formatMonthYear } from "./format";
  import { t } from "./i18n.svelte";
  import { goodUntil, openState } from "./openAdvice";

  interface Props {
    open_months: number | null;
    bottle: Pick<Bottle, "size_ml" | "level_ml" | "opened_at">;
  }
  let { open_months, bottle }: Props = $props();

  const today = new Date();
  const state = $derived(openState(open_months, bottle, today));
  const until = $derived(goodUntil(open_months, bottle));
</script>

{#if state && until}
  <span class="badge {state}">{t(`open.${state}`, { date: formatMonthYear(until) })}</span>
{/if}

<style>
  .badge {
    display: inline-block; font-size: 0.8rem; line-height: 1.5; padding: 1px 10px; border-radius: 10px;
    border: 1px solid var(--border); background: var(--surface); color: var(--text); white-space: nowrap;
  }
  .soon { background: var(--whiskey-soft); border-color: var(--whiskey); }
  .past { color: var(--fail); border-color: var(--fail); }
</style>
