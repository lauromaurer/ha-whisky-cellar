// The level a bottle view shows: it glides when the whiskey changes, and follows the finger while dragged.
import { cubicInOut } from "svelte/easing";
import { prefersReducedMotion, Tween } from "svelte/motion";

export type OnLevel = (fraction: number) => void | Promise<void>;

export class ShownLevel {
  /** The level under the finger, null = nobody drags. */
  held = $state<number | null>(null);
  private readonly glide: Tween<number>;

  /** `fraction` reads the real level, `onlevel` the handler for a new one. */
  constructor(private readonly fraction: () => number, private readonly onlevel: () => OnLevel | undefined) {
    this.glide = new Tween(fraction(), { duration: 900, easing: cubicInOut });
    $effect(() => {
      const target = fraction();
      void this.glide.set(target, prefersReducedMotion.current ? { duration: 0 } : undefined);
    });
  }

  get value(): number {
    return this.held ?? this.glide.current;
  }

  /** Let go: hand over the new level. If the handler is async and the level was not taken over, it glides back. */
  async release(): Promise<void> {
    if (this.held === null) return;
    const level = Math.round(this.held * 1000) / 1000;
    this.held = null;
    void this.glide.set(level, { duration: 0 });
    if (level === this.fraction()) return;
    const saving = this.onlevel()?.(level);
    if (!saving) return;
    try {
      await saving;
    } finally {
      if (this.held === null) void this.glide.set(this.fraction());
    }
  }

  cancel(): void {
    this.held = null;
  }
}
