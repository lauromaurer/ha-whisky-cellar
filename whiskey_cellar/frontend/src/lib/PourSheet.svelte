<script lang="ts">
  // Pour a dram from one bottle: the amount and, if wanted, the water for it.
  import { untrack } from "svelte";
  import { Action } from "./action.svelte";
  import { api, type Bottle, type BottleResult, type WhiskeyBrief } from "./api";
  import { t } from "./i18n.svelte";
  import PourAmount from "./PourAmount.svelte";
  import { preferences } from "./preferences.svelte";
  import Sheet from "./Sheet.svelte";
  import WaterFields from "./WaterFields.svelte";
  import { formatMl, fullWhiskeyTitle } from "./whiskey";

  interface Props {
    bottle: Bottle;
    whiskey: WhiskeyBrief;
    onclose: () => void;
    onpoured: (result: BottleResult) => void;
    /** Start with this amount instead of the usual pour. */
    amount?: number;
  }
  let { bottle, whiskey, onclose, onpoured, amount = preferences.pour_ml }: Props = $props();

  let ml = $state(untrack(() => amount));
  let drops = $state<number | null>(null);
  let drunkAbv = $state<number | null>(null);
  const action = new Action();

  /** Not more than what is left. */
  const taken = $derived(Math.min(ml, bottle.level_ml));

  const pour = () =>
    action.run(async () => onpoured(await api.pour(bottle.id, ml, { water_drops: drops, drunk_abv: drunkAbv })));
</script>

<Sheet title={t("pour.title")} {onclose}>
  <p>
    <strong>{fullWhiskeyTitle(whiskey)}</strong>
    <span class="muted">{t("pour.left", { level: formatMl(bottle.level_ml), size: formatMl(bottle.size_ml) })}</span>
  </p>
  {#if bottle.keep_sealed}
    <p>{t("pour.keepSealed")}</p>
  {:else}
    <PourAmount bind:amount={ml} min={bottle.state === "open" ? 0 : 5} />
    {#if ml > bottle.level_ml}<p class="muted">{t("pour.onlyLeft", { level: formatMl(bottle.level_ml) })}</p>{/if}
    <WaterFields bind:drops bind:drunkAbv ml={taken} abv={whiskey.abv} />
    {#if bottle.state === "sealed"}<p class="muted">{t("pour.opens")}</p>{/if}
    {#if action.message}<p class="error" role="alert">{action.message}</p>{/if}
    <button class="primary pour" onclick={pour} disabled={action.busy}>
      {taken ? t("pour.button", { amount: formatMl(taken) }) : t("pour.onlyNote")}
    </button>
  {/if}
</Sheet>

<style>
  p { margin: 0; }
  p span { display: block; }
  .pour { min-height: 56px; font-size: 1.1rem; }
</style>
