// The Whiskeys tab's filters and sorting.
// Plain logic without Svelte, checked by `npm test`.
import type { Whiskey, WhiskeyFields } from "./api";
import { finishSoon, goodUntil } from "./openAdvice.ts";
import { WHISKEY_TYPES } from "./types.ts";
import { originOf, whiskeyTitle } from "./whiskey.ts";

type Placed = Pick<WhiskeyFields, "country" | "region">;

/**
 * The country/region dropdown's value: "" = everywhere, "Schottland" = a country,
 * "Schottland\tIslay" = a region in it.
 */
export type Place = string;

export function matchesPlace(item: Placed, place: Place): boolean {
  if (!place) return true;
  const [country, region] = place.split("\t");
  return item.country === country && (region === undefined || item.region === region);
}

/** Countries with their regions, sorted; the chosen place always stays in the list. */
export function placesOf(items: Placed[], chosen: Place = ""): { country: string; regions: string[] }[] {
  const map = new Map<string, Set<string>>();
  const add = (country: string, region?: string) => {
    if (!country) return;
    if (!map.has(country)) map.set(country, new Set());
    if (region) map.get(country)!.add(region);
  };
  for (const item of items) add(item.country, item.region);
  if (chosen) add(...(chosen.split("\t") as [string, string?]));
  const byName = (a: string, b: string) => a.localeCompare(b, "de-CH");
  return [...map]
    .sort(([a], [b]) => byName(a, b))
    .map(([country, regions]) => ({ country, regions: [...regions].sort(byName) }));
}

/** Smokiness 0, 1-2 and 3-5. */
export type SmokeFilter = "none" | "light" | "strong";
export const SMOKE_FILTERS: SmokeFilter[] = ["none", "light", "strong"];

export function matchesSmoke({ smokiness }: Pick<WhiskeyFields, "smokiness">, filter: SmokeFilter | null): boolean {
  if (filter === null) return true;
  if (smokiness === null) return false;
  return filter === (smokiness === 0 ? "none" : smokiness <= 2 ? "light" : "strong");
}

/** Whiskeys with an open bottle, with a sealed one, or with an open one to finish soon. */
export type StateFilter = "open" | "sealed" | "soon";
export const STATE_FILTERS: StateFilter[] = ["open", "sealed", "soon"];

export function inState(
  whiskey: Pick<Whiskey, "bottle_count" | "open_count" | "open_months" | "open_bottle">,
  filter: StateFilter | null,
  today: Date,
): boolean {
  switch (filter) {
    case null: return true;
    case "open": return whiskey.open_count > 0;
    case "sealed": return whiskey.bottle_count > whiskey.open_count;
    case "soon": return finishSoon(whiskey, today);
  }
}

/** The table's sortable columns. */
export type SortKey = "type" | "distillery" | "name" | "abv" | "smokiness" | "region" | "rating" | "open" | "count";

function sortValue(w: Whiskey, key: SortKey): string | number | null {
  switch (key) {
    case "type": return WHISKEY_TYPES.indexOf(w.type);
    case "distillery": return w.distillery.toLocaleLowerCase();
    case "name": return whiskeyTitle(w).toLocaleLowerCase();
    case "abv": return w.abv;
    case "smokiness": return w.smokiness;
    case "region": return originOf(w).toLocaleLowerCase();
    case "rating": return w.rating_avg;
    case "open": return w.open_bottle ? (goodUntil(w.open_months, w.open_bottle)?.getTime() ?? null) : null;
    case "count": return w.bottle_count;
  }
}

/** Sorted copy; empty values always go last, whichever the direction. */
export function sortWhiskeys(whiskeys: Whiskey[], key: SortKey, ascending: boolean): Whiskey[] {
  return [...whiskeys].sort((a, b) => {
    const x = sortValue(a, key);
    const y = sortValue(b, key);
    if (x === y) return 0;
    if (x === null || x === "") return 1;
    if (y === null || y === "") return -1;
    const order =
      typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "de-CH", { numeric: true });
    return ascending ? order : -order;
  });
}
