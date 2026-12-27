<script lang="ts">
  // What is left in a Bottle: a bar in the colour of its type, and the amount in words.
  import type { Bottle, WhiskeyType } from "./api";
  import { t } from "./i18n.svelte";
  import { formatMl } from "./whiskey";

  let { bottle }: { bottle: Pick<Bottle, "size_ml" | "level_ml"> & { type: WhiskeyType } } = $props();
</script>

<span class="level">
  <span class="track" aria-hidden="true">
    <span class="left" style:width="{(bottle.level_ml / bottle.size_ml) * 100}%" style:background="var(--type-{bottle.type.replace('_', '-')})"></span>
  </span>
  <small>{t("open.level", { level: formatMl(bottle.level_ml), size: formatMl(bottle.size_ml) })}</small>
</span>

<style>
  .level { display: flex; align-items: center; gap: 10px; min-width: 0; }
  .track { flex: 1 1 60px; min-width: 40px; height: 10px; border-radius: 5px; overflow: hidden; background: var(--border); }
  .left { display: block; height: 100%; }
  small { flex: none; color: var(--muted); font-variant-numeric: tabular-nums; }
</style>
