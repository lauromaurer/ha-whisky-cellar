<script lang="ts">
  // The main tabs as icons (names are in aria-label and title, and App.svelte shows the
  // current tab's title below).
  import { t } from "./i18n.svelte";
  import { router, type Tab } from "./router.svelte";

  const TABS: { tab: Tab; href: string; label: string }[] = [
    { tab: "whiskeys", href: "#/", label: "nav.whiskeys" },
    { tab: "storage", href: "#/storage", label: "nav.storage" },
    { tab: "open", href: "#/open", label: "nav.open" },
    { tab: "tastings", href: "#/tastings", label: "nav.tastings" },
    { tab: "stats", href: "#/stats", label: "nav.stats" },
  ];
</script>

<nav class="tabs" aria-label={t("nav.tabs")}>
  {#each TABS as item (item.tab)}
    <a
      href={item.href}
      aria-current={router.tab === item.tab ? "page" : undefined}
      aria-label={t(item.label)}
      title={t(item.label)}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        {#if item.tab === "whiskeys"}
          <path d="M10 2.5h4v2.3h-4Z M10.4 4.8v3.4C10.4 9.6 7 9.8 7 12.6V20a1.5 1.5 0 0 0 1.5 1.5h7A1.5 1.5 0 0 0 17 20v-7.4c0-2.8-3.4-3-3.4-4.4V4.8 M7 14.5h10" />
        {:else if item.tab === "storage"}
          <path d="M4 3h16v18H4Z M4 9h16 M4 15h16 M8 9V5.5 M11 9V6.5 M15 15v-3.5 M9 21v-3.5 M13 21v-3.5" />
        {:else if item.tab === "open"}
          <path d="M10 7.5v1.2c0 1.4-3 1.8-3 4.4V20a1.5 1.5 0 0 0 1.5 1.5h7A1.5 1.5 0 0 0 17 20v-6.9c0-2.6-3-3-3-4.4V7.5 M9.5 7.5h5 M7 17h10 M15.5 2l3 1.3-1 2.4-3-1.3Z" />
        {:else if item.tab === "tastings"}
          <path d="M5 5.5h14l-1.4 13a1.7 1.7 0 0 1-1.7 1.5H8.1a1.7 1.7 0 0 1-1.7-1.5Z M5.8 13h12.4" />
        {:else}
          <path d="M4 20.5h16 M7 17v-5 M12 17V6.5 M17 17V9.5" />
        {/if}
      </svg>
    </a>
  {/each}
</nav>

<style>
  .tabs {
    display: flex; gap: 4px; margin-bottom: 14px; padding: 4px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
  }
  .tabs a {
    flex: 1 1 0; min-width: 0; min-height: 48px; display: flex; align-items: center; justify-content: center;
    border-radius: 10px; color: var(--muted); text-decoration: none;
  }
  .tabs a[aria-current="page"] { background: var(--whiskey-soft); color: var(--whiskey); }
  svg {
    width: 26px; height: 26px; fill: none; stroke: currentColor; stroke-width: 1.6;
    stroke-linecap: round; stroke-linejoin: round;
  }
</style>
