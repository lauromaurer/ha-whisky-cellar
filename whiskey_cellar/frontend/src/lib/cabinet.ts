// Cabinets, shelves and their climate: plain logic without Svelte, checked by `npm test`.
import type { ClimateReading, WhiskeyBrief } from "./api";

const fold = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Case- and accent-insensitive: every word appears in distillery, bottler or name. */
export function matches(bottle: Pick<WhiskeyBrief, "distillery" | "bottler" | "name">, query: string): boolean {
  const text = fold(`${bottle.distillery} ${bottle.bottler} ${bottle.name}`);
  return fold(query).split(/\s+/).every((word) => text.includes(word));
}

/** How many places of a Shelf to draw: all rows in use and at least one, `perRow` places each. */
export function slotsShown(count: number, capacity: number, perRow: number): number {
  return Math.min(capacity, Math.max(1, Math.ceil(count / perRow)) * perRow);
}

/** No room for this Bottle; one that already stands there may stay. */
export function refuses(shelf: { capacity: number; bottles: { id: number }[] }, bottleId: number): boolean {
  return shelf.bottles.length >= shelf.capacity && !shelf.bottles.some((b) => b.id === bottleId);
}

export type ClimateState = "ok" | "cold" | "warm" | "unavailable";

/** The temperature against the target range in °C; null = no sensor, nothing to judge. */
export function climateState(reading: ClimateReading | null | undefined, low: number, high: number): ClimateState | null {
  if (!reading) return null;
  if (reading.status !== "ok" || reading.value === null) return "unavailable";
  const celsius = reading.unit.includes("F") ? ((reading.value - 32) * 5) / 9 : reading.value;
  return celsius < low ? "cold" : celsius > high ? "warm" : "ok";
}

/** "12–22 °C" */
export function formatTemperature(low: number, high: number): string {
  return `${low === high ? low : `${low}–${high}`} °C`;
}

/** The ids with one item moved up (-1) or down (1). */
export function moved(items: { id: number }[], index: number, by: -1 | 1): number[] {
  const ids = items.map((item) => item.id);
  [ids[index], ids[index + by]] = [ids[index + by], ids[index]];
  return ids;
}
