// How many water drops make 1 ml, found by counting. Checked by `npm test`.

/** What is measured when calibrating: a teaspoon or measuring spoon of 5 ml. */
export const CALIBRATION_ML = 5;
/** The limits the app enforces too. */
export const MIN_DROPS_PER_ML = 5;
export const MAX_DROPS_PER_ML = 60;

/** Drops counted for 5 ml → drops per ml with one decimal; null = not plausible. */
export function calibrate(drops: number | null): number | null {
  if (!drops) return null;
  const perMl = Math.round((drops / CALIBRATION_ML) * 10) / 10;
  return perMl >= MIN_DROPS_PER_ML && perMl <= MAX_DROPS_PER_ML ? perMl : null;
}
