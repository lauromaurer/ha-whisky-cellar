<script lang="ts">
  // Whiskeys tab, table view: compact columns, sortable by tapping a header.
  import type { Whiskey } from "./api";
  import OpenBadge from "./OpenBadge.svelte";
  import { sortWhiskeys, type SortKey } from "./listFilter";
  import { formatAbv, originOf, whiskeyTitle } from "./whiskey";
  import { go } from "./router.svelte";
  import { t } from "./i18n.svelte";
  import TypeDot from "./TypeDot.svelte";

  let { whiskeys }: { whiskeys: Whiskey[] } = $props();

  let key = $state<SortKey>("distillery");
  let ascending = $state(true);
  const sorted = $derived(sortWhiskeys(whiskeys, key, ascending));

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
      {#each sorted as whiskey (whiskey.id)}
        <tr onclick={() => go(`/whiskey/${whiskey.id}`)}>
          <td><TypeDot type={whiskey.type} size={14} /><span class="sr-only">{t(`type.${whiskey.type}`)}</span></td>
          <td><a href="#/whiskey/{whiskey.id}">{whiskey.distillery}</a><small class="muted">{whiskey.bottler}</small></td>
          <td>{whiskeyTitle(whiskey)}</td>
          <td class="number wide">{formatAbv(whiskey.abv)}</td>
          <td class="wide">{originOf(whiskey)}</td>
          <td class="number wide">{whiskey.smokiness ?? ""}</td>
          <td class="wide">{#if whiskey.open_bottle}<OpenBadge open_months={whiskey.open_months} bottle={whiskey.open_bottle} />{/if}</td>
          <td class="number">{whiskey.bottle_count}</td>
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
  tbody tr:active { background: var(--whiskey-soft); }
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
