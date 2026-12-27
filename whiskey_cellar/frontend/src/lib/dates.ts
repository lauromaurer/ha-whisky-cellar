// Dates and durations in the chosen language.
import { i18n, t } from "./i18n.svelte";
import { parseUtc } from "./whiskey";

/** A stored UTC time as local date and time. */
export function formatWhen(utc: string): string {
  return parseUtc(utc).toLocaleString(`${i18n.lang}-CH`, { dateStyle: "short", timeStyle: "short" });
}

/** A stored UTC time as local date. */
export function formatDay(utc: string): string {
  return parseUtc(utc).toLocaleDateString(`${i18n.lang}-CH`);
}

/** "6 Monate", "18 Monate", "2 Jahre" (whole years only). */
export function formatMonths(months: number): string {
  return months >= 12 && months % 12 === 0
    ? t("time.years", { count: months / 12 })
    : t("time.months", { count: months });
}
