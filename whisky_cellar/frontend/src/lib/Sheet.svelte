<script module lang="ts">
  /** The sheets shown now, the top one last. */
  const shown: HTMLDialogElement[] = [];
  /** What had the focus before each sheet opened. */
  const openers = new WeakMap<Element, Element | null>();

  /** Back to the opener; when that was in a sheet that is gone too, to what opened that one. */
  function focusBack(sheet: Element): void {
    let opener: Element | null | undefined = openers.get(sheet);
    while (opener && !opener.isConnected) {
      const gone = opener.closest("dialog");
      opener = gone && openers.get(gone);
    }
    // A button disabled while it worked has lost the focus: then at least stay in the sheet below.
    if (!opener || opener === document.body) opener = shown.at(-1)?.querySelector(".close");
    if (opener instanceof HTMLElement) opener.focus({ preventScroll: true });
  }
</script>

<script lang="ts">
  // A card over the page (bottom sheet on the iPhone, centred on the iPad). Esc, ✕ or a tap beside
  // it closes it. A modal <dialog>: the browser keeps the focus inside, makes the page behind inert
  // and puts a sheet opened later on top.
  import type { Snippet } from "svelte";
  import { t } from "./i18n.svelte";

  let { title, onclose, children }: { title: string; onclose: () => void; children: Snippet } = $props();

  const opener = document.activeElement;
  let dialog: HTMLDialogElement;

  $effect(() => {
    const sheet = dialog;
    openers.set(sheet, opener);
    sheet.showModal();
    shown.push(sheet);
    return () => {
      shown.splice(shown.indexOf(sheet), 1);
      focusBack(sheet);
    };
  });

  /** Esc closes the top sheet only. Left to the browser, one press can close two. */
  function keydown(event: KeyboardEvent): void {
    if (event.key !== "Escape" || event.isComposing || event.defaultPrevented || shown.at(-1) !== dialog) return;
    event.preventDefault();
    onclose();
  }

  /** The back gesture on Android. The parent closes, as it may have to save first. (A file field's "cancel" bubbles up here too.) */
  function cancel(event: Event): void {
    if (event.target !== dialog) return;
    event.preventDefault();
    onclose();
  }

  /** A second back gesture closes in any case; then it stays open until the parent removes it. */
  function closed(): void {
    if (!dialog?.isConnected) return;
    dialog.showModal();
    onclose();
  }

  // Beside the card only the dialog itself is hit. The press must start there as well:
  // selecting text or dragging a level out of the card must not close it.
  let pressedBeside = false;
</script>

<svelte:window onkeydown={keydown} />

<!-- The keyboard's way to close is Esc. -->
<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
<dialog
  bind:this={dialog}
  aria-label={title}
  oncancel={cancel}
  onclose={closed}
  onpointerdown={(e) => (pressedBeside = e.target === dialog)}
  onclick={(e) => { if (pressedBeside && e.target === dialog) onclose(); }}
>
  <div class="sheet">
    <header>
      <h3>{title}</h3>
      <button class="close" onclick={onclose} aria-label={t("storage.close")}>✕</button>
    </header>
    <div class="body">{@render children()}</div>
  </div>
</dialog>

<style>
  dialog {
    position: fixed; inset: auto 0 0; width: auto; max-width: none; max-height: 85vh; margin: 0; padding: 0;
    border: 0; border-radius: 18px 18px 0 0; background: var(--surface); color: inherit; overflow: hidden;
  }
  dialog[open] { display: flex; }
  dialog::backdrop { background: rgb(0 0 0 / 0.4); }
  .sheet {
    flex: 1; min-width: 0; display: flex; flex-direction: column;
    padding: 16px 16px max(16px, env(safe-area-inset-bottom));
  }
  @media (min-width: 640px) {
    dialog {
      inset: 50% auto auto 50%; transform: translate(-50%, -50%);
      width: min(560px, calc(100vw - 32px)); max-height: 80vh; border-radius: 18px;
    }
  }
  header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 8px; }
  h3 { margin: 0; font-size: 1.2rem; }
  .close { width: 48px; padding: 0; }
  .body { overflow: hidden auto; overscroll-behavior: contain; display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; }
</style>
