<script lang="ts">
  import { onMount } from "svelte";
  import { prefersReducedMotion } from "svelte/motion";
  import type { BottleLook } from "./api";
  import BottleDrawing from "./BottleDrawing.svelte";
  import BottleGrip from "./BottleGrip.svelte";
  import type { LabelText } from "./labelText";
  import { ShownLevel, type OnLevel } from "./bottleLevel.svelte";
  import type { BottleScene } from "./bottleScene";
  import { tidyLook } from "./bottleShape";

  /** A bottle in 3D: up and down changes its level (when editable), sideways turns it. */
  let {
    look, frontUrl, backUrl, fraction, editable = false, onlevel, height = 320, text = null, step,
  }: {
    look: BottleLook;
    frontUrl: string | null;
    backUrl: string | null;
    /** Share of the volume that is left, 0-1. */
    fraction: number;
    editable?: boolean;
    /** The new level after dragging. If it returns a promise and `fraction` did not follow, the level goes back. */
    onlevel?: OnLevel;
    height?: number;
    /** What an arrow key changes, as a share of the volume; 0.01 when not given. */
    step?: number;
    /** Printed on the plain label while there is no photo. */
    text?: LabelText | null;
  } = $props();

  let host: HTMLDivElement | undefined = $state();
  let scene = $state.raw<BottleScene | null>(null);
  let flat = $state(false);
  let metrics = $state({ unit: 0, floor: 0 });
  const level = new ShownLevel(() => fraction, () => onlevel);
  // Compared as text: a parent that reloads the same whiskey does not rebuild the bottle.
  const wanted = $derived(JSON.stringify(tidyLook(look)));
  const shape = $derived(JSON.parse(wanted) as BottleLook);
  const print = $derived(text && JSON.stringify(text));

  onMount(() => {
    let gone = false;
    let made: BottleScene | null = null;
    import("./bottleScene")
      .then(({ BottleScene }) => {
        if (gone || !host) return;
        made = new BottleScene(host, {
          onlost: () => (flat = true),
          onmetrics: (now) => (metrics = now),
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
    if (!scene) return;
    scene.setLook(shape);
    void scene.setLabel("front", frontUrl, shape.front_crop, print ? JSON.parse(print) : null);
    void scene.setLabel("back", backUrl, shape.back_crop, null);
  });
  $effect(() => scene?.setFraction(level.value));
</script>

{#if flat}
  <BottleDrawing {look} {frontUrl} {backUrl} {fraction} {editable} {onlevel} {height} {text} {step} />
{:else}
  <div class="bottle" bind:this={host} style:height="{height}px">
    {#if scene && metrics.unit}
      <BottleGrip
        look={shape} {level} {...metrics} {editable} {step}
        onturn={(pixels, speed) => scene?.turnBy(pixels, speed)} onturned={() => scene?.letGo()}
      />
    {/if}
  </div>
{/if}

<style>
  .bottle { position: relative; width: 100%; overflow: hidden; }
</style>
