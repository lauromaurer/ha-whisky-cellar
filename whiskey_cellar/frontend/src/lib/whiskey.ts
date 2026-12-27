// How a whiskey and its numbers are written. Plain logic without Svelte, checked by `npm test`.
// Dates and durations, which need the chosen language, are in dates.ts.
import type { WhiskeyFields } from "./api";

/** "Offerman Edition 11": name and age without the distillery; an age already in the name is not repeated. */
export function whiskeyTitle({ name = "", age_years = null }: Partial<Pick<WhiskeyFields, "name" | "age_years">>): string {
  const named = age_years !== null && new RegExp(`(^|\\D)${age_years}(\\D|$)`).test(name);
  return [name, age_years !== null && !named ? String(age_years) : ""].filter(Boolean).join(" ");
}

/** The same with the distillery in front. */
export function fullWhiskeyTitle(whiskey: Partial<Pick<WhiskeyFields, "distillery" | "name" | "age_years">>): string {
  return [whiskey.distillery, whiskeyTitle(whiskey)].filter(Boolean).join(" ");
}

/** "Islay, Schottland" */
export function originOf({ region, country }: Pick<WhiskeyFields, "region" | "country">): string {
  return [region, country].filter(Boolean).join(", ");
}

/** "46 %", at most one decimal; "" if unknown. */
export function formatAbv(abv: number | null): string {
  return abv === null ? "" : `${Math.round(abv * 10) / 10} %`;
}

/** An amount as on a bottle or in a bar: "4 cl", "70 cl", "1 l"; below 1 cl "5 ml". */
export function formatMl(ml: number): string {
  if (ml >= 1000) return `${Math.round(ml / 10) / 100} l`;
  if (ml > 0 && ml < 10) return `${Math.round(ml)} ml`;
  return `${Math.round(ml) / 10} cl`;
}

/** "12 Jahre" / "12 years"; "" without an age statement. */
export function formatAge(years: number | null, lang: "de" | "en"): string {
  if (years === null) return "";
  const word = lang === "de" ? (years === 1 ? "Jahr" : "Jahre") : years === 1 ? "year" : "years";
  return `${years} ${word}`;
}

/** SQLite stores UTC as "YYYY-MM-DD HH:MM:SS". */
export function parseUtc(utc: string): Date {
  return new Date(utc.replace(" ", "T") + "Z");
}
