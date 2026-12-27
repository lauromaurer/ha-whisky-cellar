// Fills a translated text and formats a date as month and year.
// Plain logic without Svelte, so `npm test` can check it.

/**
 * `{name}` is replaced by params.name; `{name|one|other}` picks the singular
 * when params.name is 1, else the plural: "{bottles} {bottles|Flasche|Flaschen}" → "1 Flasche".
 */
export function format(text: string, params: Record<string, string | number> = {}): string {
  return text.replace(/\{(\w+)(?:\|([^|}]*)\|([^}]*))?\}/g, (whole, name: string, one?: string, other?: string) => {
    const value = params[name];
    if (value === undefined) return whole;
    if (one === undefined) return String(value);
    return Number(value) === 1 ? one : (other ?? "");
  });
}

/** "03.2025" */
export function formatMonthYear(date: Date): string {
  return `${String(date.getMonth() + 1).padStart(2, "0")}.${date.getFullYear()}`;
}
