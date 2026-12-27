<script lang="ts" module>
  /** The whiskey last looked at: coming back to the overview continues there. */
  let lastId: number | null = null;
</script>

<script lang="ts">
  import { onMount, untrack } from "svelte";
  import { prefersReducedMotion } from "svelte/motion";
  import type { Whiskey } from "./api";
  import BottleDrawing from "./BottleDrawing.svelte";
  import type { BottleFlowScene } from "./bottleFlowScene";
  import { lookOf } from "./bottleShape";
  import type { LabelText } from "./labelText";
  import { t } from "./i18n.svelte";
  import { whiskeyTitle } from "./whiskey";

  /** Scroll through the whiskeys in 3D: swipe, wheel or arrow keys; a tap on the middle one opens it. */
  let { whiskeys, onselect }: { whiskeys: Whiskey[]; onselect: (id: number) => void } = $props();

  let host: HTMLDivElement | undefined = $state();
  let row: HTMLDivElement | undefined = $state();
  let scene = $state.raw<BottleFlowScene | null>(null);
  let flat = $state(false);
  let middle = $state(startAt());
  const current = $derived(whiskeys[Math.min(middle, whiskeys.length - 1)]);

  function startAt(): number {
    return Math.max(0, untrack(() => whiskeys).findIndex(({ id }) => id === lastId));
  }

  const levelOf = ({ open_bottle: open }: Whiskey): number | null => (open ? open.level_ml / open.size_ml : null);
  function stateOf(whiskey: Whiskey): string {
    const level = levelOf(whiskey);
    return level === null ? t("flow.sealed") : t("flow.open", { percent: Math.round(level * 100) });
  }

  const textOf = (whiskey: Whiskey): LabelText => ({ top: whiskey.distillery, main: whiskeyTitle(whiskey) || whiskey.distillery });

  // Only what the picture shows: a reload that changes nothing here leaves the scene alone.
  const shown = $derived(
    JSON.stringify(
      whiskeys.map((whiskey) => ({
        id: whiskey.id,
        look: lookOf(whiskey),
        frontUrl: whiskey.label_url,
        text: textOf(whiskey),
        fraction: levelOf(whiskey),
      })),
    ),
  );

  onMount(() => {
    let gone = false;
    let made: BottleFlowScene | null = null;
    import("./bottleFlowScene")
      .then(({ BottleFlowScene }) => {
        if (gone || !host) return;
        made = new BottleFlowScene(host, {
          onlost: () => (flat = true),
          onmiddle: (index) => {
            middle = index;
            lastId = whiskeys[index]?.id ?? null;
          },
          still: prefersReducedMotion.current,
        });
        scene = made;
      })
      .catch(() => (flat = true)); // no WebGL
    return () => {
      gone = true;
      made?.destroy();
    };
  });

  $effect(() => {
    if (flat && scene) {
      scene.destroy();
      scene = null;
    }
  });
  $effect(() => {
    const items = JSON.parse(shown);
    const first = startAt();
    middle = first;
    scene?.setItems(items, first);
  });
  $effect(() => {
    if (flat && row) row.children[untrack(() => middle)]?.scrollIntoView({ inline: "center", block: "nearest" });
  });

  function go(index: number): void {
    const to = Math.max(0, Math.min(whiskeys.length - 1, index));
    if (scene) scene.goTo(to);
    else row?.children[to]?.scrollIntoView({ inline: "center", block: "nearest", behavior: prefersReducedMotion.current ? "auto" : "smooth" });
  }
  const goal = (): number => scene?.index ?? middle;

  function keydown(event: KeyboardEvent): void {
    const to: Record<string, number> = {
      ArrowRight: goal() + 1, ArrowDown: goal() + 1, ArrowLeft: goal() - 1, ArrowUp: goal() - 1,
      PageDown: goal() + 10, PageUp: goal() - 10, Home: 0, End: whiskeys.length - 1,
    };
    if (event.key === "Enter" || event.key === " ") onselect(whiskeys[goal()].id);
    else if (event.key in to) go(to[event.key]);
    else return;
    event.preventDefault();
  }

  // Swipe
  let drag: { id: number; start: number; startY: number; x: number; at: number; speed: number; moved: boolean } | null = null;
  function down(event: PointerEvent): void {
    if (drag || event.button !== 0) return;
    drag = { id: event.pointerId, start: event.clientX, startY: event.clientY, x: event.clientX, at: event.timeStamp, speed: 0, moved: false };
  }
  function move(event: PointerEvent): void {
    if (!drag || event.pointerId !== drag.id) return;
    if (!drag.moved) {
      if (Math.abs(event.clientX - drag.start) < 6) return;
      drag.moved = true;
      host?.setPointerCapture(event.pointerId);
    }
    const step = event.clientX - drag.x;
    const seconds = Math.max(0.004, (event.timeStamp - drag.at) / 1000);
    drag.speed = 0.6 * (step / seconds) + 0.4 * drag.speed;
    [drag.x, drag.at] = [event.clientX, event.timeStamp];
    scene?.dragBy(step);
  }
  function up(event: PointerEvent): void {
    if (!drag || event.pointerId !== drag.id) return;
    const { moved, speed, at, startY } = drag;
    drag = null;
    if (moved) scene?.letGo(event.timeStamp - at > 80 ? 0 : speed);
    else if (event.type === "pointerup" && Math.abs(event.clientY - startY) < 10 && host) {
      const index = scene?.bottleAt(event.clientX - host.getBoundingClientRect().left) ?? null;
      if (index === null) return;
      if (index === goal()) onselect(whiskeys[index].id);
      else go(index);
    }
  }

  // Wheel: one bottle per notch, or smoothly with a trackpad.
  let rolled = 0;
  let pageScrolledAt = -1000;
  function wheel(event: WheelEvent): void {
    const sideways = Math.abs(event.deltaX) > Math.abs(event.deltaY);
    // Somebody scrolling down the page only passes by: let the page go on.
    if (!sideways && performance.now() - pageScrolledAt < 400) return;
    const delta = (sideways ? event.deltaX : event.deltaY) * (event.deltaMode === 1 ? 30 : 1);
    const atEnd = delta > 0 ? goal() >= whiskeys.length - 1 : goal() <= 0;
    if (atEnd) return void (rolled = 0);
    event.preventDefault();
    rolled += delta;
    const steps = Math.trunc(rolled / 70);
    if (!steps) return;
    rolled -= steps * 70;
    go(goal() + steps);
  }
  $effect(() => {
    if (flat || !host) return;
    const target = host;
    const scrolled = () => (pageScrolledAt = performance.now());
    target.addEventListener("wheel", wheel, { passive: false });
    window.addEventListener("scroll", scrolled, { passive: true, capture: true });
    return () => {
      target.removeEventListener("wheel", wheel);
      window.removeEventListener("scroll", scrolled, { capture: true });
    };
  });

  // Without 3D: a row of drawings that snaps into place.
  function rowScrolled(): void {
    if (!row) return;
    const centre = row.scrollLeft + row.clientWidth / 2;
    const width = (row.children[0] as HTMLElement).offsetWidth;
    middle = Math.max(0, Math.min(whiskeys.length - 1, Math.round((centre - row.clientWidth / 2) / width)));
    lastId = whiskeys[middle].id;
  }
