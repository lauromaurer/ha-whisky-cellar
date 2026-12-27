<script lang="ts">
  // Whiskies tab, table view: compact columns, sortable by tapping a header.
  import type { Whisky } from "./api";
  import OpenBadge from "./OpenBadge.svelte";
  import { sortWhiskies, type SortKey } from "./listFilter";
  import { formatAbv, originOf, whiskyTitle } from "./whisky";
  import { go } from "./router.svelte";
  import { t } from "./i18n.svelte";
  import TypeDot from "./TypeDot.svelte";

  let { whiskies }: { whiskies: Whisky[] } = $props();

  let key = $state<SortKey>("distillery");
  let ascending = $state(true);
  const sorted = $derived(sortWhiskies(whiskies, key, ascending));

  function sortBy(column: SortKey): void {
    if (key === column) ascending = !ascending;
    else {
      key = column;
      ascending = true;
    }
  }

  // "wide" columns are hidden on a phone.
  const COLUMNS: { key: SortKey; wide?: boolean; number?: boolean }[] = [
    { key: "type" },
    { key: "distillery" },
    { key: "name" },
    { key: "abv", number: true, wide: true },
    { key: "region", wide: true },
    { key: "smokiness", number: true, wide: true },
    { key: "open", wide: true },
    { key: "count", number: true },
  ];
</script>

<div class="scroll">
  <table>
    <thead>
      <tr>
        {#each COLUMNS as column (column.key)}
          <th
            class:wide={column.wide}
            class:number={column.number}
            aria-sort={key === column.key ? (ascending ? "ascending" : "descending") : undefined}
          >
            <button onclick={() => sortBy(column.key)}>
              {t(`table.${column.key}`)}{#if key === column.key}<span aria-hidden="true">{ascending ? " ▲" : " ▼"}</span>{/if}
            </button>
          </th>
        {/each}
      </tr>
    </thead>
    <tbody>
      {#each sorted as whisky (whisky.id)}
        <tr onclick={() => go(`/whisky/${whisky.id}`)}>
          <td><TypeDot type={whisky.type} size={14} /><span class="sr-only">{t(`type.${whisky.type}`)}</span></td>
          <td><a href="#/whisky/{whisky.id}">{whisky.distillery}</a><small class="muted">{whisky.bottler}</small></td>
          <td>{whiskyTitle(whisky)}</td>
          <td class="number wide">{formatAbv(whisky.abv)}</td>
          <td class="wide">{originOf(whisky)}</td>
          <td class="number wide">{whisky.smokiness ?? ""}</td>
          <td class="wide">{#if whisky.open_bottle}<OpenBadge open_months={whisky.open_months} bottle={whisky.open_bottle} />{/if}</td>
          <td class="number">{whisky.bottle_count}</td>
        </tr>
      {/each}
    </tbody>
  </table>
</div>

<style>
  .scroll { overflow-x: auto; background: var(--surface); border: 1px solid var(--border); border-radius: 14px; }
  table { width: 100%; border-collapse: collapse; font-size: 0.95rem; }
  th, td { padding: 10px 12px; text-align: left; white-space: nowrap; border-bottom: 1px solid var(--border); }
  tbody tr:last-child td { border-bottom: none; }
  th { position: sticky; top: 0; background: var(--surface); }
  th button {
    all: unset; cursor: pointer; font-weight: 600; font-size: 0.85rem; color: var(--muted);
    min-height: 32px; display: inline-flex; align-items: center;
  }
  th[aria-sort] button { color: var(--text); }
  .number { text-align: right; font-variant-numeric: tabular-nums; }
  th.number button { justify-content: flex-end; width: 100%; }
  @media (min-width: 640px) {
    td:nth-child(2), td:nth-child(3), td:nth-child(5) { white-space: normal; }
    td:nth-child(2) { min-width: 9em; }
  }
  td small { display: block; font-size: 0.8rem; overflow: hidden; text-overflow: ellipsis; }
  td a { color: inherit; text-decoration: none; font-weight: 600; }
  tbody tr { cursor: pointer; }
  tbody tr:active { background: var(--whisky-soft); }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  /* A phone shows everything without scrolling sideways: fixed columns, long names cut. */
  @media (max-width: 639px) {
    .wide { display: none; }
    table { table-layout: fixed; }
    th, td { padding: 10px 6px; overflow: hidden; text-overflow: ellipsis; }
    th:first-child { width: 34px; }
    th:first-child button { font-size: 0; } /* only the sort arrow fits */
    th:first-child button span { font-size: 0.85rem; }
    th:last-child { width: 64px; }
  }
</style>
