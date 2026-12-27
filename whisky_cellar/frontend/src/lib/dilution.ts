// Water and alcohol: what some drops do to a dram, and how many a target needs.
// Volumes are simply added up; that whisky and water shrink a little when mixed is ignored.
// Plain logic without Svelte, checked by `npm test`.

/** Alcohol (% vol., one decimal) of `ml` whisky at `abv` after adding `drops` of water. */
export function dilutedAbv(ml: number, abv: number, drops: number, dropsPerMl: number): number {
  const water = Math.max(0, drops) / dropsPerMl;
  if (ml <= 0 || water === 0) return abv;
  return Math.round(((abv * ml) / (ml + water)) * 10) / 10;
}

/** Whole drops that bring `ml` whisky from `abv` down to `targetAbv`; 0 if no water is needed. */
export function dropsFor(ml: number, abv: number, targetAbv: number, dropsPerMl: number): number {
  if (ml <= 0 || targetAbv <= 0 || targetAbv >= abv) return 0;
  return Math.round(ml * (abv / targetAbv - 1) * dropsPerMl);
}