</script>

{#if current}
  <section class="flow" aria-label={t("flow.title")}>
    <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
    <div
      class="bar" bind:this={host} role="slider" tabindex="0" aria-label={t("flow.title")}
      aria-valuemin="1" aria-valuemax={whiskeys.length} aria-valuenow={middle + 1}
      aria-valuetext="{current.distillery} {whiskeyTitle(current)}, {stateOf(current)}"
      onkeydown={keydown} onpointerdown={flat ? undefined : down} onpointermove={move} onpointerup={up} onpointercancel={up}
    >
      {#if flat}
        <div class="row" bind:this={row} onscroll={rowScrolled}>
          {#each whiskeys as whiskey, index (whiskey.id)}
            <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
            <div class="item" class:middle={index === middle} onclick={() => (index === middle ? onselect(whiskey.id) : go(index))}>
              {#if Math.abs(index - middle) < 8}
                <BottleDrawing look={lookOf(whiskey)} frontUrl={whiskey.label_url} backUrl={null} fraction={levelOf(whiskey) ?? 1} height={300} text={textOf(whiskey)} />
              {/if}
            </div>
          {/each}
        </div>
      {/if}
    </div>
    <div class="caption">
      <button class="step" onclick={() => go(goal() - 1)} disabled={middle === 0} aria-label={t("flow.previous")}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 5-7 7 7 7" /></svg>
      </button>
      <button class="name" onclick={() => onselect(current.id)}>
        <span class="distillery">{current.distillery}</span>
        <strong>{whiskeyTitle(current) || current.distillery}</strong>
        <span class="state">{stateOf(current)}<span class="count">{middle + 1} / {whiskeys.length}</span></span>
      </button>
      <button class="step" onclick={() => go(goal() + 1)} disabled={middle >= whiskeys.length - 1} aria-label={t("flow.next")}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </button>
    </div>
  </section>
{/if}

<style>
  .flow { background: var(--surface); border: 1px solid var(--border); border-radius: 18px; overflow: hidden; }
  /* The bar is dark in both themes: whiskey glows best in a dim room. */
  .bar {
    position: relative; height: clamp(300px, 46vh, 440px); overflow: hidden; background: #140b06;
    touch-action: pan-y; cursor: grab; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none;
  }
  .bar:active { cursor: grabbing; }
  .bar:focus-visible { outline-offset: -4px; }
  .row {
    display: flex; height: 100%; align-items: center; overflow-x: auto; scroll-snap-type: x mandatory; scrollbar-width: none;
    touch-action: pan-x pan-y; padding: 0 calc(50% - 75px); background: radial-gradient(#6d3a17, #140b06 75%);
  }
  .item { flex: 0 0 150px; height: 300px; scroll-snap-align: center; transform: scale(0.8); opacity: 0.6; transition: transform 0.25s, opacity 0.25s; }
  .item.middle { transform: none; opacity: 1; }
  .item :global(.grip) { pointer-events: none; }
  .caption { display: flex; align-items: center; gap: 4px; padding: 8px; }
  .step { flex: none; width: 48px; padding: 0; border-color: transparent; background: none; }
  .step svg { width: 24px; height: 24px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .step:disabled { opacity: 0.25; }
  .name { flex: 1; min-width: 0; display: grid; justify-items: center; gap: 0; padding: 4px; border: 0; background: none; line-height: 1.35; }
  .name > * { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .distillery { color: var(--muted); font-size: 0.9rem; min-height: 1.35em; }
  strong { font-size: 1.15rem; min-height: 1.35em; }
  .state { color: var(--whiskey); font-size: 0.9rem; font-variant-numeric: tabular-nums; }
  .count { color: var(--muted); margin-left: 12px; }
  @media (prefers-reduced-motion: reduce) { .item { transition: none; } }
</style>
