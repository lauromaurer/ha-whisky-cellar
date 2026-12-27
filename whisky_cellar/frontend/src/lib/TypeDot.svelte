<script lang="ts">
  import type { WhiskyType } from "./api";

  let { type, size = 16 }: { type: WhiskyType; size?: number } = $props();
</script>

<span
  class="dot"
  style:width="{size}px"
  style:height="{size}px"
  style:background="var(--type-{type.replace('_', '-')})"
  aria-hidden="true"
></span>

<style>
  .dot { display: inline-block; flex: none; border-radius: 50%; border: 1px solid rgb(0 0 0 / 0.15); }
</style>
