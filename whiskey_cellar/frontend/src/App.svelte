<script lang="ts">
  import { untrack } from "svelte";
  import { api } from "./lib/api";
  import { ai, refreshAiStatus } from "./lib/aiStatus.svelte";
  import { i18n, LANGS, setLang, t } from "./lib/i18n.svelte";
  import { router } from "./lib/router.svelte";
  import PairIcon from "./lib/PairIcon.svelte";
  import PairingSheet from "./lib/PairingSheet.svelte";
  import { refreshPreferences } from "./lib/preferences.svelte";
  import { closePairing, openPairing, pairingSheet } from "./lib/pairingState.svelte";
  import TabBar from "./lib/TabBar.svelte";
  import CaptureList from "./routes/CaptureList.svelte";
  import CaptureReview from "./routes/CaptureReview.svelte";
  import Storage from "./routes/Storage.svelte";
  import StorageSetup from "./routes/StorageSetup.svelte";
  import OpenList from "./routes/OpenList.svelte";
  import QuickCapture from "./routes/QuickCapture.svelte";
  import Settings from "./routes/Settings.svelte";
  import Stats from "./routes/Stats.svelte";
  import TastingList from "./routes/TastingList.svelte";
  import WhiskeyDetail from "./routes/WhiskeyDetail.svelte";
  import WhiskeyForm from "./routes/WhiskeyForm.svelte";
  import WhiskeyList from "./routes/WhiskeyList.svelte";

  refreshAiStatus();
  refreshPreferences();
  let version = $state("");
  api.health().then((h) => (version = h.version), () => (version = "?"));

  // Only HA administrators see the AI and data settings (the app checks it again on every request).
  let isAdmin = $state(false);
  api.me().then((me) => (isAdmin = me.is_admin), () => (isAdmin = false));

  const route = $derived(router.route);
  /** Top-level pages (tabs) get the add button; sub-pages get a back button. */
  const onTab = $derived(route.name === router.tab);

  /** The current tab's title, below the icon tab bar. */
  const TAB_TITLES = { whiskeys: "nav.whiskeys", storage: "nav.storage", open: "nav.open", tastings: "nav.tastings", stats: "nav.stats" };

  // A pop-up belongs to the page it was opened on: going elsewhere (back button, a link) closes it.
  $effect(() => {
    void router.route;
    untrack(closePairing);
  });
</script>

<main>
  <header>
    <a class="brand" href="#/">
      <svg class="logo" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M10 2.5h4v2.3h-4Z M10.4 4.8v3.4C10.4 9.6 7 9.8 7 12.6V20a1.5 1.5 0 0 0 1.5 1.5h7A1.5 1.5 0 0 0 17 20v-7.4c0-2.8-3.4-3-3.4-4.4V4.8 M7 14.5h10" />
      </svg>
      <h1>{t("app.title")}</h1>
    </a>
    <nav>
      {#if onTab}
        <button class="icon pair" class:off={!ai.enabled} onclick={() => openPairing()} aria-label={t("pairing.open")} title={t("pairing.open")}>
          <PairIcon />
        </button>
        <a class="button primary icon" href="#/add" aria-label={t("nav.add")} title={t("nav.add")}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
        </a>
      {:else}
        <button onclick={() => history.back()}>‹ {t("nav.back")}</button>
      {/if}
      {#if route.name !== "settings"}
        <a class="button icon" href="#/settings" aria-label={t("nav.settings")} title={t("nav.settings")}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="3.2" />
            <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" />
          </svg>
        </a>
      {/if}
    </nav>
  </header>

  <TabBar />
  {#if pairingSheet.open}<PairingSheet entry={pairingSheet.entry} onclose={closePairing} />{/if}
  {#if onTab}<h2 class="page-title">{t(TAB_TITLES[router.tab])}</h2>{/if}

  {#if route.name === "storage"}
    <Storage {isAdmin} highlight={route.whiskeyId} />
  {:else if route.name === "storageSetup"}
    <StorageSetup />
  {:else if route.name === "whiskeys"}
    <WhiskeyList />
  {:else if route.name === "open"}
    <OpenList />
  {:else if route.name === "tastings"}
    <TastingList />
  {:else if route.name === "stats"}
    <Stats />
  {:else if route.name === "add"}
    <WhiskeyForm />
  {:else if route.name === "edit"}
    {#key route.whiskeyId}<WhiskeyForm whiskeyId={route.whiskeyId} />{/key}
  {:else if route.name === "whiskey"}
    {#key route.whiskeyId}<WhiskeyDetail id={route.whiskeyId} />{/key}
  {:else if route.name === "quick"}
    <QuickCapture />
  {:else if route.name === "captures"}
    <CaptureList />
  {:else if route.name === "capture"}
    {#key route.id}<CaptureReview id={route.id} />{/key}
  {:else if route.name === "settings"}
    <Settings tab={route.tab} {isAdmin} {version} />
  {/if}

  <footer class="muted">
    <div class="lang" role="group" aria-label={t("lang.label")}>
      {#each LANGS as lang (lang)}
        <button aria-pressed={i18n.lang === lang} onclick={() => setLang(lang)}>{lang.toUpperCase()}</button>
      {/each}
    </div>
    {#if version}<a href="#/settings/info" title={t("info.title")}>{t("app.version", { version })}</a>{/if}
  </footer>
</main>

<style>
  header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
  header nav { display: flex; gap: 8px; align-items: center; }
  .icon { padding: 0; width: 48px; display: inline-grid; place-items: center; }
  .primary.icon svg { stroke-width: 2.4; stroke-linecap: round; }
  /* AI switched off: still tappable, the pop-up explains how to switch it on. */
  .pair.off { opacity: 0.45; filter: grayscale(1); }
  .pair { background: var(--whiskey-soft); border-color: var(--whiskey-soft); color: var(--whiskey); }
  .icon svg { width: 24px; height: 24px; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linejoin: round; }
  .page-title { margin: 0 0 12px; font-size: 1.4rem; }
  .brand { display: flex; align-items: center; gap: 10px; color: inherit; text-decoration: none; }
  .logo {
    width: 36px; height: 36px; flex: none; fill: none; stroke: var(--whiskey);
    stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round;
  }
  h1 { margin: 0; font-size: 1.6rem; letter-spacing: -0.01em; }
  /* The name and three buttons side by side on the narrowest phones. */
  header nav button { white-space: nowrap; }
  @media (max-width: 480px) {
    header, header nav { gap: 6px; }
    .brand { gap: 6px; min-width: 0; }
    .logo { width: 28px; height: 28px; }
    h1 { font-size: 1.25rem; }
  }
  footer {
    margin-top: 32px; display: flex; flex-wrap: wrap; gap: 16px;
    align-items: center; justify-content: center; font-size: 0.9rem;
  }
  footer a { color: inherit; }
  .lang { display: flex; border: 1px solid var(--border); border-radius: 12px; overflow: hidden; }
  .lang button { border: 0; border-radius: 0; min-width: 52px; min-height: 40px; font-weight: 600; }
  .lang button[aria-pressed="true"] { background: var(--whiskey); color: var(--whiskey-contrast); }
</style>
