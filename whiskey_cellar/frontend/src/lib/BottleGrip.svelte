<script lang="ts">
  import type { BottleLook } from "./api";
  import type { ShownLevel } from "./bottleLevel.svelte";
  import { fractionForHeight, heightForFraction, levelForKey } from "./bottleShape";
  import { t } from "./i18n.svelte";

  /** Lies over a bottle picture: up and down on the bottle moves the level, sideways turns the bottle. */
  let {
    look, level, unit, floor, editable, step, onturn, onturned,
  }: {
    look: BottleLook;
    level: ShownLevel;
    /** Pixels per bottle height, and the y of the floor. */
    unit: number;
    floor: number;
    editable: boolean;
    /** What an arrow key changes, as a share of the volume. */
    step?: number;
    onturn: (pixels: number, speed: number) => void;
    onturned: (pixels: number) => void;
  } = $props();

  const LOCK = 6; // pixels before it is clear whether a finger goes up or sideways

  const y = $derived(floor - heightForFraction(look, level.value) * unit);
  const width = $derived(Math.max(look.body_width * unit, 88));
  /** In a narrow place the handle moves onto the bottle instead of out of the picture. */
  let room = $state(1000);
  const HANDLE = 106;
  const shift = $derived(Math.min(0, (room - width) / 2 - HANDLE));
  const percent = $derived(Math.round(level.value * 100));

  let drag: { id: number; x: number; y: number; lastX: number; at: number; speed: number; height: number; onBottle: boolean; mode: "" | "level" | "turn" } | null = null;

  function down(event: PointerEvent): void {
    if (drag || event.button !== 0) return;
    const onBottle = editable && (event.target as Element).closest(".hold") !== null;
    drag = {
      id: event.pointerId, x: event.clientX, y: event.clientY, lastX: event.clientX, at: event.timeStamp, speed: 0,
      height: heightForFraction(look, level.value), onBottle, mode: "",
    };
  }

  function move(event: PointerEvent): void {
    if (!drag || event.pointerId !== drag.id) return;
    const [dx, dy] = [event.clientX - drag.x, event.clientY - drag.y];
    if (!drag.mode) {
      if (Math.max(Math.abs(dx), Math.abs(dy)) < LOCK) return;
      if (Math.abs(dy) > Math.abs(dx)) {
        if (!drag.onBottle) return void (drag = null);
        drag.mode = "level";
      } else drag.mode = "turn";
      (event.currentTarget as Element).setPointerCapture(event.pointerId);
    }
    if (drag.mode === "level") level.held = fractionForHeight(look, drag.height - dy / unit);
    else {
      const seconds = Math.max(0.004, (event.timeStamp - drag.at) / 1000);
      const step = event.clientX - drag.lastX;
      drag.speed = 0.6 * (step / seconds) + 0.4 * drag.speed;
      onturn(step, drag.speed);
    }
    drag.lastX = event.clientX;
    drag.at = event.timeStamp;
  }

  function up(event: PointerEvent): void {
    if (!drag || event.pointerId !== drag.id) return;
    const { mode, x } = drag;
    drag = null;
    if (mode === "turn") onturned(event.clientX - x);
    else if (mode === "level") {
      if (event.type === "pointercancel") level.cancel();
      else void level.release();
    }
  }

  function keydown(event: KeyboardEvent): void {
    const next = levelForKey(level.value, event.key, step);
    if (next === null) return;
    event.preventDefault();
    level.held = next;
  }
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="grip" bind:clientWidth={room} onpointerdown={down} onpointermove={move} onpointerup={up} onpointercancel={up}>
  {#if editable}
    <div
      class="hold" role="slider" tabindex="0" aria-orientation="vertical" aria-label={t("level.label")}
      aria-valuemin="0" aria-valuemax="100" aria-valuenow={percent} aria-valuetext="{percent} %"
      style:width="{width}px" style:top="{floor - unit}px" style:height="{unit}px"
      onkeydown={keydown} onkeyup={() => void level.release()} onblur={() => void level.release()}
    >
      <div class="line" class:held={level.held !== null} class:narrow={shift < 0} style:top="{y - floor + unit}px">
        <span class="handle" aria-hidden="true" style:margin-left="{shift}px">
          <svg viewBox="0 0 10 16"><path d="M1.5 6 5 2l3.5 4M1.5 10 5 14l3.5-4" /></svg>{percent} %
        </span>
      </div>
    </div>
  {:else}
    <div class="sr" role="img" aria-label="{t('level.label')}: {percent} %"></div>
  {/if}
</div>

<style>
  /* Beside the bottle the page scrolls as usual; on it an up-down movement belongs to the level. */
  .grip { position: absolute; inset: 0; touch-action: pan-y; cursor: grab; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; }
  .grip:active { cursor: grabbing; }
  .hold { position: absolute; left: 50%; transform: translateX(-50%); touch-action: none; cursor: ns-resize; border-radius: 16px; }
  .hold:active { cursor: ns-resize; }
  .sr { position: absolute; inset: 0; pointer-events: none; }
  .line { position: absolute; left: calc(100% - 2px); width: 14px; height: 0; border-top: 2px solid var(--whiskey); filter: drop-shadow(0 0 1px var(--surface)); }
  .handle {
    position: absolute; left: 100%; top: -1px; transform: translateY(-50%); touch-action: none;
    display: inline-flex; align-items: center; gap: 6px; min-height: 40px; padding: 0 12px 0 10px; white-space: nowrap;
    border-radius: 20px; background: var(--whiskey); color: var(--whiskey-contrast); font-size: 0.95rem; font-weight: 600;
    font-variant-numeric: tabular-nums; box-shadow: 0 2px 8px rgb(0 0 0 / 0.25); transition: scale 0.15s;
  }
  .handle svg { width: 10px; height: 16px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
  .narrow { border-color: transparent; }
  .held .handle { scale: 1.08; }
  @media (prefers-reduced-motion: reduce) { .handle { transition: none; } }
</style>
