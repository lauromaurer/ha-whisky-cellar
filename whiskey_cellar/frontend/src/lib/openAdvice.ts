// How long an open bottle stays good. The advice is for a bottle at least half full; the more
// air is in it, the shorter it keeps. Same rule as in the backend (app/pairing.py).
// Plain logic without Svelte, so `npm test` can check it with Node alone.
import type { Bottle, Whiskey } from "./api";
import { parseUtc } from "./whiskey.ts";

export type OpenState = "good" | "soon" | "past";
type OpenBottle = Pick<Bottle, "size_ml" | "level_ml" | "opened_at">;

/** The same day `months` later; the month's last day if it is shorter (31 Jan + 1 = 28 Feb). A part of a month counts as days. */
function addMonths(start: Date, months: number): Date {
  const whole = Math.floor(months);
  const first = new Date(start.getFullYear(), start.getMonth() + whole, 1);
  const last = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
  const days = Math.round((months - whole) * 30);
  return new Date(first.getFullYear(), first.getMonth(), Math.min(start.getDate(), last) + days);
}

function airFactor({ size_ml, level_ml }: OpenBottle): number {
  const filled = level_ml / size_ml;
  return filled >= 0.5 ? 1 : filled >= 0.25 ? 0.5 : 0.25;
}

/** The last good day at the current level; null without advice or when the bottle is not open. */
export function goodUntil(open_months: number | null, bottle: OpenBottle): Date | null {
  if (open_months === null || bottle.opened_at === null) return null;
  return addMonths(parseUtc(bottle.opened_at), open_months * airFactor(bottle));
}

/** "soon" = at most one month left, the last day included. */
export function openState(open_months: number | null, bottle: OpenBottle, today: Date): OpenState | null {
  const until = goodUntil(open_months, bottle);
  if (until === null) return null;
  const day = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  if (day > until) return "past";
  return addMonths(day, 1) >= until ? "soon" : "good";
}

/** Should this whiskey's open bottle be finished soon (or is it already past its best)? */
export function finishSoon(whiskey: Pick<Whiskey, "open_months" | "open_bottle">, today: Date): boolean {
  if (!whiskey.open_bottle) return false;
  const state = openState(whiskey.open_months, whiskey.open_bottle, today);
  return state === "soon" || state === "past";
}
