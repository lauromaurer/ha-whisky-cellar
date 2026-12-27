// Statistics tab: groupings of /api/stats. Plain logic without Svelte, checked by `npm test`.
import type { MonthRow, StockRow, WhiskeyType } from "./api";
import { WHISKEY_TYPES } from "./types.ts";

export interface Totals {
  bottles: number;
  /** Of these, opened ones. */
  open: number;
  /** What is left in all of them. */
  level_ml: number;
  /** Different whiskeys, countries and regions with at least one bottle in the cellar. */
  whiskeys: number;
  countries: number;
  regions: number;
}

export function totals(rows: StockRow[]): Totals {
  const stocked = rows.filter((r) => r.count > 0);
  const distinct = (keys: string[]) => new Set(keys).size;
  return {
    bottles: stocked.reduce((sum, r) => sum + r.count, 0),
    open: stocked.reduce((sum, r) => sum + r.open_count, 0),
    level_ml: stocked.reduce((sum, r) => sum + r.level_ml, 0),
    whiskeys: stocked.length,
    countries: distinct(stocked.filter((r) => r.country).map((r) => r.country)),
    regions: distinct(stocked.filter((r) => r.region).map((r) => `${r.country}\t${r.region}`)),
  };
}

export type ByType = Record<WhiskeyType, number>;

export function emptyByType(): ByType {
  return Object.fromEntries(WHISKEY_TYPES.map((type) => [type, 0])) as ByType;
}

export interface Group {
  key: string;
  bottles: number;
  whiskeys: number;
}

/** Group by any key, largest first (ties alphabetically); rows without bottles are skipped. */
export function groupBy(rows: StockRow[], keyOf: (r: StockRow) => string): Group[] {
  const map = new Map<string, Group>();
  for (const r of rows) {
    if (!r.count) continue;
    const key = keyOf(r);
    const g = map.get(key) ?? { key, bottles: 0, whiskeys: 0 };
    g.bottles += r.count;
    g.whiskeys += 1;
    map.set(key, g);
  }
  return [...map.values()].sort((a, b) => b.bottles - a.bottles || a.key.localeCompare(b.key, "de-CH"));
}

export function byType(rows: StockRow[]): ByType {
  const out = emptyByType();
  for (const r of rows) out[r.type] += r.count;
  return out;
}

export interface SmokinessBar {
  /** 0 (none) to 5 (very smoky), null = unknown, always last. */
  smokiness: number | null;
  bottles: number;
  byType: ByType;
}

/** One bar per smokiness 0-5, also empty ones; "unknown" only if there are such bottles. */
export function bySmokiness(rows: StockRow[]): SmokinessBar[] {
  const bars: SmokinessBar[] = [0, 1, 2, 3, 4, 5, null].map((smokiness) => ({ smokiness, bottles: 0, byType: emptyByType() }));
  for (const r of rows) {
    const bar = bars.find((b) => b.smokiness === r.smokiness) ?? bars[6];
    bar.bottles += r.count;
    bar.byType[r.type] += r.count;
  }
  return bars.filter((b) => b.smokiness !== null || b.bottles > 0);
}

export interface MonthPoint {
  month: string;
  /** Bottles in the cellar at the end of the month (running total). */
  total: number;
  added: number;
  finished: number;
  poured_ml: number;
}

/** What happened in one month. */
type Change = Pick<MonthPoint, "added" | "finished" | "poured_ml">;
const nothing = (): Change => ({ added: 0, finished: 0, poured_ml: 0 });

function monthKey(year: number, month: number): string {
  return `${year}-${String(month).padStart(2, "0")}`;
}

/**
 * Running stock per month, from the first month with data until `now`'s month;
 * months without changes are filled in so the line has no gaps.
 */
export function overTime(timeline: MonthRow[], now: Date): MonthPoint[] {
  if (!timeline.length) return [];
  const byMonth = new Map<string, Change>();
  for (const row of timeline) {
    const m = byMonth.get(row.month) ?? nothing();
    m.added += row.added;
    m.finished += row.finished;
    m.poured_ml += row.poured_ml;
    byMonth.set(row.month, m);
  }
  const first = [...byMonth.keys()].sort()[0];
  const end = monthKey(now.getFullYear(), now.getMonth() + 1);
  let [y, m] = first.split("-").map(Number);
  let total = 0;
  const out: MonthPoint[] = [];
  for (;;) {
    const month = monthKey(y, m);
    const change = byMonth.get(month) ?? nothing();
    total += change.added - change.finished;
    out.push({ month, total, ...change });
    if (month >= end) break;
    m += 1;
    if (m > 12) { m = 1; y += 1; }
  }
  return out;
}

/** The last `count` months until `now`'s month, oldest first; months without data are empty. */
export function lastMonths(points: MonthPoint[], count: number, now: Date): MonthPoint[] {
  return Array.from({ length: count }, (_, i) => {
    const date = new Date(now.getFullYear(), now.getMonth() - (count - 1 - i), 1);
    const month = monthKey(date.getFullYear(), date.getMonth() + 1);
    return points.find((p) => p.month === month) ?? { month, total: 0, ...nothing() };
  });
}

/** Bottles finished and whisky poured in the last 12 months, this month included. */
export function lastYear(points: MonthPoint[]): Pick<MonthPoint, "finished" | "poured_ml"> {
  const year = points.slice(-12);
  return {
    finished: year.reduce((sum, p) => sum + p.finished, 0),
    poured_ml: year.reduce((sum, p) => sum + p.poured_ml, 0),
  };
}

export interface CellarValue {
  /** CHF for all bottles with a price or an estimate; open ones count by what is left. */
  total: number;
  /** How many bottles count with the price paid, with the AI's estimate, or not at all. */
  paid: number;
  estimated: number;
  unknown: number;
}

export function cellarValue(rows: StockRow[]): CellarValue {
  const out: CellarValue = { total: 0, paid: 0, estimated: 0, unknown: 0 };
  for (const r of rows) {
    out.total += r.value ?? 0;
    out.paid += r.count - r.estimated - r.unknown;
    out.estimated += r.estimated;
    out.unknown += r.unknown;
  }
  return out;
}

/** A type's chart colour (app.css). */
export function chartColour(type: WhiskeyType): string {
  return `var(--chart-${type.replace("_", "-")})`;
}
