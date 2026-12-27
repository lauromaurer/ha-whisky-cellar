<script lang="ts">
  // Settings: tabs Preferences · AI · Data · Info. AI and Data are for HA administrators (the
  // app checks it again on every request); everyone else gets the other two.
  import { t } from "../lib/i18n.svelte";
  import { SETTINGS_TABS, type SettingsTab } from "../lib/router.svelte";
  import AiSettings from "./AiSettings.svelte";
  import DataSettings from "./DataSettings.svelte";
  import Info from "./Info.svelte";
  import PreferenceSettings from "./PreferenceSettings.svelte";
  import SystemCheck from "./SystemCheck.svelte";

  let { tab, isAdmin, version }: { tab: SettingsTab; isAdmin: boolean; version: string } = $props();

  const FOR_ADMINS: SettingsTab[] = ["ai", "data"];
  const tabs = $derived(SETTINGS_TABS.filter((x) => isAdmin || !FOR_ADMINS.includes(x)));
  const shown = $derived(tabs.includes(tab) ? tab : "preferences");
</script>

<h2 class="page-title">{t("settings.page")}</h2>

<nav class="tabs" aria-label={t("settings.page")}>
  {#each tabs as item (item)}
    <a href="#/settings/{item}" aria-current={shown === item ? "page" : undefined}>{t(`settings.tab.${item}`)}</a>
  {/each}
</nav>
{#if isAdmin}
  <a class="button wide setup" href="#/storage/setup">{t("storage.setup")} ›</a>
{/if}

{#if shown === "preferences"}
  <PreferenceSettings />
{:else if shown === "ai"}
  <AiSettings />
  <div class="check"><SystemCheck /></div>
{:else if shown === "data"}
  <DataSettings />
{:else}
  <Info {version} />
{/if}

<style>
  .page-title { margin: 0 0 12px; font-size: 1.4rem; }
  .tabs { display: flex; gap: 4px; margin-bottom: 16px; padding: 4px; border-radius: 12px; background: var(--surface); border: 1px solid var(--border); }
  .tabs a {
    flex: 1; min-height: 44px; display: grid; place-items: center; border-radius: 9px;
    color: var(--muted); text-decoration: none; font-weight: 600; font-size: 0.95rem;
  }
  .tabs a[aria-current="page"] { background: var(--whiskey-soft); color: var(--text); }
  .setup { margin-bottom: 16px; }
  .check { margin-top: 16px; }
</style>
