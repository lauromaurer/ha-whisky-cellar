<script lang="ts">
  import { api, type WhiskeyDetail } from "./api";
  import { ai } from "./aiStatus.svelte";
  import { i18n, t } from "./i18n.svelte";
  import ProfileView from "./ProfileView.svelte";

  /** The whiskey's Profile on its page, which checks back while the AI writes it. */
  let { whiskey, onchange }: { whiskey: WhiskeyDetail; onchange: (whiskey: WhiskeyDetail) => void } = $props();

  let failed = $state(false);

  async function request(): Promise<void> {
    failed = false;
    try {
      onchange(await api.requestProfile(whiskey.id, i18n.lang));
    } catch {
      failed = true;
    }
  }
</script>

<section class="profile">
  <h3>{t("profile.title")}</h3>

  {#if whiskey.profile_status === "pending"}
    <p class="muted" aria-live="polite">{t("profile.pending")}</p>
  {:else if whiskey.profile}
    <ProfileView profile={whiskey.profile} />
    {#if ai.enabled}<button class="link again" onclick={request}>{t("profile.again")}</button>{/if}
  {:else}
    {#if whiskey.profile_status && whiskey.profile_status !== "ok"}
      <p class="muted">{t(`profile.status.${whiskey.profile_status}`)}</p>
    {:else}
      <p class="muted">{t("profile.hint")}</p>
    {/if}
    {#if ai.enabled}
      <button onclick={request}>✨ {t("profile.create")}</button>
    {:else}
      <p class="muted">{t("aiOff.short")}</p>
    {/if}
  {/if}
  {#if failed}<p class="error" role="alert">{t("error.generic")}</p>{/if}
</section>

<style>
  .profile { display: grid; gap: 10px; margin: 0 0 20px; padding-top: 16px; border-top: 1px solid var(--border); }
  h3 { margin: 0; font-size: 1.1rem; }
  .error { margin: 0; }
  .again { justify-self: start; font-size: 0.85rem; }
</style>
