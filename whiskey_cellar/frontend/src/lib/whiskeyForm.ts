// What the whiskey form's inputs hold, and how they turn into WhiskeyFields.
// Plain logic without Svelte, checked by `npm test`.
import type { WhiskeyFields } from "./api";

type NumberField = "age_years" | "abv" | "distilled_year" | "bottled_year";
/** Number inputs hold text; it is converted only on save. */
export type WhiskeyFormValues = Omit<WhiskeyFields, NumberField> & Record<NumberField, string>;

export function emptyForm(): WhiskeyFormValues {
  return {
    distillery: "", bottler: "", name: "", type: "single_malt", country: "", region: "",
    age_years: "", abv: "", casks: "", smokiness: null, distilled_year: "", bottled_year: "", batch: "",
    cask_strength: null, non_chill_filtered: null, natural_colour: null, notes: "",
  };
}

export function formFromWhiskey(whiskey: WhiskeyFields): WhiskeyFormValues {
  return withReading(emptyForm(), whiskey);
}

/** Fill the form with what the AI read (or a saved whiskey has); unknown fields stay as they are. */
export function withReading(form: WhiskeyFormValues, f: Partial<WhiskeyFields>): WhiskeyFormValues {
  return {
    distillery: f.distillery ?? form.distillery,
    bottler: f.bottler ?? form.bottler,
    name: f.name ?? form.name,
    type: f.type ?? form.type,
    country: f.country ?? form.country,
    region: f.region ?? form.region,
    age_years: f.age_years?.toString() ?? form.age_years,
    abv: f.abv?.toString() ?? form.abv,
    casks: f.casks ?? form.casks,
    smokiness: f.smokiness ?? form.smokiness,
    distilled_year: f.distilled_year?.toString() ?? form.distilled_year,
    bottled_year: f.bottled_year?.toString() ?? form.bottled_year,
    batch: f.batch ?? form.batch,
    cask_strength: f.cask_strength ?? form.cask_strength,
    non_chill_filtered: f.non_chill_filtered ?? form.non_chill_filtered,
    natural_colour: f.natural_colour ?? form.natural_colour,
    notes: f.notes ?? form.notes,
  };
}

/** Add a reading that came late: only fields still as the empty form has them, never what was typed. */
export function mergeReading(form: WhiskeyFormValues, read: Partial<WhiskeyFields>): WhiskeyFormValues {
  const start = emptyForm();
  const typed = Object.entries(form).filter(([key, value]) => value !== start[key as keyof WhiskeyFormValues]);
  return { ...withReading(form, read), ...Object.fromEntries(typed) };
}

export function toFields(form: WhiskeyFormValues): WhiskeyFields {
  const number = (text: string) => (text.trim() === "" ? null : Number(text.trim().replace(",", ".")));
  return {
    distillery: form.distillery.trim(),
    bottler: form.bottler.trim(),
    name: form.name.trim(),
    type: form.type,
    country: form.country.trim(),
    region: form.region.trim(),
    age_years: number(form.age_years),
    abv: number(form.abv),
    casks: form.casks.trim(),
    smokiness: form.smokiness,
    distilled_year: number(form.distilled_year),
    bottled_year: number(form.bottled_year),
    batch: form.batch.trim(),
    cask_strength: form.cask_strength,
    non_chill_filtered: form.non_chill_filtered,
    natural_colour: form.natural_colour,
    notes: form.notes.trim(),
  };
}

/** Is there something a label usually tells that is still unknown? */
export function canFill(w: WhiskeyFields): boolean {
  return (
    [w.name, w.country, w.region, w.casks].some((text) => !text) ||
    [w.abv, w.smokiness, w.cask_strength, w.non_chill_filtered, w.natural_colour].some((value) => value === null)
  );
}

/** Francs as typed ("79.90", "79,90"); null = left empty, undefined = not a price. */
export function parsePrice(text: string): number | null | undefined {
  const typed = text.trim().replace(",", ".");
  if (typed === "") return null;
  return /^\d{1,6}(\.\d{1,2})?$/.test(typed) ? Number(typed) : undefined;
}
