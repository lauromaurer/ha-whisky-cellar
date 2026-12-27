// The Open and Tastings tabs: order and filters. Plain logic without Svelte, checked by `npm test`.
import type { ListedBottle, ListedDram, WhiskeyType } from "./api";
import { goodUntil, openState } from "./openAdvice.ts";
import { parseUtc } from "./whiskey.ts";

/** null = all, 5/4/3 = at least that many stars, "none" = not rated. */
export type StarsFilter = null | 5 | 4 | 3 | "none";
export const STARS_FILTERS: Exclude<StarsFilter, null>[] = [5, 4, 3, "none"];

export interface DramFilter {
  stars: StarsFilter;
  person: string | null;
  type: WhiskeyType | null;
}

function matchesStars(rating: number | null, filter: StarsFilter): boolean {
  if (filter === null) return true;
  return filter === "none" ? rating === null : rating !== null && rating >= filter;
}

export function filterDrams(drams: ListedDram[], { stars, person, type }: DramFilter): ListedDram[] {
  return drams.filter(
    (d) => matchesStars(d.rating, stars) && (person === null || d.by_user === person) && (type === null || d.type === type),
  );
}

/** Everyone who poured, by name. */
export function peopleOf(drams: Pick<ListedDram, "by_user">[]): string[] {
  return [...new Set(drams.map((d) => d.by_user).filter(Boolean))].sort((a, b) => a.localeCompare(b, "de-CH"));
}

/** Local month "YYYY-MM", for the journal's headings. */
export function monthOf(utc: string): string {
  const date = parseUtc(utc);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
}

const URGENCY = { past: 0, soon: 1, good: 2 };

/** Most urgent first (past its best, then finish soon, each by date), the others longest open first. */
export function sortOpen(bottles: ListedBottle[], today: Date): ListedBottle[] {
  const rank = (b: ListedBottle) => {
    const urgency = URGENCY[openState(b.open_months, b, today) ?? "good"];
    const until = urgency < URGENCY.good ? goodUntil(b.open_months, b) : null;
    return { b, urgency, date: (until ?? parseUtc(b.opened_at ?? "")).getTime() };
  };
  return bottles.map(rank).sort((x, y) => x.urgency - y.urgency || x.date - y.date).map((r) => r.b);
}

export interface Age {
  /** Also the end of the text's key, "open.since.<unit>". */
  unit: "today" | "days" | "months" | "years";
  count: number;
}

/** How long ago, in whole days, months or (from 2 on) years of the local calendar. */
export function ageOf(utc: string, today: Date): Age {
  const from = parseUtc(utc);
  let months = (today.getFullYear() - from.getFullYear()) * 12 + today.getMonth() - from.getMonth();
  if (today.getDate() < from.getDate()) months -= 1;
  if (months >= 24) return { unit: "years", count: Math.floor(months / 12) };
  if (months >= 1) return { unit: "months", count: months };
  const midnight = (d: Date) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate());
  const days = Math.max(0, Math.round((midnight(today) - midnight(from)) / 86_400_000));
  return days ? { unit: "days", count: days } : { unit: "today", count: 0 };
}
