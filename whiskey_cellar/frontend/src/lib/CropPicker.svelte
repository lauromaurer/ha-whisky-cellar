<script lang="ts">
  import type { Crop } from "./api";
  import { t } from "./i18n.svelte";

  /** Marks the label in a photo: drag the rectangle or its corners. */
  let { url, crop, onchange }: { url: string; crop: Crop; onchange: (crop: Crop) => void } = $props();

  const CORNERS = [["left", "top"], ["right", "top"], ["left", "bottom"], ["right", "bottom"]] as const;
  type Edge = keyof Crop;
  const SMALLEST = 0.08;

  let photo: HTMLDivElement;
  let drag: { x: number; y: number; edges: readonly Edge[]; crop: Crop } | null = null;

  function changed(from: Crop, edges: readonly Edge[], dx: number, dy: number): Crop {
    const next = { ...from };
    if (!edges.length) {
      const x = Math.min(1 - from.right, Math.max(-from.left, dx));
      const y = Math.min(1 - from.bottom, Math.max(-from.top, dy));
      return { left: from.left + x, right: from.right + x, top: from.top + y, bottom: from.bottom + y };
    }
    for (const edge of edges) next[edge] = Math.min(1, Math.max(0, from[edge] + (edge === "left" || edge === "right" ? dx : dy)));
    if (edges.includes("left")) next.left = Math.min(next.left, next.right - SMALLEST);
    else next.right = Math.max(next.right, next.left + SMALLEST);
    if (edges.includes("top")) next.top = Math.min(next.top, next.bottom - SMALLEST);
    else next.bottom = Math.max(next.bottom, next.top + SMALLEST);
    return next;
  }

  function down(event: PointerEvent, edges: readonly Edge[]): void {
    event.stopPropagation();
    (event.currentTarget as Element).setPointerCapture(event.pointerId);
    drag = { x: event.clientX, y: event.clientY, edges, crop: { ...crop } };
  }
  function move(event: PointerEvent): void {
    if (!drag) return;
    const { width, height } = photo.getBoundingClientRect();
    onchange(changed(drag.crop, drag.edges, (event.clientX - drag.x) / width, (event.clientY - drag.y) / height));
  }
  const up = (): void => void (drag = null);

  function keydown(event: KeyboardEvent, edges: readonly Edge[]): void {
    const steps: Record<string, [number, number]> = { ArrowLeft: [-0.01, 0], ArrowRight: [0.01, 0], ArrowUp: [0, -0.01], ArrowDown: [0, 0.01] };
    const step = steps[event.key];
    if (!step) return;
    event.preventDefault();
    event.stopPropagation();
    onchange(changed(crop, edges, ...step));
  }
</script>

<div class="photo" bind:this={photo}>
  <img src={url} alt="" draggable="false" />
  <div
    class="crop" role="button" tabindex="0" aria-label={t("look.cropMove")}
    style:left="{crop.left * 100}%" style:top="{crop.top * 100}%"
    style:width="{(crop.right - crop.left) * 100}%" style:height="{(crop.bottom - crop.top) * 100}%"
    onpointerdown={(event) => down(event, [])} onpointermove={move} onpointerup={up} onpointercancel={up}
    onkeydown={(event) => keydown(event, [])}
  >
    {#each CORNERS as edges (edges.join())}
      <button
        type="button" class="{edges[0]} {edges[1]}" aria-label={t("look.cropCorner")}
        onpointerdown={(event) => down(event, edges)} onkeydown={(event) => keydown(event, edges)}
      ></button>
    {/each}
  </div>
</div>

<style>
  .photo { position: relative; justify-self: center; overflow: hidden; border-radius: 12px; }
  img { display: block; max-width: 100%; max-height: 260px; user-select: none; -webkit-user-select: none; }
  .crop { position: absolute; border: 2px solid #fff; box-shadow: 0 0 0 1px rgb(0 0 0 / 0.5), 0 0 0 2000px rgb(0 0 0 / 0.45); cursor: move; touch-action: none; }
  .crop button { position: absolute; width: 44px; height: 44px; min-height: 0; padding: 0; border: 0; background: none; touch-action: none; }
  .crop button::after { content: ""; position: absolute; left: 14px; top: 14px; width: 16px; height: 16px; border-radius: 50%; background: #fff; box-shadow: 0 0 0 1px rgb(0 0 0 / 0.5); }
  .left { left: -23px; }
  .right { right: -23px; }
  .top { top: -23px; }
  .bottom { bottom: -23px; }
  .left.top, .right.bottom { cursor: nwse-resize; }
  .right.top, .left.bottom { cursor: nesw-resize; }
</style>
